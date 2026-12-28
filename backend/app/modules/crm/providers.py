"""Provider contracts contain a positive allowlist of customer and order fields."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import CRMContact, CRMDeal


class CRMError(Exception):
    """Only allowlisted descriptions are safe for the operator and the sync journal."""

    def __init__(self, message: str, *, temporary: bool = False, retry_after: int = 0) -> None:
        super().__init__(message)
        self.message = message
        self.temporary = temporary
        self.retry_after = retry_after


@dataclass(frozen=True)
class ContactSpec:
    customer_id: UUID
    name: str
    last_name: str
    phone: str | None
    email: str | None
    external_id: str | None


@dataclass(frozen=True)
class DealSpec:
    order_id: UUID
    number: str
    amount: Decimal
    currency: str
    stage: str
    comments: str
    responsible_id: int | None
    fields: dict[str, str]
    external_id: str | None


@dataclass(frozen=True)
class Snapshot:
    external_id: str
    stage: str
    title: str
    comments: str
    contact_id: str | None


class CRMProvider(Protocol):
    async def test(self) -> None: ...

    async def sync(self, contact: ContactSpec, deal: DealSpec) -> tuple[str, str]: ...

    async def get_deal(self, external_id: str) -> Snapshot: ...


class LocalCRMProvider:
    """A PostgreSQL CRM projection. Both adapters share the transactional projection writer."""

    def __init__(self, db: AsyncSession, org_id: UUID):
        self.db = db
        self.org_id = org_id

    async def test(self) -> None:
        await self.db.scalar(select(CRMContact.id).where(CRMContact.org_id == self.org_id).limit(1))

    async def sync(self, contact: ContactSpec, deal: DealSpec) -> tuple[str, str]:
        return (
            contact.external_id or f"C-{contact.customer_id.hex}",
            deal.external_id or f"D-{deal.order_id.hex}",
        )

    async def get_deal(self, external_id: str) -> Snapshot:
        row = (
            await self.db.execute(
                select(CRMDeal, CRMContact.external_id)
                .join(CRMContact, CRMContact.id == CRMDeal.contact_id)
                .where(
                    CRMDeal.org_id == self.org_id,
                    CRMContact.org_id == self.org_id,
                    CRMDeal.external_id == external_id,
                    CRMDeal.provider == "local",
                    CRMContact.provider == "local",
                )
            )
        ).one_or_none()
        if not row:
            raise CRMError("Сделка не найдена в локальной CRM.")
        deal, contact_id = row
        return Snapshot(deal.external_id, deal.stage, deal.number, deal.comments, contact_id)
