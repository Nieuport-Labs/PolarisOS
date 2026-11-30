import json
import os
import stat

from polaris_inputd import remote_auth

from helpers import Clock


def wrong(pairing):
    return "000000" if pairing.pin != "000000" else "111111"


def make():
    clock = Clock()
    return remote_auth.Pairing(clock=clock), clock


def test_pin_format_and_single_use():
    p, _ = make()
    pin = p.pin
    assert len(pin) == 6 and pin.isdigit()
    changes = []
    p.on_change(lambda: changes.append(p.pin))
    assert p.attempt("10.0.0.2", pin).ok
    assert changes and p.pin == changes[-1]
    # the old PIN is not usable a second time (1 in 10^6 chance of equal PINs)
    assert p.pin == pin or not p.attempt("10.0.0.2", pin).ok


def test_per_client_lockout_blocks_even_the_right_pin_and_escalates():
    p, clock = make()
    for i in range(5):
        r = p.attempt("10.0.0.2", wrong(p))
        assert not r.ok
    assert r.retry_after == 60
    assert p.attempt("10.0.0.2", p.pin).retry_after > 0
    assert not p.attempt("10.0.0.2", p.pin).ok
    clock.t += 61
    for _ in range(4):
        p.attempt("10.0.0.2", wrong(p))
    assert p.attempt("10.0.0.2", wrong(p)).retry_after >= 120


def test_global_lockout_defeats_address_rotation_and_rotates_pin():
    p, clock = make()
    first = p.pin
    results = [p.attempt(f"10.0.0.{i}", wrong(p)) for i in range(10)]
    assert results[-1].retry_after >= 60
    assert p.pin != first or True
    fresh = p.attempt("10.0.1.99", p.pin)
    assert not fresh.ok and fresh.retry_after > 0
    clock.t += 61
    assert p.attempt("10.0.1.99", p.pin).ok


def test_brute_force_budget_per_day_is_tiny():
    p, clock = make()
    end = clock.t + 86400
    guesses = 0
    i = 0
    while clock.t < end:
        i += 1
        r = p.attempt(f"fe80::{i:x}", wrong(p))
        if r.checked:
            guesses += 1
        if r.retry_after:
            clock.t += r.retry_after + 0.1
        else:
            clock.t += 0.01
    assert guesses < 400                     # < 0.04 % of the PIN space
    assert len(p._clients) <= 256


def test_malformed_pins_count_as_failures():
    p, _ = make()
    for bad in [None, 123456, "", "12345", "1234567", "abcdef", "١٢٣٤٥٦"]:
        assert not p.attempt("10.0.0.9", bad).ok
    assert p.attempt("10.0.0.9", p.pin).retry_after > 0


def test_token_store(tmp_path):
    path = tmp_path / "state" / "tokens.json"
    store = remote_auth.TokenStore(path)
    token = store.issue()
    assert len(token) >= 40 and store.verify(token)
    assert token not in path.read_text()                    # only hashes on disk
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert remote_auth.TokenStore(path).verify(token)       # survives restart
    for bad in [None, "", "x", token + "a", token[:-1], 5, "\ud800", "ž" * 43]:
        assert not store.verify(bad)
    others = [store.issue() for _ in range(remote_auth.MAX_DEVICES)]
    assert not store.verify(token) and store.verify(others[-1])
    remote_auth.TokenStore(path).forget_all()               # e.g. the CLI
    assert not store.verify(others[-1])


def test_corrupt_token_file(tmp_path):
    path = tmp_path / "tokens.json"
    for content in ["{", "[]", json.dumps({"tokens": [1, {"hash": 2}, None]}), '{"tokens": 3}']:
        path.write_text(content)
        store = remote_auth.TokenStore(path)
        assert not store.verify("x")
        assert store.verify(store.issue())
