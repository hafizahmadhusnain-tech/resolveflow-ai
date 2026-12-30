from base64 import urlsafe_b64encode
from contextlib import nullcontext
from datetime import date, timedelta
from unittest.mock import patch

import httpx
import pytest

from backend.support.api import DEMO
from backend.support.mail import Gmail, Mail, classify, parse
from backend.support.models import Order, Policy
from backend.support.workflow import CATALOG, compose, embed


@pytest.mark.parametrize(
    ("body", "intent"),
    [
        ("Return my damaged order", "refund"),
        ("Where is my order?", "status"),
        ("Cancel this", "cancel"),
        ("hello", "other"),
        ("cancel and refund", "ambiguous"),
    ],
)
def test_intent(body: str, intent: str) -> None:
    result = classify(
        Mail(sender="buyer@example.test", subject="ord-1001", body=body + " ORD-1001")
    )
    assert result.intent == intent
    assert result.orders == ["ORD-1001"]


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"x" * 512001,
        b"From: bad\n\nrefund",
        b"From: a@example.org\nFrom: b@example.org\n\nhello",
        b"From: a@example.org\n\n",
        b"From: a@example.org\n\ntext\x00here",
    ],
)
def test_bad_mail(raw: bytes) -> None:
    with pytest.raises(ValueError):
        parse(raw)


def test_mime() -> None:
    mail = parse(
        b"From: Buyer <BUYER@example.test>\r\nContent-Type: multipart/mixed; boundary=x\r\n\r\n--x\r\nContent-Type: text/html\r\n\r\n<p>return ORD-1001</p>\r\n--x\r\nContent-Type: text/plain\r\nContent-Disposition: attachment\r\n\r\ncancel ORD-4321\r\n--x--\r\n"
    )
    assert mail.sender == "buyer@example.test"
    assert mail.body == "return ORD-1001"


def test_gmail() -> None:
    request = httpx.Request("GET", "https://example.test")
    response = httpx.Response(
        200,
        json={"id": "a1", "raw": urlsafe_b64encode(DEMO).decode().rstrip("=")},
        request=request,
    )
    with patch("httpx.stream", return_value=nullcontext(response)) as stream:
        assert Gmail("mock").fetch("a1") == DEMO
        assert stream.call_args.args[0] == "GET"
        with pytest.raises(ValueError):
            Gmail("mock").fetch("../")
    with patch(
        "httpx.stream", return_value=nullcontext(httpx.Response(403, request=request))
    ):
        with pytest.raises(httpx.HTTPStatusError):
            Gmail("mock").fetch("a1")


def test_inbox() -> None:
    with patch.object(
        Gmail, "_read", return_value={"messages": [{"id": "abc"}]}
    ) as read:
        assert Gmail("mock").inbox() == ["abc"]
        read.return_value = {"messages": [{"id": "../"}]}
        with pytest.raises(ValueError):
            Gmail("mock").inbox()


def test_invalid_record() -> None:
    from backend.support.provision import Batch

    with pytest.raises(ValueError):
        Batch.model_validate(
            {
                "records": [
                    {
                        "email": "invalid",
                        "verified": "yes",
                        "reference": "ORD-1",
                        "delivered": None,
                    }
                ]
            }
        )


def test_window() -> None:
    today = date.today()
    body = CATALOG["standard-v1"]
    policy = Policy(code="standard-v1", body=body, embedding=embed(body))
    analysis = classify(parse(DEMO))
    for days in (30, 31):
        order = Order(delivered=today - timedelta(days=days))
        reply = compose(analysis, order, policy, today)
        assert ("passed" in reply) == (days > 30)
        assert body in reply
    assert body not in compose(analysis, None, policy, today)
