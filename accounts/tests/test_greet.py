"""polaris-greet against a fake greetd socket."""
import io
import json
import socket
import struct
import threading

import pytest

from polaris_accounts import greet

SECRET = {"type": "auth_message", "auth_message_type": "secret", "auth_message": "Password:"}
SUCCESS = {"type": "success"}
AUTH_ERROR = {"type": "error", "error_type": "auth_error", "description": "pam_authenticate"}


def frame(obj):
    data = json.dumps(obj).encode()
    return struct.pack("=I", len(data)) + data


class FakeGreetd:
    """Replies with a scripted list; items may be raw bytes to send as they are."""

    def __init__(self, path, replies):
        self.path, self.replies, self.requests = path, list(replies), []
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.bind(path)
        self.sock.listen(1)
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def read(self, conn, size):
        data = b""
        while len(data) < size:
            chunk = conn.recv(size - len(data))
            if not chunk:
                raise ConnectionError
            data += chunk
        return data

    def serve(self):
        conn, _ = self.sock.accept()
        with conn:
            try:
                while True:
                    size = struct.unpack("=I", self.read(conn, 4))[0]
                    self.requests.append(json.loads(self.read(conn, size)))
                    if not self.replies:
                        return
                    reply = self.replies.pop(0)
                    if isinstance(reply, bytes):
                        conn.sendall(reply)
                        return
                    # byte by byte: the client must reassemble partial reads
                    for byte in frame(reply):
                        conn.sendall(bytes([byte]))
            except (ConnectionError, OSError):
                pass

    def types(self):
        self.thread.join(2)
        return [r["type"] for r in self.requests]


class Accounts:
    def __init__(self, has_pin=True, locked_for=0, session="polaris", fail=None):
        self.info = {"ok": True, "id": "anna", "has_pin": has_pin, "pin_length": 4,
                     "locked_for": locked_for, "attempts_left": 5, "session": session}
        self.calls, self.after, self.fail = [], None, fail

    def __call__(self, request):
        self.calls.append(request)
        if self.fail:
            return self.fail
        if request["op"] == "login_info":
            if self.after and len([c for c in self.calls if c["op"] == "login_info"]) > 1:
                return {**self.info, **self.after}
            return dict(self.info)
        if request["op"] == "sessions":
            return {"ok": True, "sessions": [
                {"id": "polaris", "supported": True, "desktop_names": ["Polaris"]},
                {"id": "plasma", "supported": True, "desktop_names": ["KDE"]},
                {"id": "openbox", "supported": False, "desktop_names": []}]}
        return {"ok": True}


def login(tmp_path, replies, accounts=None, pin="1234", session=None):
    fake = FakeGreetd(str(tmp_path / "g.sock"), replies)
    accounts = accounts or Accounts()
    result = greet.login("anna", pin, session, fake.path, accounts, timeout=3)
    return fake, accounts, result


def test_pin_login(tmp_path):
    fake, accounts, result = login(tmp_path, [SECRET, SUCCESS, SUCCESS])
    assert result == {"ok": True, "id": "anna", "session": "polaris"}
    assert fake.types() == ["create_session", "post_auth_message_response", "start_session"]
    assert fake.requests[0] == {"type": "create_session", "username": "anna"}
    assert fake.requests[1] == {"type": "post_auth_message_response", "response": "1234"}
    assert fake.requests[2] == {
        "type": "start_session",
        "cmd": ["polaris-session-run", "polaris"],
        "env": ["XDG_SESSION_TYPE=wayland", "XDG_SESSION_DESKTOP=polaris",
                "XDG_CURRENT_DESKTOP=Polaris"]}
    assert {"op": "set_session", "id": "anna", "session": "polaris"} in accounts.calls
    assert all("1234" not in json.dumps(c) for c in accounts.calls)


def test_without_pin(tmp_path):
    fake, _, result = login(tmp_path, [SUCCESS, SUCCESS], Accounts(has_pin=False), pin="")
    assert result["ok"]
    assert fake.types() == ["create_session", "start_session"]


def test_chosen_and_saved_session(tmp_path):
    fake, accounts, result = login(tmp_path, [SECRET, SUCCESS, SUCCESS], session="plasma")
    assert result["session"] == "plasma"
    fake.thread.join(2)
    assert fake.requests[2]["cmd"] == ["polaris-session-run", "plasma"]
    assert {"op": "set_session", "id": "anna", "session": "plasma"} in accounts.calls


def test_saved_session_used_by_default(tmp_path):
    _, _, result = login(tmp_path, [SECRET, SUCCESS, SUCCESS], Accounts(session="plasma"))
    assert result["session"] == "plasma"


@pytest.mark.parametrize("session", ["openbox", "nope", "x;reboot"])
def test_bad_session_never_reaches_greetd(tmp_path, session):
    accounts = Accounts()
    result = greet.login("anna", "1234", session, str(tmp_path / "none"), accounts)
    assert result["error"] == "bad_session"


def test_wrong_pin(tmp_path):
    accounts = Accounts()
    accounts.after = {"attempts_left": 3}
    fake, _, result = login(tmp_path, [SECRET, AUTH_ERROR, SUCCESS], accounts, pin="9999")
    assert result["error"] == "bad_pin" and result["attempts_left"] == 3
    assert "3" in result["message"] and "9999" not in json.dumps(result)
    assert fake.types()[-1] == "cancel_session"
    assert "start_session" not in fake.types()
    assert not any(c["op"] == "set_session" for c in accounts.calls)


