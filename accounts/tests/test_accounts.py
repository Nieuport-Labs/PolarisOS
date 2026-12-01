import base64
import json
import os
import stat
import threading

import pytest

from fakes import GREETER_UID, STRANGER_UID, jpeg, png

ADMIN = {"admin": "jirka", "pin": "1234"}


# --- first run ------------------------------------------------------------

def test_first_run_then_closed(env):
    assert env.ok(GREETER_UID, op="list") == {
        "ok": True, "accounts": [], "first_run": True, "autologin": None,
        "you": {"role": "greeter", "id": None}}
    created = env.ok(GREETER_UID, op="create_first_admin", name="Jirka", pin="1234")
    assert created["account"]["id"] == "jirka"
    assert created["account"]["admin"] is True
    assert env.ok(GREETER_UID, op="list")["first_run"] is False
    env.err(GREETER_UID, "not_first_run", op="create_first_admin", name="Eva")
    env.err(0, "not_first_run", op="create_first_admin", name="Eva")


def test_first_admin_not_for_other_users(env):
    env.err(STRANGER_UID, "forbidden", op="create_first_admin", name="Mallory")
    assert env.ok(0, op="list")["first_run"] is True


def test_create_requires_first_admin(env):
    env.err(0, "first_run", op="create", name="Anna")


def test_first_run_stays_closed_if_records_vanish(family):
    for name in os.listdir(family.paths.accounts):
        os.unlink(os.path.join(family.paths.accounts, name))
    family.err(GREETER_UID, "not_first_run", op="create_first_admin", name="Mallory")


def test_corrupt_record_does_not_reopen_first_run(family):
    os.unlink(family.paths.initialized)
    for name in os.listdir(family.paths.accounts):
        with open(os.path.join(family.paths.accounts, name), "w") as f:
            f.write("{broken")
    family.err(GREETER_UID, "not_first_run", op="create_first_admin", name="Mallory")


