"""Delivery channels. Every sender has the same interface: send(to, message) -> SendResult.

* ConsoleSender: development and tests; keeps what it "sent" in memory and logs it.
* FCMSender: Firebase Cloud Messaging HTTP v1 (push to Android/iOS/web device tokens).
* TwilioSender: SMS or WhatsApp via Twilio's Messages API.
  India note: commercial SMS needs DLT registration (sender ID + message templates approved under TRAI rules),
  and WhatsApp messages sent outside a 24-hour user session need pre-approved templates. Without those, real
  sends will be blocked by the operator. Keep this in mind before switching NOTIFY_CHANNEL_SMS to twilio.
"""
from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx

log = logging.getLogger("agrimind.notify")


@dataclass
class Message:
    title: str
    body: str
    data: dict = field(default_factory=dict)


@dataclass
class SendResult:
    ok: bool
    provider_id: str | None = None
    error: str | None = None
    retryable: bool = True


class ConsoleSender:
    def __init__(self, fail_for: set[str] | None = None):
        self.sent: list[tuple[str, Message]] = []
        self.fail_for = fail_for or set()

    def send(self, to: str, msg: Message) -> SendResult:
        if to in self.fail_for:
            return SendResult(False, error="simulated failure")
        self.sent.append((to, msg))
        log.info("notify console -> %s… | %s", to[:6], msg.title)
        return SendResult(True, provider_id=f"console-{len(self.sent)}")


class FCMSender:
    """token_provider returns a short-lived OAuth access token (google-auth service account in prod)."""

    def __init__(self, project_id: str, token_provider: Callable[[], str], client: httpx.Client | None = None):
        self.url = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
        self.token_provider = token_provider
        self.client = client or httpx.Client(timeout=20)

    def send(self, to: str, msg: Message) -> SendResult:
        body = {"message": {"token": to, "notification": {"title": msg.title, "body": msg.body},
                            "data": {k: str(v) for k, v in msg.data.items()},
                            "android": {"priority": "high"}}}
        r = self.client.post(self.url, json=body, headers={"Authorization": f"Bearer {self.token_provider()}"})
        if r.status_code == 200:
            return SendResult(True, provider_id=r.json().get("name"))
        # 404 UNREGISTERED / 400 INVALID_ARGUMENT -> token is dead; don't retry
        return SendResult(False, error=f"FCM {r.status_code}: {r.text[:200]}", retryable=r.status_code >= 500 or r.status_code == 429)


def google_token_provider(credentials_json: str) -> Callable[[], str]:  # pragma: no cover - needs google-auth
    from google.auth.transport.requests import Request
    from google.oauth2 import service_account
    creds = service_account.Credentials.from_service_account_info(
        json.loads(credentials_json), scopes=["https://www.googleapis.com/auth/firebase.messaging"])

    def get() -> str:
        if not creds.valid:
            creds.refresh(Request())
        return creds.token
    return get


class TwilioSender:
    def __init__(self, account_sid: str, auth_token: str, from_: str, whatsapp: bool = False,
                 client: httpx.Client | None = None):
        self.url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
        self.auth = (account_sid, auth_token)
        self.from_ = f"whatsapp:{from_}" if whatsapp else from_
        self.whatsapp = whatsapp
        self.client = client or httpx.Client(timeout=20)

    def send(self, to: str, msg: Message) -> SendResult:
        dest = f"whatsapp:{to}" if self.whatsapp else to
        r = self.client.post(self.url, data={"From": self.from_, "To": dest, "Body": msg.body}, auth=self.auth)
        if r.status_code in (200, 201):
            return SendResult(True, provider_id=r.json().get("sid"))
        return SendResult(False, error=f"Twilio {r.status_code}: {r.text[:200]}", retryable=r.status_code >= 500)


def build_senders(s) -> dict:
    """Channel name -> sender, from settings."""
    out = {}
    out["push"] = (FCMSender(s.fcm_project_id, google_token_provider(s.fcm_credentials_json))
                   if s.notify_channel_push == "fcm" else ConsoleSender())
    if s.notify_channel_sms == "twilio":
        out["sms"] = TwilioSender(s.twilio_account_sid, s.twilio_auth_token, s.twilio_sms_from)
        out["whatsapp"] = TwilioSender(s.twilio_account_sid, s.twilio_auth_token, s.twilio_whatsapp_from, whatsapp=True)
    else:
        out["sms"] = out["whatsapp"] = ConsoleSender()
    return out