def test_wrong_pin_that_locks(tmp_path):
    accounts = Accounts()
    accounts.after = {"locked_for": 30, "attempts_left": 0}
    _, _, result = login(tmp_path, [SECRET, AUTH_ERROR, SUCCESS], accounts)
    assert result["error"] == "locked" and result["retry_after"] == 30
    assert "30" in result["message"]


def test_locked_account_does_not_touch_greetd(tmp_path):
    result = greet.login("anna", "1234", None, str(tmp_path / "none"),
                         Accounts(locked_for=125))
    assert result["error"] == "locked" and result["retry_after"] == 125
    assert "3 min" in result["message"]


@pytest.mark.parametrize("pin,error", [("", "pin_required"), ("12", "bad_pin_format"),
                                       ("abcd", "bad_pin_format")])
def test_unusable_pin_costs_no_attempt(tmp_path, pin, error):
    result = greet.login("anna", pin, None, str(tmp_path / "none"), Accounts())
    assert result["error"] == error


def test_success_without_asking_for_pin_is_refused(tmp_path):
    fake, _, result = login(tmp_path, [SUCCESS, SUCCESS])
    assert result["error"] == "protocol"
    assert fake.types() == ["create_session", "cancel_session"]


def test_second_secret_prompt_is_not_answered(tmp_path):
    fake, _, result = login(tmp_path, [SECRET, SECRET, SUCCESS])
    assert result["error"] == "protocol"
    assert fake.types() == ["create_session", "post_auth_message_response", "cancel_session"]


def test_pinless_account_asked_for_secret(tmp_path):
    fake, _, result = login(tmp_path, [SECRET, SUCCESS], Accounts(has_pin=False), pin="")
    assert result["error"] == "protocol"
    assert fake.types() == ["create_session", "cancel_session"]


def test_visible_prompt_never_gets_the_pin(tmp_path):
    visible = {"type": "auth_message", "auth_message_type": "visible",
               "auth_message": "login:"}
    fake, _, result = login(tmp_path, [visible, SUCCESS])
    assert result["error"] == "protocol"
    assert fake.types() == ["create_session", "cancel_session"]
    assert "1234" not in json.dumps(fake.requests)


def test_info_messages_acknowledged(tmp_path):
    info = {"type": "auth_message", "auth_message_type": "info", "auth_message": "hi"}
    error = {"type": "auth_message", "auth_message_type": "error", "auth_message": "oh"}
    fake, _, result = login(tmp_path, [info, SECRET, error, SUCCESS, SUCCESS])
    assert result["ok"]
    assert fake.requests[1] == {"type": "post_auth_message_response"}


def test_endless_messages_stop(tmp_path):
    info = {"type": "auth_message", "auth_message_type": "info", "auth_message": "x"}
    _, _, result = login(tmp_path, [info] * 50)
    assert result["error"] == "protocol"


def test_start_error_cancels(tmp_path):
    error = {"type": "error", "error_type": "error", "description": "no"}
    fake, _, result = login(tmp_path, [SECRET, SUCCESS, error, SUCCESS])
    assert result["error"] == "greetd"
    assert fake.types()[-1] == "cancel_session"


@pytest.mark.parametrize("garbage", [
    b"", b"\x01", struct.pack("=I", 0), struct.pack("=I", 2 ** 31),
    struct.pack("=I", 10) + b"abc", struct.pack("=I", 3) + b"abc",
    frame([1]), frame({"type": "what"}), frame({}),
])
def test_broken_greetd(tmp_path, garbage):
    _, _, result = login(tmp_path, [garbage])
    assert result["ok"] is False and result["error"] in ("protocol", "greetd")


def test_no_greetd(tmp_path):
    result = greet.login("anna", "1234", None, str(tmp_path / "none"), Accounts())
    assert result["error"] == "greetd"


def test_service_errors_pass_through(tmp_path):
    accounts = Accounts(fail={"ok": False, "error": "not_found", "message": "Účet neexistuje."})
    result = greet.login("anna", "1234", None, "x", accounts)
    assert result["error"] == "not_found"


def test_cli_reads_pin_from_stdin_only(tmp_path, monkeypatch, capsys):
    seen = {}

    def fake_login(user, pin, session, path, accounts, **kwargs):
        seen.update(user=user, pin=pin, session=session, path=path)
        return {"ok": False, "error": "bad_pin", "message": "x"}

    monkeypatch.setattr(greet, "login", fake_login)
    monkeypatch.setenv("GREETD_SOCK", "/run/g")
    monkeypatch.setattr("sys.stdin", io.StringIO("4321\n"))
    assert greet.main(["login", "anna", "--session", "plasma"]) == 1
    assert seen == {"user": "anna", "pin": "4321", "session": "plasma", "path": "/run/g"}
    assert json.loads(capsys.readouterr().out)["error"] == "bad_pin"
    with pytest.raises(SystemExit):
        greet.main(["login", "anna", "4321"])
    assert "4321" not in capsys.readouterr().err


def test_cli_without_greetd(monkeypatch, capsys):
    monkeypatch.delenv("GREETD_SOCK", raising=False)
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert greet.main(["login", "anna"]) == 1
    assert json.loads(capsys.readouterr().out)["error"] == "greetd"
