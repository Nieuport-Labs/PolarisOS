import json
import os
import threading

import pytest

from polaris_accounts import pam
from polaris_accounts.auth import Limiter, hash_pin, verify_pin


def test_hash_roundtrip():
    stored = hash_pin("1234")
    assert stored["algo"] == "scrypt" and "1234" not in json.dumps(stored.get("hash"))
    assert verify_pin("1234", stored)
    assert not verify_pin("1235", stored)
    assert hash_pin("1234")["salt"] != stored["salt"]


@pytest.mark.parametrize("stored", [
    None, {}, [], {"algo": "plain", "hash": "1234"},
    {"algo": "scrypt", "n": 2 ** 30, "r": 8, "p": 1, "salt": "00", "hash": "00"},
    {"algo": "scrypt", "n": 16384, "r": 8, "p": 1, "salt": "zz", "hash": "00"},
    {"algo": "scrypt", "n": 16384, "r": 8, "p": 1, "salt": "00", "hash": ""},
])
def test_damaged_hash_never_verifies(stored):
    assert verify_pin("1234", stored) is False


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now


def fail(limiter, name="anna"):
    return limiter.attempt(name, lambda: False)


def test_lockout_escalates_and_is_capped(tmp_path):
    clock = Clock()
    limiter = Limiter(str(tmp_path), clock)
    for _ in range(4):
        assert fail(limiter).status == "bad"
    assert limiter.status("anna") == (0, 1)
    waits = []
    for _ in range(9):
        result = fail(limiter)
        assert result.status == "bad"
        waits.append(result.retry_after)
        clock.now += result.retry_after
    assert waits == [30, 60, 120, 240, 480, 900, 900, 900, 900]


def test_locked_account_is_not_even_checked(tmp_path):
    clock = Clock()
    limiter = Limiter(str(tmp_path), clock)
    for _ in range(5):
        fail(limiter)
    called = []
    result = limiter.attempt("anna", lambda: called.append(1) or True)
    assert (result.status, result.retry_after, called) == ("locked", 30, [])
    clock.now += 31
    assert limiter.attempt("anna", lambda: True).status == "ok"
    assert limiter.status("anna") == (0, 5)


def test_lock_survives_restart_and_is_per_account(tmp_path):
    clock = Clock()
    for _ in range(5):
        fail(Limiter(str(tmp_path), clock))
    assert Limiter(str(tmp_path), clock).status("anna")[0] == 30
    assert Limiter(str(tmp_path), clock).status("jirka") == (0, 5)


def test_clock_moved_back_does_not_lock_forever(tmp_path):
    clock = Clock()
    limiter = Limiter(str(tmp_path), clock)
    for _ in range(5):
        fail(limiter)
    clock.now -= 10 ** 6
    assert limiter.status("anna")[0] <= 900
    clock.now += 901
    assert limiter.attempt("anna", lambda: True).status == "ok"


def test_old_failures_expire(tmp_path):
    clock = Clock()
    limiter = Limiter(str(tmp_path), clock)
    for _ in range(4):
        fail(limiter)
    clock.now += 13 * 3600
    assert limiter.status("anna") == (0, 5)


def test_damaged_state_fails_closed(tmp_path):
    limiter = Limiter(str(tmp_path), Clock())
    (tmp_path / "anna.json").write_text("garbage")
    assert limiter.status("anna")[0] > 0
    assert limiter.attempt("anna", lambda: True).status == "locked"


def test_failure_is_recorded_before_checking(tmp_path):
    limiter = Limiter(str(tmp_path), Clock())

    def crash():
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        limiter.attempt("anna", crash)
    assert limiter.status("anna") == (0, 4)


def test_parallel_guesses_are_serialised(tmp_path):
    clock = Clock()
    checked = []
    results = []
    barrier = threading.Barrier(20)

    def guess():
        barrier.wait()
        results.append(Limiter(str(tmp_path), clock).attempt(
            "anna", lambda: checked.append(1) or False).status)

    threads = [threading.Thread(target=guess) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(checked) == 5
    assert results.count("locked") == 15


# --- PAM helper -----------------------------------------------------------

def run_pam(env, mode, user, token=b"", **override):
    environ = {"PAM_USER": user, "PAM_SERVICE": "polaris-login", "PAM_TYPE": "auth"}
    environ.update(override)
    environ = {k: v for k, v in environ.items() if v is not None}
    return pam.check(mode, environ, token, env.service)


def test_nopin_only_for_accounts_without_pin(family):
    assert run_pam(family, "nopin", "host") is True
    assert run_pam(family, "nopin", "deti") is True
    for user in ("anna", "jirka", "root", "greeter", "polaris", "nobody", "", "../x"):
        assert run_pam(family, "nopin", user) is False, user


@pytest.mark.parametrize("override", [
    {"PAM_SERVICE": "sudo"}, {"PAM_SERVICE": "sshd"}, {"PAM_SERVICE": "login"},
    {"PAM_SERVICE": "greetd"}, {"PAM_SERVICE": None}, {"PAM_TYPE": "account"},
    {"PAM_TYPE": None}, {"PAM_USER": None},
])
def test_pam_limited_to_login_service(family, override):
    assert run_pam(family, "nopin", "host", **override) is False
    assert run_pam(family, "pin", "anna", b"5678", **override) is False


def test_pam_pin(family):
    assert run_pam(family, "pin", "anna", b"5678\0") is True
    assert run_pam(family, "pin", "anna", b"5678") is True
    assert run_pam(family, "pin", "anna", b"5679\0") is False
    assert run_pam(family, "pin", "anna", b"") is False
    assert run_pam(family, "pin", "anna", b"5678\0x") is False
    assert run_pam(family, "pin", "anna", b"\xff\xfe") is False
    assert run_pam(family, "pin", "root", b"") is False
    assert run_pam(family, "pin", "host", b"") is False
    assert run_pam(family, "nonsense", "host", b"") is False


def test_pam_lockout_shared_with_service(family):
    for _ in range(5):
        run_pam(family, "pin", "anna", b"0000")
    assert run_pam(family, "pin", "anna", b"5678") is False
    reply = family.ok(966, op="login_info", id="anna")
    assert reply["locked_for"] == 30 and reply["attempts_left"] == 0


def test_pam_rejects_recycled_uid_and_damaged_record(family):
    from polaris_accounts.system import UserInfo
    family.system.users["host"] = UserInfo("host", 1999, 1999, "/home/host")
    assert run_pam(family, "nopin", "host") is False
    path = os.path.join(family.paths.accounts, "deti.json")
    record = json.load(open(path))
    del record["pin"]
    json.dump(record, open(path, "w"))
    assert run_pam(family, "nopin", "deti") is False
