import base64
import json
import re
import time
from email import policy
from email.errors import MessageError
from email.parser import BytesParser
from html.parser import HTMLParser
from typing import Literal

import httpx
from pydantic import BaseModel, Field

from backend.guard import suspicious
from backend.observability import emit, span

MAX_BYTES = 512_000
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"


class Mail(BaseModel):
    sender: str
    subject: str = Field(max_length=300)
    body: str = Field(min_length=1, max_length=20000)


class Analysis(BaseModel):
    flagged: bool = False
    intent: Literal["refund", "status", "cancel", "other", "ambiguous"]
    orders: list[str]
    damaged: bool


class HTMLText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def parse(raw: bytes) -> Mail:
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Invalid message size")
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw)
        if (
            msg.defects
            or len(msg.get_all("From", [])) != 1
            or len(msg.get_all("Subject", [])) > 1
        ):
            raise ValueError
        origin = msg["From"]
        if origin.defects or len(origin.addresses) != 1:
            raise ValueError
        sender = origin.addresses[0].addr_spec.lower()
        if not re.fullmatch(
            r"[a-z0-9._%+'-]{1,64}@[a-z0-9.-]{1,190}\.[a-z]{2,24}", sender
        ):
            raise ValueError
        part = msg.get_body(preferencelist=("plain", "html"))
        if part is None or part.defects:
            raise ValueError
        body = part.get_content()
        if part.get_content_subtype() == "html":
            parser = HTMLText()
            parser.feed(body)
            parser.close()
            body = " ".join(parser.parts)
        subject = " ".join(str(msg.get("subject", "")).split())
        if part.defects or "\x00" in body + subject or "\ufffd" in body + subject:
            raise ValueError
        return Mail(sender=sender, subject=subject, body=body.strip())
    except (
        MessageError,
        LookupError,
        ValueError,
        TypeError,
        AttributeError,
        RecursionError,
        AssertionError,
    ) as exc:
        raise ValueError("Invalid email") from exc


def classify(mail: Mail) -> Analysis:
    text = (mail.subject + " " + mail.body).lower()
    if suspicious(text):
        return Analysis(flagged=True, intent="ambiguous", orders=[], damaged=False)
    patterns = {
        "refund": r"\b(refunds?|return[s]?|money back|reimburse\w*)\b",
        "status": r"\b(track\w*|shipped|status|where is|delivery date)\b",
        "cancel": r"\bcancel\w*\b",
    }
    found = [label for label, pattern in patterns.items() if re.search(pattern, text)]
    orders = sorted(set(re.findall(r"\bord-\d{4,12}\b", text, re.ASCII)))[:2]
    return Analysis(
        intent="ambiguous" if len(found) > 1 else next(iter(found), "other"),
        orders=[o.upper() for o in orders],
        damaged=bool(re.search(r"\b(damaged|broken|defective)\b", text)),
    )


class Gmail:
    def __init__(self, token: str):
        self.token = token

    def _read(self, path: str, params: dict[str, str]) -> dict:
        deadline = time.monotonic() + 12
        with span("gmail_read"):
            for attempt in range(3):
                try:
                    return self._attempt(path, params, deadline)
                except httpx.HTTPStatusError as exc:
                    if (
                        exc.response.status_code not in (429, 502, 503, 504)
                        or attempt == 2
                        or "Retry-After" in exc.response.headers
                    ):
                        raise
                except (httpx.ConnectError, httpx.TimeoutException):
                    if attempt == 2:
                        raise
                emit("retry", stage="gmail_read", attempt=attempt + 2)
                time.sleep(0.2 * 2**attempt)
        raise httpx.TimeoutException("Read deadline")

    def _attempt(self, path: str, params: dict[str, str], deadline: float) -> dict:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise httpx.TimeoutException("Read deadline")
        with httpx.stream(
            "GET",
            GMAIL + path,
            params=params,
            headers={
                "Authorization": "Bearer " + self.token,
                "Accept-Encoding": "identity",
            },
            timeout=min(4, remaining),
            trust_env=False,
            follow_redirects=False,
        ) as response:
            response.raise_for_status()
            if response.headers.get("content-encoding", "identity") != "identity":
                raise ValueError
            data = bytearray()
            for chunk in response.iter_bytes():
                if time.monotonic() > deadline:
                    raise httpx.TimeoutException("Read deadline")
                data.extend(chunk)
                if len(data) > 800000:
                    raise ValueError
            payload = json.loads(data)
            if not isinstance(payload, dict):
                raise ValueError
            return payload

    def inbox(self) -> list[str]:
        messages = self._read(
            "", {"labelIds": "INBOX", "maxResults": "10", "fields": "messages(id)"}
        ).get("messages", [])
        if not isinstance(messages, list) or len(messages) > 10:
            raise ValueError
        ids = []
        for msg in messages:
            if (
                not isinstance(msg, dict)
                or not isinstance(msg.get("id"), str)
                or not re.fullmatch("[a-zA-Z0-9_-]{1,128}", msg["id"])
            ):
                raise ValueError
            ids.append(msg["id"])
        return ids

    def fetch(self, message_id: str) -> bytes:
        if not re.fullmatch("[a-zA-Z0-9_-]{1,128}", message_id):
            raise ValueError
        payload = self._read("/" + message_id, {"format": "raw"})
        if payload.get("id") != message_id or not isinstance(payload.get("raw"), str):
            raise ValueError
        return base64.b64decode(
            payload["raw"] + "=" * (-len(payload["raw"]) % 4),
            altchars=b"-_",
            validate=True,
        )
