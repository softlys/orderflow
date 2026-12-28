"""Load every SQLAlchemy mapping before Alembic compares metadata."""

from app.bot import models as telegram
from app.db.models import Base
from app.modules.crm import models as crm
from app.modules.imports import models as imports
from app.modules.leads import models as leads

__all__ = ["Base", "telegram", "imports", "leads", "crm"]
