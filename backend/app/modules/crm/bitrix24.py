"""Bitrix24 cloud REST adapter. All endpoints are built from one operator-supplied secret."""

import asyncio
import ipaddress
import re
import socket
from typing import Any
from uuid import UUID

import httpx
from pydantic import SecretStr
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings

from .configuration import webhook_host
from .providers import ContactSpec, CRMError, DealSpec, Snapshot

type JSON = dict[str, Any]
_INVALID = "Bitrix24 вернул неожиданные данные."
_TEMPORARY = "Bitrix24 временно недоступен."
_RATE = "Достигнут лимит запросов Bitrix24."
_METHODS = frozenset(
    {
        "crm.item.list",
        "crm.item.add",
        "crm.item.update",
        "crm.item.get",
        "crm.item.fields",
        "crm.duplicate.findbycomm",
    }
)


def _id(value: Any) -> str:
    if re.fullmatch(r"[1-9]\d{0,17}", str(value)) is None:
        raise CRMError(_INVALID)
    return str(value)


async def _public_host(host: str) -> None:
    try:
        loop = asyncio.get_running_loop()
        async with asyncio.timeout(4):
            addresses = await loop.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except (OSError, TimeoutError):
        raise CRMError(_TEMPORARY, temporary=True) from None
    if not addresses or any(
        not ipaddress.ip_address(a[4][0]).is_global or ipaddress.ip_address(a[4][0]).is_multicast
        for a in addresses
    ):
        raise CRMError("Доступ к локальным и служебным адресам запрещён.")


async def _throttle(host: str) -> None:
    # One shared quota per portal even when several worker processes run concurrently.
    key = f"orderflow:bitrix24:rate:{host}"
    try:
        async with Redis.from_url(
            settings.redis_url, socket_timeout=2, socket_connect_timeout=2
        ) as redis:
            for _ in range(6):
                if await redis.set(key, "1", nx=True, px=550):
                    return
                delay = int(await redis.pttl(key))
                await asyncio.sleep(min(0.55, max(0.05, delay / 1000)))
    except RedisError:
        raise CRMError("Сервис ограничения запросов недоступен.", temporary=True) from None
    raise CRMError(_RATE, temporary=True, retry_after=3)


