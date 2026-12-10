"""The channels a notification can leave the app by. Each is an adapter with one method, send(); the rest of the system does not know which provider is behind it.

- While `notifications_log_only` is on (the default) every adapter only records that it would have sent: nothing real leaves the machine in development or in tests.
- push: web push with VAPID (pywebpush, when installed and the keys are set) for browser subscriptions; Android and iOS tokens go to the native adapter (FCM / APNs), which is not built yet.
- email: the SMTP settings of the integrations module. sms / whatsapp: no provider yet; they refuse to send, so nothing is ever claimed as sent that was not.
The text handed to an adapter is the generic OUTSIDE text (see notification_text), never the in-app title and body.
"""
import json
import logging
import smtplib
from dataclasses import dataclass, field
from email.message import EmailMessage

from app.core.config import get_settings

log = logging.getLogger(__name__)

SENT_LOG: list[dict] = []                      # what the log-only adapters recorded (read by the tests; the real log gets ids only, never the text)


class ChannelError(Exception):
    """A delivery failed. `retry=False` means trying again cannot help (no provider, a dead subscription)."""

    def __init__(self, reason: str, retry: bool = True):
        super().__init__(reason)
        self.reason, self.retry = reason[:200], retry


@dataclass
class Outgoing:
    channel: str
    user_id: int
    notification_id: int
    title: str
    body: str
    address: str | None = None                  # e-mail address or phone number
    devices: list = field(default_factory=list)  # (platform, token) pairs, push only
    unsubscribe_url: str | None = None
    link: str = "/"                               # a path inside the app (no details): where a tap on the push opens


class Adapter:
    name = ""

    def send(self, message: Outgoing) -> None:
        raise NotImplementedError


class LogOnlyAdapter(Adapter):
    def __init__(self, name: str):
        self.name = name

    def send(self, message: Outgoing) -> None:
        SENT_LOG.append({"channel": message.channel, "user_id": message.user_id, "notification_id": message.notification_id, "title": message.title, "body": message.body,
                         "address": message.address, "devices": len(message.devices), "unsubscribe_url": message.unsubscribe_url})
        log.info("notification %s would be sent by %s (log-only)", message.notification_id, message.channel)


class WebPushAdapter(Adapter):
    name = "push"

    def send(self, message: Outgoing) -> None:
        s = get_settings()
        if not (s.vapid_public_key and s.vapid_private_key):
            raise ChannelError("Web push keys are not set.", retry=False)
        try:
            from pywebpush import WebPushException, webpush
        except ImportError:
            raise ChannelError("pywebpush is not installed.", retry=False)
        sent = 0
        payload = json.dumps({"title": message.title, "body": message.body, "tag": f"n{message.notification_id}", "url": message.link})
        for platform, token in message.devices:
            if platform != "web":
                continue                                                           # android / ios: the native adapter (FCM / APNs) is not built yet
            try:
                webpush(subscription_info=json.loads(token), data=payload, vapid_private_key=s.vapid_private_key, vapid_claims={"sub": s.vapid_subject}, ttl=3600)
                sent += 1
            except WebPushException as exc:
                dead = getattr(getattr(exc, "response", None), "status_code", None) in (404, 410)
                if not dead:
                    raise ChannelError("The push service refused the message.")
            except ValueError:
                continue
        if not sent:
            raise ChannelError("No web device could be reached.", retry=False)


class EmailAdapter(Adapter):
    name = "email"

    def send(self, message: Outgoing) -> None:
        s = get_settings()
        if not (s.smtp_host and s.smtp_from):
            raise ChannelError("E-mail is not set up.", retry=False)
        mail = EmailMessage()
        mail["From"], mail["To"], mail["Subject"] = s.smtp_from, message.address, message.title
        footer = f"\n\nTo stop these e-mails: {message.unsubscribe_url}" if message.unsubscribe_url else ""
        mail.set_content(f"{message.body}\n\nOpen HealthWise AI to see the details.{footer}")
        try:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15) as smtp:
                smtp.starttls()
                if s.smtp_user:
                    smtp.login(s.smtp_user, s.smtp_password)
                smtp.send_message(mail)
        except Exception as exc:
            raise ChannelError(f"E-mail could not be sent ({type(exc).__name__}).")


class NotConfiguredAdapter(Adapter):
    def __init__(self, name: str):
        self.name = name

    def send(self, message: Outgoing) -> None:
        raise ChannelError(f"No {self.name} provider is set up.", retry=False)


_OVERRIDES: dict[str, Adapter] = {}


def set_adapter(channel: str, adapter: Adapter | None) -> None:
    """Swap the adapter of a channel (a different provider, or a fake in a test). None puts the default back."""
    if adapter is None:
        _OVERRIDES.pop(channel, None)
    else:
        _OVERRIDES[channel] = adapter


def get_adapter(channel: str) -> Adapter:
    if channel in _OVERRIDES:
        return _OVERRIDES[channel]
    if get_settings().notifications_log_only:
        return LogOnlyAdapter(channel)
    return {"push": WebPushAdapter(), "email": EmailAdapter()}.get(channel) or NotConfiguredAdapter(channel)
