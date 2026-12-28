"""Per-organization provider selection, cost limits and safe fallback behavior."""

import asyncio
from dataclasses import replace
from datetime import date
from urllib.parse import quote
from uuid import UUID

import httpx
from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import Actor
from app.core.config import settings
from app.db.base import utcnow
from app.modules.imports.fields import vocabulary

from .models import AIUsage
from .providers import (
    Analysis,
    AnthropicProvider,
    LocalRuleBasedProvider,
    OpenAIProvider,
    ProviderFailure,
    RemoteProvider,
    Suggestions,
)
from .rules import enrich
from .schemas import AIConfig, Extraction


def configuration(actor: Actor) -> AIConfig:
    provider = settings.ai_provider
    if provider == "disabled":
        return AIConfig(provider="disabled", configured=False, model=None)
    if provider == "local" or settings.demo or actor.org.demo or actor.org_id != settings.ai_org_id:
        return AIConfig(provider="local", configured=True, model=None)
    if provider == "openai":
        key, model = settings.openai_api_key, settings.openai_model
    else:
        key, model = settings.anthropic_api_key, settings.anthropic_model
    return AIConfig(provider=provider, configured=bool(key and model), model=model)


def _provider(config: AIConfig) -> RemoteProvider | None:
    if not config.configured or not config.model:
        return None
    if config.provider == "openai" and settings.openai_api_key:
        return OpenAIProvider(settings.openai_api_key, config.model, settings.ai_timeout)
    if config.provider == "anthropic" and settings.anthropic_api_key:
        return AnthropicProvider(settings.anthropic_api_key, config.model, settings.ai_timeout)
    return None


async def test_connection(actor: Actor) -> dict[str, str | bool]:
    actor.require("integrations")
    actor.require("leads")
    config = configuration(actor)
    if config.provider == "local":
        result = await LocalRuleBasedProvider().analyze("Два генератора", actor.today, "RUB")
        ok = bool(result.extraction.items)
        return {"ok": ok, "provider": "local", "message": "Локальные правила доступны"}
    model = quote(config.model or "", safe="")
    ok = False
    if config.configured:
        if config.provider == "openai" and settings.openai_api_key:
            url = f"https://api.openai.com/v1/models/{model}"
            headers = {"Authorization": f"Bearer {settings.openai_api_key.get_secret_value()}"}
        elif config.provider == "anthropic" and settings.anthropic_api_key:
            url = f"https://api.anthropic.com/v1/models/{model}"
            headers = {
                "x-api-key": settings.anthropic_api_key.get_secret_value(),
                "anthropic-version": "2023-06-01",
            }
        else:
            return {"ok": False, "provider": config.provider, "message": "Провайдер не настроен"}
        try:
            async with httpx.AsyncClient(timeout=settings.ai_timeout, trust_env=False) as client:
                response = await client.get(url, headers=headers)
                ok = response.status_code == 200 and bool(response.json().get("id"))
        except (httpx.HTTPError, ValueError, AttributeError):
            ok = False
    return {
        "ok": ok,
        "provider": config.provider,
        "message": "Модель доступна" if ok else "Модель недоступна. Проверьте конфигурацию.",
    }


async def _reserve(db: AsyncSession, org_id: UUID, today: date) -> UUID | None:
    # A conditional upsert caps concurrent calls even with multiple API replicas.
    sql = (
        insert(AIUsage)
        .values(org_id=org_id, day=today, calls=1)
        .on_conflict_do_update(
            index_elements=[AIUsage.org_id, AIUsage.day],
            set_={"calls": AIUsage.calls + 1, "updated_at": utcnow()},
            where=AIUsage.calls < settings.ai_daily_limit,
        )
        .returning(AIUsage.id)
    )
    return await db.scalar(sql)


async def _record(
    db: AsyncSession, org_id: UUID, usage_id: UUID, result: Analysis | Suggestions
) -> None:
    await db.execute(
        update(AIUsage)
        .where(AIUsage.org_id == org_id, AIUsage.id == usage_id)
        .values(
            input_tokens=AIUsage.input_tokens + result.input_tokens,
            output_tokens=AIUsage.output_tokens + result.output_tokens,
        )
    )


async def analyze(db: AsyncSession, actor: Actor, message: str) -> Analysis:
    today = actor.today
    currency = actor.org.currency
    config = configuration(actor)
    if config.provider == "disabled":
        empty = Extraction(
            intent="other",
            items=[],
            rental_days=None,
            budget=None,
            currency=currency,
            delivery_required=None,
            delivery_date=None,
            priority="normal",
        )
        return Analysis(
            enrich(empty, message), "disabled", warning="Автоматический разбор выключен"
        )
    if config.provider == "local":
        return await LocalRuleBasedProvider().analyze(message, today, currency)
    provider = _provider(config)
    warning = "Провайдер недоступен. Применены локальные правила."
    if provider:
        usage_id = await _reserve(db, actor.org_id, today)
        if usage_id is None:
            warning = "Дневной лимит исчерпан. Применены локальные правила."
        else:
            try:
                async with asyncio.timeout(settings.ai_timeout):
                    result = await provider.analyze(message, today, currency)
                await _record(db, actor.org_id, usage_id, result)
                return result
            except (TimeoutError, ProviderFailure):
                warning = (
                    "Ответ модели не прошёл проверку или недоступен. Применены локальные правила."
                )
    fallback = await LocalRuleBasedProvider().analyze(message, today, currency)
    return replace(fallback, warning=warning)


async def suggest_headers(
    db: AsyncSession, actor: Actor, entity: str, headers: list[str], mapping: dict[str, str]
) -> Suggestions:
    actor.require("imports")
    config = configuration(actor)
    if config.provider == "disabled":
        return Suggestions({}, "disabled")
    candidates = [h for h in headers if h not in mapping]
    options = {k: v for k, v in vocabulary(entity).items() if v not in mapping.values()}
    provider = _provider(config)
    if provider and candidates and options:
        today = actor.today
        usage_id = await _reserve(db, actor.org_id, today)
        if usage_id is not None:
            try:
                async with asyncio.timeout(settings.ai_timeout):
                    result = await provider.suggest(candidates, options)
                await _record(db, actor.org_id, usage_id, result)
                return result
            except (TimeoutError, ProviderFailure):
                return await LocalRuleBasedProvider().suggest(candidates, options)
    return await LocalRuleBasedProvider().suggest(candidates, options)
