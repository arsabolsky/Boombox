"""Server-wide settings, with the environment as the default for each field."""

import os
import re
from dataclasses import dataclass
from hmac import compare_digest
from typing import Annotated

from cryptography.fernet import Fernet
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response

from storage.database import get_setting, update_setting_fields

DEFAULTS = {
    "AI_PROVIDER": "openai",
    "TRIAGE_PROVIDER": "jev",
    "OPENAI_MODEL": "gpt-6.1-sol",
    "OPENAI_REASONING_EFFORT": "low",
    "JUDGE_MODEL": "",
    "JEV_MODEL": "jev-latest",
    "COPILOT_MODEL": "auto",
}
CHOICES = {
    "AI_PROVIDER": {"openai", "copilot"},
    "TRIAGE_PROVIDER": {"jev", "copilot"},
    "OPENAI_REASONING_EFFORT": {"minimal", "low", "medium", "high"},
}
SECRET_FIELDS = ("DISCORD_WEBHOOK_URL", "OPENAI_API_KEY", "TYPESAFE_API_KEY", "COPILOT_GITHUB_TOKEN")
SETTINGS_KEY = "platform_configuration"

router = APIRouter(prefix="/api/v1/platform-settings", tags=["dashboard"])


def _cipher():
    key = os.getenv("BOOMBOX_SETTINGS_ENCRYPTION_KEY", "").strip()
    try:
        return Fernet(key)
    except ValueError:
        return None


def _admin_key() -> str:
    key = os.getenv("BOOMBOX_SETTINGS_ADMIN_KEY", "").strip()
    return key if len(key) >= 32 else ""


def require_settings_admin(admin_key: Annotated[str | None, Header(alias="X-Settings-Key")] = None):
    expected = _admin_key()
    if not expected or _cipher() is None:
        raise HTTPException(status_code=503, detail="Platform settings editing is disabled on this server.")
    if not admin_key or not compare_digest(admin_key.encode(), expected.encode()):
        raise HTTPException(status_code=403, detail="Enter the platform settings key to save changes.")


@dataclass
class PlatformConfig:
    overrides: dict[str, str]

    def value(self, name: str) -> str:
        return self.overrides.get(name, os.getenv(name, DEFAULTS[name]).strip())

    def secret(self, name: str) -> str:
        if name not in self.overrides:
            return os.getenv(name, "").strip()
        cipher = _cipher()
        if cipher is None:
            raise RuntimeError("Server settings encryption key is unavailable.")
        return cipher.decrypt(self.overrides[name].encode()).decode()

    def configured(self, name: str) -> bool:
        return bool(self.overrides.get(name) or os.getenv(name, "").strip())


def configuration() -> PlatformConfig:
    return PlatformConfig(get_setting(SETTINGS_KEY, {}))


def describe_config(config: PlatformConfig):
    return {
        "editable": bool(_admin_key() and _cipher()),
        "values": {name: config.value(name) for name in DEFAULTS},
        "configured": {name: config.configured(name) for name in SECRET_FIELDS},
    }


@router.get("")
def get_platform_settings(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return describe_config(configuration())


def validate_change(name: str, value: object) -> str:
    if name not in DEFAULTS and name not in SECRET_FIELDS:
        raise HTTPException(status_code=422, detail="This setting cannot be changed from the dashboard.")
    if not isinstance(value, str):
        raise HTTPException(status_code=422, detail=f"Enter a value for {name}.")
    value = value.strip()
    if len(value) > 4096 or any(ord(character) < 32 or ord(character) > 126 for character in value):
        raise HTTPException(status_code=422, detail=f"Enter a single-line value for {name}.")
    if name == "DISCORD_WEBHOOK_URL":
        if not re.fullmatch(r"https://discord\.com/api/(?:v[0-9]+/)?webhooks/[0-9]+/[A-Za-z0-9_-]+", value):
            raise HTTPException(status_code=422, detail="Enter an HTTPS webhook URL from Discord.")
    elif name in CHOICES and value not in CHOICES[name]:
        raise HTTPException(status_code=422, detail=f"Choose a supported value for {name}.")
    elif not value and name != "JUDGE_MODEL":
        raise HTTPException(status_code=422, detail=f"Enter a value for {name}.")
    return value


async def read_changes(request: Request):
    body = await request.body()
    if len(body) > 32768:
        raise HTTPException(status_code=413, detail="The platform settings request is too large.")
    # Validate here so request errors never include raw secret values.
    try:
        changes = await request.json()
    except (ValueError, UnicodeError):
        raise HTTPException(status_code=422, detail="Send an object with the settings to change.") from None
    if not isinstance(changes, dict) or not changes:
        raise HTTPException(status_code=422, detail="Send at least one setting to change.")
    return {name: validate_change(name, value) for name, value in changes.items()}


@router.patch("", dependencies=[Depends(require_settings_admin)])
def change_platform_settings(response: Response, updates: Annotated[dict[str, str], Depends(read_changes)]):
    cipher = _cipher()
    if cipher is None:
        raise HTTPException(status_code=503, detail="Platform settings editing is disabled on this server.")
    for name in updates.keys() & set(SECRET_FIELDS):
        updates[name] = cipher.encrypt(updates[name].encode()).decode()
    update_setting_fields(SETTINGS_KEY, updates)
    response.headers["Cache-Control"] = "no-store"
    return describe_config(configuration())
