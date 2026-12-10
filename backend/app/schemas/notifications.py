"""Request bodies for the notification and medicine-reminder endpoints. Every value is checked here, so a bad one is a clear 422 and never a 500."""
import json
import re
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictBool, model_validator

from app.services.notification_text import CATEGORIES, LANGUAGES

HHMM = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
SLOTS = ("morning", "afternoon", "evening", "bedtime")
CHANNELS = ("in_app", "push", "email", "sms", "whatsapp")


def _categories(value: dict) -> dict:
    if len(value) > len(CATEGORIES) or any(k not in CATEGORIES for k in value) or any(not isinstance(v, bool) for v in value.values()):
        raise ValueError("categories must be true or false for: " + ", ".join(CATEGORIES))
    return value


def _channels(value: dict) -> dict:
    if len(value) > len(CHANNELS) or any(k not in CHANNELS for k in value) or any(not isinstance(v, bool) for v in value.values()):
        raise ValueError("channels must be true or false for: " + ", ".join(CHANNELS))
    return value


class LeadTimes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    appointment_hours: list[Annotated[int, Field(ge=1, le=336)]] | None = Field(default=None, max_length=4)
    refill_days: int | None = Field(default=None, ge=1, le=14)


class PreferencesIn(BaseModel):
    """Only the fields that are sent are changed."""
    model_config = ConfigDict(extra="forbid")
    categories: Annotated[dict[str, StrictBool], AfterValidator(_categories)] | None = None            # strict: only true or false, never "yes" or 1
    channels: Annotated[dict[str, StrictBool], AfterValidator(_channels)] | None = None
    quiet_start: HHMM | None = None
    quiet_end: HHMM | None = None
    language: Literal["en", "hi", "mr"] | None = None
    lead_times: LeadTimes | None = None
    medicine_times: dict[Literal["morning", "afternoon", "evening", "bedtime"], HHMM] | None = None
    show_details_on_lock_screen: StrictBool | None = None
    daily_cap: int | None = Field(default=None, ge=1, le=20)


class DeviceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    platform: Literal["web", "android", "ios"]
    token: str = Field(min_length=20, max_length=4096)
    label: str | None = Field(default=None, max_length=60)

    @model_validator(mode="after")
    def check_token(self):
        if self.platform == "web":
            try:
                sub = json.loads(self.token)
                ok = isinstance(sub, dict) and re.fullmatch(r"https://[^\s]{8,480}", str(sub.get("endpoint", ""))) and isinstance(sub.get("keys"), dict) \
                    and all(isinstance(sub["keys"].get(k), str) and 8 <= len(sub["keys"][k]) <= 200 for k in ("p256dh", "auth"))
            except ValueError:
                ok = False
            if not ok:
                raise ValueError("A web device needs a push subscription with an https endpoint and keys.")
        elif not re.fullmatch(r"[A-Za-z0-9:_\-.]{20,4096}", self.token):
            raise ValueError("The device token has characters that are not allowed.")
        if self.label is not None:
            self.label = " ".join(re.sub(r"[<>]", "", self.label).split()) or None
        return self


class ConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    times: list[HHMM] | None = Field(default=None, min_length=1, max_length=6)
    days: int | None = Field(default=None, ge=1, le=365)
