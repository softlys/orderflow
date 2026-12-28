"""Update IDs and routing scope only. No chat transcripts or credentials."""

from sqlalchemy import BigInteger, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import TenantEntity


class TelegramReceipt(TenantEntity):
    __tablename__ = "telegram_receipts"
    __table_args__ = (UniqueConstraint("org_id", "bot_id", "event_id", name="uq_telegram_receipt"),)

    bot_id: Mapped[int] = mapped_column(BigInteger)
    event_id: Mapped[str] = mapped_column(String(96))
