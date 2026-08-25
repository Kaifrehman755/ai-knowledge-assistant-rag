import logging
import sys
import contextvars

# Global request ID context variable
request_id_ctx = contextvars.ContextVar("request_id", default="-")

class CorrelationIdFilter(logging.Filter):
    """
    Python logging filter that injects the current request correlation ID
    into logging records from a thread-safe contextvar.
    """
    def filter(self, record):
        record.request_id = request_id_ctx.get()
        return True

def setup_logging() -> None:
    # Setup StreamHandler and attach filter
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(CorrelationIdFilter())
    
    # Configure root logger
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] [ReqID: %(request_id)s] %(name)s - %(message)s",
        handlers=[handler]
    )

    # Disable spammy logs from third-party libraries if any
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.error").setLevel(logging.INFO)
