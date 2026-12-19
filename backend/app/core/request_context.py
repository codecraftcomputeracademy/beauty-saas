"""Request correlation with a deliberately small, non-PII logging surface."""

from contextvars import ContextVar
import logging
from time import perf_counter
from uuid import uuid4
from sqlalchemy.exc import DBAPIError, TimeoutError as PoolTimeout

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


request_correlation = ContextVar("request_correlation", default=None)
logger = logging.getLogger("beauty.requests")


def database_busy(exc: Exception) -> bool:
    return isinstance(exc, PoolTimeout) or (
        isinstance(exc, DBAPIError) and getattr(exc.orig, "sqlstate", None) in {"57014", "55P03"}
    )


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Generate our own ID: client-provided IDs must not forge log records.
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        context_token = request_correlation.set(request_id)
        started = perf_counter()
        status_code = 500
        response_started = False

        async def send_with_context(message: Message) -> None:
            nonlocal status_code, response_started
            if message["type"] == "http.response.start":
                response_started = True
                status_code = message["status"]
                headers = MutableHeaders(scope=message)
                headers["X-Request-ID"] = request_id
                # API responses are tenant/user-specific; shared proxy caches must not reuse them.
                headers["Cache-Control"] = "no-store"
                headers["Pragma"] = "no-cache"
                headers["Referrer-Policy"] = "no-referrer"
                headers["X-Content-Type-Options"] = "nosniff"
            await send(message)

        try:
            await self.app(scope, receive, send_with_context)
        except Exception as exc:
            logger.error(
                "request_failed", extra={"request_id": request_id, "exception_type": type(exc).__name__},
            )
            if response_started:
                # A streamed response cannot be replaced after headers were sent.
                raise
            busy = database_busy(exc)
            await JSONResponse(
                {"detail": "Service is busy. Check the saved result before retrying this action." if busy else "Internal server error"},
                status_code=503 if busy else 500,
                headers={"Retry-After": "2"} if busy else None,
            )(scope, receive, send_with_context)
        finally:
            request_correlation.reset(context_token)
            # Route templates omit record IDs. Never log raw URLs, query values,
            # headers, bodies, exception text or authentication credentials.
            route = getattr(scope.get("route"), "path", "unmatched")
            logger.info(
                "request_completed", extra={"request_id": request_id, "method": scope["method"],
                "route_template": route, "status": status_code,
                "duration_ms": round((perf_counter() - started) * 1000, 1)},
            )
