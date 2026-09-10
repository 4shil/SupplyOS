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


@router.post("/login")
def login(payload: LoginRequest, response: Response):
    expected = get_or_create_admin_passcode()
    if payload.passcode.strip() != expected:
        raise HTTPException(status_code=401, detail="Invalid access passcode")
    tok = issue_auth_token()
    response.set_cookie(
        key="supplyos_session",
        value=tok,
        httponly=True,
        samesite="lax",
        max_age=86400 * 7,
    )
    return {"authenticated": True, "token": tok}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie("supplyos_session")
    return {"authenticated": False}
