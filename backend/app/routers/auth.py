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
