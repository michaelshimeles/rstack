from courier.flows.invite import send_invite
from courier.models import User

from .fakes import FakeClient


def test_sends_invite():
    client = FakeClient()
    assert send_invite(client, User("ada@example.com", "Ada"), "bob@example.com", sleep=lambda s: None)
    to, subject, body = client.sent[0]
    assert to == "bob@example.com"
    assert subject == "Ada invited you to Courier"
    assert "ada@example.com" in body
