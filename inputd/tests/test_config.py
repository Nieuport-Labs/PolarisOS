import json

from polaris_inputd import config


def write(path, data):
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def test_missing_file_gives_defaults(tmp_path):
    s = config.load(tmp_path / "nope.json")
    assert (s.phone, s.port, s.language, s.cec, s.cec_power_sync) == (False, 8787, "cs", False, False)


def test_bad_json_and_wrong_types_give_defaults(tmp_path):
    p = tmp_path / "config.json"
    for bad in ["{nope", "[1,2]", "null", "", '"x"']:
        write(p, bad)
        assert config.load(p) == config.Settings()
    p.write_bytes(b"\xff\xfe\x00")
    assert config.load(p) == config.Settings()
    write(p, {"remote": [], "experimental": "yes", "ui": 5})
    assert config.load(p) == config.Settings()


def test_deeply_nested_json_does_not_crash(tmp_path):
    p = tmp_path / "config.json"
    write(p, "[" * 100000 + "]" * 100000)
    assert config.load(p) == config.Settings()


def test_only_real_booleans_enable_features(tmp_path):
    p = tmp_path / "config.json"
    write(p, {"remote": {"phone": "true", "port": "9000"},
              "experimental": {"cec": 1, "cecPowerSync": "false"}})
    assert config.load(p) == config.Settings()


def test_valid_values(tmp_path):
    p = tmp_path / "config.json"
    write(p, {"remote": {"phone": True, "port": 9000}, "ui": {"language": "en", "accent": "#ff0000"},
              "experimental": {"cec": True, "cecPowerSync": True}, "unknown": 1})
    s = config.load(p)
    assert (s.phone, s.port, s.language, s.accent, s.cec, s.cec_power_sync) == \
        (True, 9000, "en", "#ff0000", True, True)


def test_invalid_port_accent_and_language(tmp_path):
    p = tmp_path / "config.json"
    for port in [0, 80, 70000, -1, True, 8787.5]:
        write(p, {"remote": {"port": port}})
        assert config.load(p).port == 8787
    write(p, {"ui": {"accent": "red;}body{", "language": "../x"}})
    s = config.load(p)
    assert s.accent == "#4f8cff" and s.language == "cs"


def test_path_uses_xdg(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert config.config_path() == tmp_path / "polaris" / "config.json"


def test_watcher_reports_changes_only(tmp_path):
    p = tmp_path / "config.json"
    w = config.Watcher(p)
    assert w.poll() == config.Settings()      # first poll always reports
    assert w.poll() is None
    write(p, {"remote": {"phone": True}})
    assert w.poll().phone is True
    assert w.poll() is None
    write(p, {"remote": {"phone": True}, "overscan": {"top": 1}})
    assert w.poll() is None                   # irrelevant change
    p.unlink()
    assert w.poll().phone is False
