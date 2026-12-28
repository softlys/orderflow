import json
import logging
from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from sentry_sdk._types import Event

from prometheus_client import Counter, Gauge, Histogram

from app.db.base import utcnow

logger = logging.getLogger("orderflow")
logger.setLevel(logging.INFO)
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())
logger.propagate = False
for library in ("httpx", "httpcore", "aiogram", "sqlalchemy.engine"):
    logging.getLogger(library).setLevel(logging.WARNING)

REQUESTS = Counter(
    "orderflow_http_requests", "Completed HTTP requests", ("method", "route", "status")
)
LATENCY = Histogram("orderflow_http_duration_seconds", "HTTP service duration", ("route",))
QUEUE = Gauge("orderflow_queue_events", "Outbox events by status", ("status",))
JOBS = Gauge("orderflow_jobs", "Durable job history", ("kind", "status"))
IMPORTS = Gauge("orderflow_import_rows", "Staged import rows by status", ("status",))


def log(event: str, *, level: int = logging.INFO, service: str = "api", **attrs: Any) -> None:
    logger.log(
        level,
        json.dumps(
            dict(
                timestamp=utcnow().isoformat(),
                level=logging.getLevelName(level),
                event=event,
                service=service,
                **attrs,
            ),
            ensure_ascii=False,
            default=str,
        ),
    )


def configure_sentry(dsn: str, service: str) -> None:
    if not dsn:
        return
    import sentry_sdk

    def scrub(raw: "Event", hint: dict[str, Any]) -> "Event":
        event = cast(dict[str, Any], raw)
        for key in ("request", "breadcrumbs", "user", "extra", "contexts", "logentry"):
            event.pop(key, None)
        for error in event.get("exception", {}).get("values", []):
            error["value"] = error.get("type", "Error")
            for frame in error.get("stacktrace", {}).get("frames", []):
                frame.pop("vars", None)
        return raw

    sentry_sdk.init(
        dsn=dsn,
        send_default_pii=False,
        include_local_variables=False,
        server_name=service,
        before_send=scrub,
    )