class Bitrix24Provider:
    def __init__(
        self,
        org_id: UUID,
        webhook: SecretStr,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.origin = f"orderflow:{org_id}"
        self.host = webhook_host(webhook)
        self.webhook = webhook
        self.transport = transport

    async def _call(self, method: str, body: JSON) -> Any:
        if method not in _METHODS:
            raise CRMError("Неизвестный метод CRM.")
        if self.transport is None:
            await _public_host(self.host)
            await _throttle(self.host)
        endpoint = self.webhook.get_secret_value().rstrip("/") + "/" + method
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(10, connect=5),
                follow_redirects=False,
                trust_env=False,
                transport=self.transport,
            ) as client:
                response = await client.post(endpoint, json=body)
        except httpx.HTTPError:
            raise CRMError(_TEMPORARY, temporary=True) from None
        code = response.status_code
        if len(response.content) > 4_000_000:
            raise CRMError(_INVALID)
        try:
            output = response.json()
        except (ValueError, RecursionError):
            output = None
        error = output.get("error") if isinstance(output, dict) else None
        if code == 429 or error in ("OPERATION_TIME_LIMIT", "QUERY_LIMIT_EXCEEDED"):
            retry = response.headers.get("Retry-After", "")
            wait = int(retry) if re.fullmatch(r"\d{1,5}", retry) else 0
            if error == "OPERATION_TIME_LIMIT":
                wait = max(300, wait)
            raise CRMError(_RATE, temporary=True, retry_after=wait)
        if code >= 500 or code == 408:
            raise CRMError(_TEMPORARY, temporary=True)
        if code != 200 or error:
            raise CRMError("Bitrix24 отклонил запрос. Проверьте права, стадию и поля.")
        if not isinstance(output, dict) or "result" not in output:
            raise CRMError(_INVALID)
        return output["result"]

    async def test(self) -> None:
        result = await self._call("crm.item.fields", {"entityTypeId": 2})
        if not isinstance(result, dict) or not isinstance(result.get("fields"), dict):
            raise CRMError(_INVALID)

    async def _find_origin(self, entity: int, key: UUID) -> str | None:
        result = await self._call(
            "crm.item.list",
            {
                "entityTypeId": entity,
                "select": ["id"],
                "filter": {"=originatorId": self.origin, "=originId": str(key)},
            },
        )
        if not isinstance(result, dict) or not isinstance(result.get("items"), list):
            raise CRMError(_INVALID)
        items = result["items"]
        if len(items) > 1:
            raise CRMError("Найдено несколько объектов CRM для одного источника.")
        if not items:
            return None
        if not isinstance(items[0], dict):
            raise CRMError(_INVALID)
        return _id(items[0].get("id"))

    async def _find_contact(self, spec: ContactSpec) -> str | None:
        if spec.external_id:
            return _id(spec.external_id)
        found = await self._find_origin(3, spec.customer_id)
        if found:
            return found
        candidates: set[str] = set()
        for kind, value in (("PHONE", spec.phone), ("EMAIL", spec.email)):
            if not value:
                continue
            result = await self._call(
                "crm.duplicate.findbycomm",
                {
                    "entity_type": "CONTACT",
                    "type": kind,
                    "values": [value],
                },
            )
            if result == []:
                continue
            if not isinstance(result, dict) or not isinstance(result.get("CONTACT", []), list):
                raise CRMError(_INVALID)
            candidates.update(_id(item) for item in result.get("CONTACT", []))
        if len(candidates) > 1:
            raise CRMError("Проверьте дубликаты контактов в Bitrix24.")
        return next(iter(candidates), None)

    async def _get(self, entity: int, key: str) -> JSON:
        data = await self._call("crm.item.get", {"entityTypeId": entity, "id": int(_id(key))})
        if not isinstance(data, dict) or not isinstance(data.get("item"), dict):
            raise CRMError(_INVALID)
        item: JSON = data["item"]
        if _id(item.get("id")) != key:
            raise CRMError(_INVALID)
        return item

    async def _save(self, entity: int, link: str | None, fields: JSON) -> str:
        # Never blindly repeat crm.item.add after an uncertain response. A retry restarts
        # sync with an origin lookup, reconciling an already-created contact or deal.
        payload = {"entityTypeId": entity, "fields": fields}
        if link:
            payload["id"] = int(_id(link))
        result = await self._call("crm.item.update" if link else "crm.item.add", payload)
        if not isinstance(result, dict) or not isinstance(result.get("item"), dict):
            raise CRMError(_INVALID)
        key = _id(result["item"].get("id"))
        if link and key != link:
            raise CRMError(_INVALID)
        return key

    async def _contact(self, spec: ContactSpec) -> str:
        link = await self._find_contact(spec)
        fields: JSON = {"name": spec.name, "lastName": spec.last_name}
        known: set[tuple[str, str]] = set()
        if link:
            current = await self._get(3, link)
            records = current.get("fm") or []
            if not isinstance(records, list):
                raise CRMError(_INVALID)
            for record in records:
                if isinstance(record, dict):
                    known.add((str(record.get("typeId")), str(record.get("value"))))
        else:
            fields.update(originatorId=self.origin, originId=str(spec.customer_id))
        # crm.item.update appends multifields. Send only values not already present.
        missing = [
            {"typeId": kind, "valueType": "WORK", "value": value}
            for kind, value in (("PHONE", spec.phone), ("EMAIL", spec.email))
            if value and (kind, value) not in known
        ]
        if missing:
            fields["fm"] = missing
        return await self._save(3, link, fields)

    async def sync(self, contact: ContactSpec, deal: DealSpec) -> tuple[str, str]:
        contact_id = await self._contact(contact)
        link = deal.external_id or await self._find_origin(2, deal.order_id)
        fields: JSON = {
            "title": deal.number,
            "opportunity": str(deal.amount),
            "currencyId": deal.currency,
            "isManualOpportunity": "Y",
            "stageId": deal.stage,
            "comments": deal.comments,
            "contactIds": [int(contact_id)],
            "originatorId": self.origin,
            "originId": str(deal.order_id),
            **deal.fields,
        }
        if deal.responsible_id:
            fields["assignedById"] = deal.responsible_id
        return contact_id, await self._save(2, link, fields)

    async def get_deal(self, external_id: str) -> Snapshot:
        data = await self._get(2, external_id)
        stage = data.get("stageId")
        if not isinstance(stage, str) or not re.fullmatch(r"[a-zA-Z0-9_:\-]{1,80}", stage):
            raise CRMError(_INVALID)
        ids = data.get("contactIds") or []
        if not isinstance(ids, list):
            raise CRMError(_INVALID)
        key = ids[0] if ids else data.get("contactId")
        title = str(data.get("title") or "")[:300]
        comments = str(data.get("comments") or "")[:3500]
        return Snapshot(external_id, stage, title, comments, _id(key) if key else None)
