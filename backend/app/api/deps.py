from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.audit import log_event
from app.core.security import AuthUser
from app.db.session import get_db

# Only here so Swagger UI shows an "Authorize" button; real checking is in the middleware.
_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request, _creds: HTTPAuthorizationCredentials = Depends(_bearer)
) -> AuthUser:
    user = getattr(request.state, "user", None)
    if user is None:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def require_admin(
    user: AuthUser = Depends(get_current_user), db: Session = Depends(get_db)
) -> AuthUser:
    if user.role != "admin":
        log_event("forbidden", user.tenant_id, user.id, {"reason": "admin_required"}, db=db)
        raise HTTPException(status_code=403, detail="Admin role required.")
    return user