def test_first_admin_race(env):
    results = []
    barrier = threading.Barrier(12)

    def attempt(i):
        barrier.wait()
        results.append(env.call(GREETER_UID, op="create_first_admin", name=f"Admin {i}"))

    threads = [threading.Thread(target=attempt, args=(i,)) for i in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sum(r["ok"] for r in results) == 1
    assert {r["error"] for r in results if not r["ok"]} == {"not_first_run"}
    assert len(env.system.group_members("polaris-admin")) == 1


def test_failed_first_admin_can_be_retried(env):
    env.system.fail.add("add_user")
    env.err(GREETER_UID, "system", op="create_first_admin", name="Jirka")
    env.system.fail.clear()
    env.ok(GREETER_UID, op="create_first_admin", name="Jirka")


# --- listing --------------------------------------------------------------

def test_list_shape(family):
    account = family.account("jirka")
    assert account == {
        "id": "jirka", "name": "Jirka",
        "avatar": {"color": "#2f6fed", "image": ""},
        "has_pin": True, "pin_length": 4, "admin": True, "child": False,
        "session": "polaris", "logged_in": False, "locked_for": 0}
    assert family.account("host")["has_pin"] is False
    assert family.account("host")["pin_length"] == 0
    assert family.account("deti")["child"] is True


def test_secrets_never_leave_and_files_are_private(family):
    text = json.dumps(family.ok(0, op="list"))
    assert "scrypt" not in text and "salt" not in text
    for name in os.listdir(family.paths.accounts):
        path = os.path.join(family.paths.accounts, name)
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
        content = open(path).read()
        assert '"1234"' not in content and '"5678"' not in content
    assert stat.S_IMODE(os.stat(family.paths.accounts).st_mode) == 0o700
    assert stat.S_IMODE(os.stat(family.paths.auth).st_mode) == 0o700


@pytest.mark.parametrize("request_", [
    {"op": "list"}, {"op": "login_info", "id": "anna"},
    {"op": "create", "name": "X"}, {"op": "rename", "id": "anna", "name": "X"},
    {"op": "set_avatar", "id": "anna", "color": "#000000"},
    {"op": "set_pin", "id": "anna", "pin": None},
    {"op": "set_role", "id": "anna", "admin": True, "child": False},
    {"op": "delete", "id": "anna", "delete_home": True},
    {"op": "unlock", "id": "anna"},
    {"op": "set_session", "id": "anna", "session": "plasma"},
    {"op": "set_device", "overscan": {"top": 1}},
    {"op": "set_surround_image", "image": None},
    {"op": "set_autologin", "id": "anna"},
])
def test_strangers_get_nothing(family, request_):
    before = family.ok(0, op="list")
    family.err(STRANGER_UID, "forbidden", **request_)
    family.err(65534, "forbidden", **request_)
    assert family.ok(0, op="list") == before


def test_unmanaged_user_with_recycled_name_is_a_stranger(family):
    from polaris_accounts.system import UserInfo
    family.system.users["anna"] = UserInfo("anna", 1900, 1900, "/home/anna")
    family.err(1900, "forbidden", op="list")
    family.err(0, "not_found", op="delete", id="anna", delete_home=True)


def test_removed_from_group_disables_account(family):
    uid = family.uid("jirka")
    family.system.groups["polaris-users"].discard("jirka")
    family.err(uid, "forbidden", op="create", name="X")


@pytest.mark.parametrize("who", ["anna", "host", "deti"])
@pytest.mark.parametrize("request_", [
    {"op": "create", "name": "X"},
    {"op": "rename", "id": "jirka", "name": "X"},
    {"op": "set_avatar", "id": "jirka", "color": "#000000"},
    {"op": "set_pin", "id": "jirka", "pin": "0000"},
    {"op": "set_pin", "id": "jirka", "pin": "0000", "current_pin": "1234"},
    {"op": "set_session", "id": "jirka", "session": "plasma"},
    {"op": "set_role", "id": "$self", "admin": True, "child": False},
    {"op": "set_role", "id": "jirka", "admin": False, "child": False},
    {"op": "delete", "id": "jirka", "delete_home": True},
    {"op": "unlock", "id": "$self"},
    {"op": "set_autologin", "id": "$self"},
    {"op": "login_info", "id": "jirka"},
])
def test_normal_users_cannot_manage(family, who, request_):
    request_ = {k: who if v == "$self" else v for k, v in request_.items()}
    before = family.ok(0, op="list")
    family.err(family.uid(who), "forbidden", **request_)
    assert family.ok(0, op="list") == before


def test_normal_user_cannot_smuggle_admin_auth(family):
    family.err(family.uid("anna"), "bad_request", op="create", name="X", auth=ADMIN)
    family.err(family.uid("anna"), "bad_request", op="delete", id="host",
               delete_home=True, auth=ADMIN)


# --- greeter --------------------------------------------------------------

@pytest.mark.parametrize("request_", [
    {"op": "create", "name": "X"},
    {"op": "rename", "id": "anna", "name": "X"},
    {"op": "set_avatar", "id": "anna", "color": "#000000"},
    {"op": "set_pin", "id": "jirka", "pin": None},
    {"op": "set_role", "id": "anna", "admin": True, "child": False},
    {"op": "delete", "id": "anna", "delete_home": True},
    {"op": "unlock", "id": "anna"},
    {"op": "set_autologin", "id": "jirka"},
])
def test_greeter_needs_admin_confirmation(family, request_):
    before = family.ok(0, op="list")
    family.err(GREETER_UID, "admin_auth_required", **request_)
    family.err(GREETER_UID, "bad_pin", **request_, auth={"admin": "jirka", "pin": "0000"})
    family.err(GREETER_UID, "admin_auth_required", **request_, auth={"admin": "jirka"})
    family.err(GREETER_UID, "forbidden", **request_, auth={"admin": "anna", "pin": "5678"})
    assert family.ok(0, op="list")["accounts"][0]["admin"] is not None
    assert {a["id"] for a in family.ok(0, op="list")["accounts"]} == \
           {a["id"] for a in before["accounts"]}
    family.ok(GREETER_UID, **request_, auth=ADMIN)


def test_greeter_confirmation_with_pinless_admin(env):
    env.ok(GREETER_UID, op="create_first_admin", name="Jirka")
    env.err(GREETER_UID, "admin_auth_required", op="create", name="Anna")
    env.ok(GREETER_UID, op="create", name="Anna", auth={"admin": "jirka"})


def test_greeter_confirmation_is_rate_limited(family):
    wrong = {"op": "create", "name": "X", "auth": {"admin": "jirka", "pin": "0000"}}
    for _ in range(4):
        family.err(GREETER_UID, "bad_pin", **wrong)
    family.err(GREETER_UID, "locked", **wrong)
    reply = family.err(GREETER_UID, "locked", op="create", name="X", auth=ADMIN)
    assert reply["retry_after"] == 30
    assert family.account("jirka")["locked_for"] == 30


# --- creating -------------------------------------------------------------

@pytest.mark.parametrize("name", [
    "", "   ", "x" * 33, "a\nb", "a\tb", "a\x00b", "a\x1b[31m", "a‮b",
    "a b", "a​b", "\ud800", "a", 5, None, ["a"], {"a": 1},
])
def test_hostile_names_rejected(family, name):
    family.err(0, "bad_name", op="create", name=name)
    family.err(0, "bad_name", op="rename", id="anna", name=name)


@pytest.mark.parametrize("name,ident", [
    ("--help", "help"), ("-r", "r"), ("root", "root2"), ("greeter", "greeter2"),
    ("wheel", "wheel2"), ("polaris", "user"), ("PolarisOS admin", "user"),
    ("../../etc/passwd", "etcpasswd"), ("a:b:0:0::/root:/bin/sh", "ab00rootbinsh"),
    ("$(reboot)", "reboot"), ("; rm -rf /", "rmrf"), ("123", "user"),
    ("Žofie Nováková", "zofienovakova"), ("🎉", "user"),
    ("Abcdefghijklmnopqrstuvwxyzabcdef", "abcdefghijklmnopqrstuvwx"),
])
def test_hostile_names_never_become_hostile_usernames(family, name, ident):
    account = family.ok(0, op="create", name=name)["account"]
    assert account["id"] == ident
    assert account["name"] == name
    call = [c for c in family.system.calls if c[0] == "add_user"][-1]
    assert call[1] == ident
    assert "polaris-admin" not in call[2]


def test_name_normalised_and_unique(family):
    family.err(0, "name_taken", op="create", name="  jIRKA ")
    family.err(0, "name_taken", op="create", name="Děti")
    family.err(0, "name_taken", op="rename", id="anna", name="JIRKA")
    renamed = family.ok(0, op="rename", id="anna", name="  Anna   K. ")["account"]
    assert (renamed["id"], renamed["name"]) == ("anna", "Anna K.")
    family.ok(0, op="rename", id="anna", name="ANNA K.")


@pytest.mark.parametrize("pin", ["", "123", "123456789", "12a4", " 1234", "1234\n",
                                 "١٢٣٤", "１２３４", 1234, True])
def test_bad_pins(family, pin):
    family.err(0, "bad_pin_format", op="create", name="X", pin=pin)
    family.err(0, "bad_pin_format", op="set_pin", id="anna", pin=pin)
    assert "x" not in family.system.users


def test_admin_child_combination_rejected(family):
    family.err(0, "bad_request", op="create", name="X", admin=True, child=True)
    family.err(0, "bad_request", op="set_role", id="anna", admin=True, child=True)


@pytest.mark.parametrize("request_", [
    {}, {"op": 1}, {"op": "nope"}, {"op": "__init__"}, {"op": ["list"]},
    {"op": "list", "extra": 1},
    {"op": "create"}, {"op": "create", "name": "X", "id": "root"},
    {"op": "create", "name": "X", "admin": "yes"},
    {"op": "create", "name": "X", "admin": 1},
    {"op": "delete", "id": "anna"},
    {"op": "delete", "id": "anna", "delete_home": "no"},
    {"op": "delete", "id": "../x", "delete_home": True},
    {"op": "delete", "id": "-r", "delete_home": True},
    {"op": "delete", "id": ["anna"], "delete_home": True},
    {"op": "set_pin", "id": "anna"},
])
def test_malformed_requests(family, request_):
    before = family.ok(0, op="list")
    response = family.call(0, **request_)
    assert response["ok"] is False and response["error"] in ("bad_request", "not_found")
    assert family.ok(0, op="list") == before


@pytest.mark.parametrize("request_", [None, [], "list", 4])
def test_non_object_requests(env, request_):
    assert env.service.handle(0, request_)["error"] == "bad_request"


@pytest.mark.parametrize("ident", ["root", "greeter", "polaris", "nobody"])
def test_system_users_untouchable(family, ident):
    for request_ in ({"op": "delete", "delete_home": True},
                     {"op": "set_pin", "pin": "0000"},
                     {"op": "set_role", "admin": True, "child": False},
                     {"op": "set_autologin"}):
        family.err(0, "not_found", id=ident, **request_)


def test_account_limit(family):
    for i in range(12):
        family.ok(0, op="create", name=f"U{i}")
    family.err(0, "too_many", op="create", name="one more")


def test_create_failure_leaves_nothing(family):
    family.system.fail.add("add_user")
    family.err(0, "system", op="create", name="Eva")
    assert all(a["id"] != "eva" for a in family.ok(0, op="list")["accounts"])


def test_record_write_failure_rolls_user_back(family, monkeypatch):
    def broken(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(family.service.store, "save_account", broken)
    response = family.call(0, op="create", name="Eva", pin="4321")
    assert response["error"] == "internal"
    assert "4321" not in json.dumps(response)
    assert "eva" not in family.system.users


def test_uids_are_not_reused(family):
    old = family.uid("deti")
    family.ok(0, op="delete", id="deti", delete_home=True)
    family.ok(0, op="create", name="Nový")
    assert family.uid("novy") > old


# --- own account ----------------------------------------------------------

def test_user_changes_own_name_and_avatar(family):
    uid = family.uid("anna")
    family.ok(uid, op="rename", id="anna", name="Anička")
    family.ok(uid, op="set_avatar", id="anna", color="#B0457A")
    family.ok(uid, op="set_session", id="anna", session="plasma")
    account = family.account("anna", uid)
    assert (account["name"], account["avatar"]["color"], account["session"]) == \
           ("Anička", "#b0457a", "plasma")
    assert family.ok(uid, op="login_info", id="anna")["has_pin"] is True


def test_own_pin_needs_current_pin(family):
    uid = family.uid("anna")
    family.err(uid, "current_pin_required", op="set_pin", id="anna", pin="0000")
    family.err(uid, "current_pin_required", op="set_pin", id="anna", pin=None)
    family.err(uid, "bad_pin", op="set_pin", id="anna", pin="0000", current_pin="1111")
    family.ok(uid, op="set_pin", id="anna", pin="000000", current_pin="5678")
    assert family.account("anna")["pin_length"] == 6
    family.ok(uid, op="set_pin", id="anna", pin=None, current_pin="000000")
    assert family.account("anna")["has_pin"] is False
    family.ok(uid, op="set_pin", id="anna", pin="2468")


def test_admin_needs_current_pin_for_own_only(family):
    uid = family.uid("jirka")
    family.err(uid, "current_pin_required", op="set_pin", id="jirka", pin="0000")
    family.ok(uid, op="set_pin", id="anna", pin="0000")


def test_current_pin_cannot_be_brute_forced(family):
    uid = family.uid("anna")
    wrong = {"op": "set_pin", "id": "anna", "pin": None, "current_pin": "0000"}
    for _ in range(4):
        family.err(uid, "bad_pin", **wrong)
    assert family.err(uid, "locked", **wrong)["retry_after"] == 30
    family.err(uid, "locked", op="set_pin", id="anna", pin=None, current_pin="5678")
    family.err(uid, "forbidden", op="unlock", id="anna")
    family.ok(family.uid("jirka"), op="unlock", id="anna")
    family.ok(uid, op="set_pin", id="anna", pin=None, current_pin="5678")


def test_admin_reset_clears_lock(family):
    uid = family.uid("anna")
    for _ in range(5):
        family.call(uid, op="set_pin", id="anna", pin=None, current_pin="0000")
    family.ok(family.uid("jirka"), op="set_pin", id="anna", pin="1111")
    assert family.account("anna")["locked_for"] == 0


# --- avatars --------------------------------------------------------------

@pytest.mark.parametrize("data,ext", [(png(), ".png"), (jpeg(), ".jpg")])
def test_avatar_image(family, data, ext):
    uid = family.uid("anna")
    family.ok(uid, op="set_avatar", id="anna", image=base64.b64encode(data).decode())
    path = family.account("anna")["avatar"]["image"]
    assert path.startswith(family.paths.avatars) and path.endswith(ext)
    assert open(path, "rb").read() == data
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o644
    family.ok(uid, op="set_avatar", id="anna", image=base64.b64encode(png(9)).decode())
    assert not os.path.exists(path)
    family.ok(uid, op="set_avatar", id="anna", image=None)
    assert os.listdir(family.paths.avatars) == []


@pytest.mark.parametrize("image", [
    "/etc/shadow", "!!!!", "", 7,
    base64.b64encode(b"GIF89a").decode(),
    base64.b64encode(b"<svg/>").decode(),
    base64.b64encode(png(4000, 4000)).decode(),
    base64.b64encode(png(0, 8)).decode(),
    base64.b64encode(png() + b"junk").decode(),
    base64.b64encode(png()[:-5]).decode(),
    base64.b64encode(jpeg(5000, 8)).decode(),
    base64.b64encode(b"\xff\xd8\xff\xd9").decode(),
    base64.b64encode(png() + b"\0" * 600_000).decode(),
])
def test_bad_avatars(family, image):
    family.err(0, "bad_image", op="set_avatar", id="anna", image=image)
    assert os.listdir(family.paths.avatars) == []


@pytest.mark.parametrize("color", ["red", "#fff", "#12345g", "#1234567", 1, None])
def test_bad_color(family, color):
    family.err(0, "bad_request", op="set_avatar", id="anna", color=color)


# --- deleting and roles ---------------------------------------------------

def test_delete_with_home(family):
    home = family.system.users["anna"].home
    family.ok(family.uid("jirka"), op="delete", id="anna", delete_home=True)
    assert "anna" not in family.system.users and not os.path.exists(home)
    family.err(0, "not_found", op="login_info", id="anna")


def test_delete_keeping_home_moves_it_out_of_reach(family):
    home = family.system.users["anna"].home
    open(os.path.join(home, "photo"), "w").close()
    reply = family.ok(0, op="delete", id="anna", delete_home=False)
    kept = reply["kept_home"]
    assert not os.path.exists(home)
    assert os.path.dirname(kept) == family.paths.removed_homes
    assert os.path.exists(os.path.join(kept, "photo"))
    assert stat.S_IMODE(os.stat(family.paths.removed_homes).st_mode) == 0o700
    assert ("delete_user", "anna", False) in family.system.calls


def test_delete_never_follows_home_symlink(family):
    home = family.system.users["anna"].home
    os.rmdir(home)
    os.symlink("/etc", home)
    for keep in (True, False):
        family.err(0, "system", op="delete", id="anna", delete_home=not keep)
    assert "anna" in family.system.users


def test_never_delete_or_demote_last_admin(family):
    family.err(0, "last_admin", op="delete", id="jirka", delete_home=True)
    family.err(0, "last_admin", op="set_role", id="jirka", admin=False, child=False)
    family.err(family.uid("jirka"), "last_admin", op="set_role", id="jirka",
               admin=False, child=False)
    family.err(GREETER_UID, "last_admin", op="delete", id="jirka", delete_home=True,
               auth=ADMIN)


def test_second_admin_may_delete_first(family):
    family.ok(0, op="set_role", id="anna", admin=True, child=False)
    family.err(family.uid("jirka"), "own_account", op="delete", id="jirka",
               delete_home=True)
    family.ok(family.uid("anna"), op="delete", id="jirka", delete_home=True)
    family.err(0, "last_admin", op="delete", id="anna", delete_home=True)


def test_demoted_admin_loses_rights_immediately(family):
    family.ok(0, op="set_role", id="anna", admin=True, child=False)
    uid = family.uid("anna")
    family.ok(uid, op="create", name="A1")
    family.ok(0, op="set_role", id="anna", admin=False, child=True)
    family.err(uid, "forbidden", op="create", name="A2")
    assert family.account("anna")["child"] is True


def test_logged_in_account_cannot_be_deleted(family):
    family.system.active.add(family.uid("anna"))
    family.err(0, "busy", op="delete", id="anna", delete_home=True)
    assert family.account("anna")["logged_in"] is True


def test_failed_userdel_keeps_account(family):
    family.system.fail.add("delete_user")
    family.err(0, "system", op="delete", id="anna", delete_home=False)
    assert family.account("anna")["has_pin"] is True
    assert os.path.isdir(family.system.users["anna"].home)


# --- autologin ------------------------------------------------------------

def test_autologin(family):
    family.err(family.uid("anna"), "forbidden", op="set_autologin", id="anna")
    family.ok(family.uid("jirka"), op="set_autologin", id="host")
    assert family.ok(GREETER_UID, op="list")["autologin"] == "host"
    family.ok(0, op="set_autologin", id=None)
    assert family.ok(0, op="list")["autologin"] is None


def test_autologin_off_when_pin_added(family):
    family.ok(0, op="set_autologin", id="host")
    family.ok(family.uid("host"), op="set_pin", id="host", pin="1111")
    assert family.ok(0, op="list")["autologin"] is None


def test_autologin_cleared_on_delete(family):
    family.ok(0, op="set_autologin", id="anna")
    family.ok(0, op="delete", id="anna", delete_home=True)
    assert family.ok(0, op="list")["autologin"] is None


# --- sessions and device settings ----------------------------------------

def test_session_choice(family):
    family.ok(GREETER_UID, op="set_session", id="anna", session="plasma")
    assert family.ok(GREETER_UID, op="login_info", id="anna")["session"] == "plasma"
    for bad in ("openbox", "nope", "../polaris", "", None, "polaris;reboot"):
        family.err(0, "bad_session", op="set_session", id="anna", session=bad)
    os.unlink(os.path.join(family.paths.wayland_dirs[0], "plasma.desktop"))
    assert family.account("anna")["session"] == "polaris"


def test_sessions_open_to_everyone(env):
    sessions = env.ok(STRANGER_UID, op="sessions")["sessions"]
    assert [s["id"] for s in sessions][0] == "polaris"
    assert env.ok(STRANGER_UID, op="device_get")["device"]["overscan"]["top"] == 0


def test_device_language(family):
    assert "language" not in family.ok(0, op="device_get")["device"]
    answer = family.ok(GREETER_UID, op="set_device", language="en")
    assert answer["device"]["language"] == "en"
    assert json.load(open(family.paths.device))["language"] == "en"
    family.ok(family.uid("anna"), op="set_device", language="cs")
    for wrong in ("de", "", None, 1, ["cs"]):
        family.err(GREETER_UID, "bad_request", op="set_device", language=wrong)
    family.err(family.uid("deti"), "forbidden", op="set_device", language="en")
    # other changes keep it, and a damaged value is dropped rather than passed on
    family.ok(GREETER_UID, op="set_device", overscan={"top": 3})
    assert family.ok(0, op="device_get")["device"]["language"] == "cs"
    with open(family.paths.device, "w") as f:
        json.dump({"version": 1, "language": ["x"]}, f)
    assert "language" not in family.ok(0, op="device_get")["device"]


def test_device_settings(family):
    default = {"version": 1, "overscan": {"top": 0, "right": 0, "bottom": 0, "left": 0},
               "surround": {"mode": "black", "color": "#2a1d14", "image": ""}}
    assert family.ok(family.uid("deti"), op="device_get")["device"] == default
    family.err(family.uid("deti"), "forbidden", op="set_device", overscan={"top": 5})
    family.ok(GREETER_UID, op="set_device", overscan={"top": 40, "left": 5000})
    family.ok(family.uid("anna"), op="set_device", surround={"mode": "color",
                                                             "color": "#112233"})
    device = json.load(open(family.paths.device))
    assert device["overscan"] == {"top": 40, "right": 0, "bottom": 0, "left": 5000}
    assert device["surround"] == {"mode": "color", "color": "#112233", "image": ""}
    assert stat.S_IMODE(os.stat(family.paths.device).st_mode) == 0o644


@pytest.mark.parametrize("change", [
    {}, {"overscan": []}, {"overscan": {"top": -1}}, {"overscan": {"top": 1.5}},
    {"overscan": {"top": True}}, {"overscan": {"top": 10 ** 9}},
    {"overscan": {"middle": 1}}, {"surround": {"mode": "pink"}},
    {"surround": {"image": "/etc/shadow"}}, {"surround": {"color": "x"}},
    {"network": {}},
])
def test_bad_device_settings(family, change):
    family.err(0, "bad_request", op="set_device", **change)


def test_device_keeps_unknown_keys_and_survives_garbage(family):
    with open(family.paths.device, "w") as f:
        f.write('{"future": {"a": 1}, "overscan": {"top": "x", "left": 3}}')
    family.ok(0, op="set_device", overscan={"right": 2})
    device = json.load(open(family.paths.device))
    assert device["future"] == {"a": 1}
    assert device["overscan"] == {"top": 0, "right": 2, "bottom": 0, "left": 3}
    with open(family.paths.device, "w") as f:
        f.write("[" * 100000)
    family.ok(0, op="set_device", overscan={"right": 2})


def test_surround_image(family):
    data = base64.b64encode(png(1920, 1080)).decode()
    family.ok(0, op="set_surround_image", image=data)
    path = family.ok(0, op="device_get")["device"]["surround"]["image"]
    assert open(path, "rb").read() == png(1920, 1080)
    family.err(0, "bad_image", op="set_surround_image",
               image=base64.b64encode(jpeg()).decode())
    family.ok(0, op="set_surround_image", image=None)
    assert not os.path.exists(path)
