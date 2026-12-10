import jwt
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.audit import log_event
from app.core.security import decode_access_token

# Deny by default: every path not listed here needs a valid JWT.
PUBLIC_PATHS = {"/health", "/auth/login", "/docs", "/redoc", "/openapi.json"}


def _unauthorized(detail: str) -> JSONResponse:
    return JSONResponse(
        status_code=401, content={"detail": detail}, headers={"WWW-Authenticate": "Bearer"}
    )


class TenantAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method == "OPTIONS" or request.url.path in PUBLIC_PATHS:
            return await call_next(request)

        scheme, _, token = request.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            await run_in_threadpool(
                log_event, "auth_fail", None, None,
                {"reason": "missing_token", "path": request.url.path},
            )
            return _unauthorized("Not authenticated")

        try:
            request.state.user = decode_access_token(token)
        except jwt.PyJWTError as exc:
            await run_in_threadpool(
                log_event, "auth_fail", None, None,
                {"reason": type(exc).__name__, "path": request.url.path},
            )
            return _unauthorized("Invalid or expired token")

        return await call_next(request)