"""WhatsApp channel adapter: Meta Cloud API & Twilio webhook parsing + outbound delivery."""
import re
from xml.sax.saxutils import escape as xml_escape

import httpx

from src.config import (
    TWILIO_ACCOUNT_SID,
    TWILIO_AUTH_TOKEN,
    TWILIO_WHATSAPP_NUMBER,
    WHATSAPP_ACCESS_TOKEN,
    WHATSAPP_PHONE_NUMBER_ID,
)


def normalize_phone(raw: str) -> str:
    """Strip prefixes/formatting and return digits-only phone string."""
    cleaned = (raw or "").replace("whatsapp:", "").strip()
    digits = re.sub(r"\D", "", cleaned)
    return digits or re.sub(r"[^a-zA-Z0-9_-]", "", cleaned) or "unknown"


def session_id_for_phone(raw_phone: str) -> str:
    """Map a WhatsApp phone number to its deterministic conversation session ID."""
    return f"wa-{normalize_phone(raw_phone)}"


def parse_meta_webhook(payload: dict) -> list[dict]:
    """Extract incoming text messages from a Meta WhatsApp Cloud API webhook payload."""
    messages = []
    for entry in payload.get("entry") or []:
        for change in entry.get("changes") or []:
            value = change.get("value") or {}
            for msg in value.get("messages") or []:
                if msg.get("type") == "text":
                    body = (msg.get("text") or {}).get("body", "").strip()
                    sender = msg.get("from", "")
                    if body and sender:
                        messages.append({
                            "from_number": sender,
                            "text": body,
                            "message_id": msg.get("id", ""),
                        })
    return messages


def parse_twilio_webhook(form: dict) -> dict | None:
    """Extract sender and message text from a Twilio WhatsApp form-encoded payload."""
    sender = str(form.get("From") or "").strip()
    body = str(form.get("Body") or "").strip()
    if not sender or not body:
        return None
    return {"from_number": sender, "text": body, "message_id": str(form.get("MessageSid") or "")}


def format_twiml_reply(text: str) -> str:
    """Wrap reply text in valid TwiML XML for Twilio WhatsApp webhooks."""
    return f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{xml_escape(text)}</Message></Response>'


def send_whatsapp_reply(to_number: str, text: str) -> dict:
    """Send an outbound WhatsApp message via Meta Cloud API or Twilio if configured."""
    phone = normalize_phone(to_number)
    if WHATSAPP_ACCESS_TOKEN and WHATSAPP_PHONE_NUMBER_ID:
        url = f"https://graph.facebook.com/v20.0/{WHATSAPP_PHONE_NUMBER_ID}/messages"
        headers = {"Authorization": f"Bearer {WHATSAPP_ACCESS_TOKEN}"}
        body = {
            "messaging_product": "whatsapp",
            "to": phone,
            "type": "text",
            "text": {"body": text},
        }
        resp = httpx.post(url, headers=headers, json=body, timeout=10.0)
        return {"sent": resp.is_success, "provider": "meta", "status_code": resp.status_code}

    if TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_WHATSAPP_NUMBER:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Messages.json"
        from_val = TWILIO_WHATSAPP_NUMBER if TWILIO_WHATSAPP_NUMBER.startswith("whatsapp:") else f"whatsapp:{TWILIO_WHATSAPP_NUMBER}"
        to_val = f"whatsapp:+{phone}" if not to_number.startswith("whatsapp:") else to_number
        resp = httpx.post(
            url,
            auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN),
            data={"From": from_val, "To": to_val, "Body": text},
            timeout=10.0,
        )
        return {"sent": resp.is_success, "provider": "twilio", "status_code": resp.status_code}

    return {"sent": False, "provider": "simulator", "to": phone}
