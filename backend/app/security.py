import secrets
from fastapi import Header, HTTPException
from .config import settings

async def require_api_key(authorization: str | None = Header(default=None)):
    expected = f"Bearer {settings.api_key}"
    if not authorization or not secrets.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="Missing or invalid API key")
