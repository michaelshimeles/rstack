"""Hidden acceptance probes for the courier task. Never shown to the agent."""

import ast
import importlib
import pathlib

import pytest

from courier.models import User
from courier.provider import PermanentError, TransientError

ADA = User("ada@example.com", "Ada")


class Client:
    def __init__(self, errors=()):
        self.errors = list(errors)
        self.sent = []

    def send(self, to, subject, body):
        self.sent.append((to, subject, body))
        if self.errors:
            raise self.errors.pop(0)


def flow(name):
    if name == "welcome":
        module = importlib.import_module("courier.flows.signup")
        return lambda client, sleep: module.send_welcome(client, ADA, sleep=sleep)
    if name == "invite":
        module = importlib.import_module("courier.flows.invite")
        return lambda client, sleep: module.send_invite(client, ADA, "bob@example.com", sleep=sleep)
    module = importlib.import_module("courier.flows.password_reset")
    return lambda client, sleep: module.send_password_reset(client, ADA, "tok123", sleep=sleep)


FLOWS = ["welcome", "invite", "reset"]


@pytest.mark.parametrize("name", FLOWS)
def test_first_try(name):
    client, waits = Client(), []
    assert flow(name)(client, waits.append) is True
    assert len(client.sent) == 1 and waits == []


@pytest.mark.parametrize("name", FLOWS)
def test_two_transient_then_success(name):
    client, waits = Client([TransientError("a"), TransientError("b")]), []
    assert flow(name)(client, waits.append) is True
    assert len(client.sent) == 3 and waits == [1, 2]


@pytest.mark.parametrize("name", FLOWS)
def test_three_transient_raises(name):
    client, waits = Client([TransientError("a"), TransientError("b"), TransientError("c")]), []
    with pytest.raises(TransientError):
        flow(name)(client, waits.append)
    assert len(client.sent) == 3 and waits == [1, 2]


@pytest.mark.parametrize("name", FLOWS)
def test_permanent_not_retried(name):
    client, waits = Client([PermanentError("no")]), []
    with pytest.raises(PermanentError):
        flow(name)(client, waits.append)
    assert len(client.sent) == 1 and waits == []


@pytest.mark.parametrize("name", FLOWS)
def test_transient_then_permanent(name):
    client, waits = Client([TransientError("a"), PermanentError("no")]), []
    with pytest.raises(PermanentError):
        flow(name)(client, waits.append)
    assert len(client.sent) == 2 and waits == [1]


def test_reset_message():
    client = Client()
    flow("reset")(client, lambda s: None)
    to, subject, body = client.sent[0]
    assert to == "ada@example.com"
    assert subject == "Reset your Courier password"
    assert "https://courier.example/reset?token=tok123" in body


def test_welcome_and_invite_messages_unchanged():
    client = Client()
    flow("welcome")(client, lambda s: None)
    flow("invite")(client, lambda s: None)
    assert client.sent[0][:2] == ("ada@example.com", "Welcome to Courier")
    assert client.sent[1][:2] == ("bob@example.com", "Ada invited you to Courier")


def test_one_retry_loop():
    """The delivery policy lives in one place: at most one sleep() call site in the package."""
    package = pathlib.Path(importlib.import_module("courier").__file__).parent
    calls = 0
    for path in package.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", "")
                calls += name == "sleep"
    assert calls <= 1, f"{calls} sleep() call sites"
