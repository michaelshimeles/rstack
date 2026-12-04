from courier.flows.signup import send_welcome
from courier.models import User
from courier.provider import TransientError

from .fakes import FakeClient


def test_sends_welcome():
    client = FakeClient()
    assert send_welcome(client, User("ada@example.com", "Ada"), sleep=lambda s: None)
    assert client.sent[0][:2] == ("ada@example.com", "Welcome to Courier")


def test_retries_transient_error():
    client = FakeClient([TransientError("busy")])
    waits = []
    assert send_welcome(client, User("ada@example.com", "Ada"), sleep=waits.append)
    assert len(client.sent) == 2
    assert waits == [1]
