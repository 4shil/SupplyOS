from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.services.security import (
    get_or_create_admin_passcode,
    is_remote_request,
    issue_auth_token,
    verify_auth_token,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    passcode: str = Field(..., min_length=1, max_length=128)


@router.get("/status")
def auth_status(request: Request):
    remote = is_remote_request(request)
    token = request.cookies.get("supplyos_session", "")
    if not token:
        auth_hdr = request.headers.get("authorization", "")
        if auth_hdr.lower().startswith("bearer "):
            token = auth_hdr[7:].strip()
    authenticated = (not remote) or (bool(token) and verify_auth_token(token))
    return {"auth_required": remote, "authenticated": authenticated}
