import asyncio
import json

from polaris_inputd import compositor, gamerule

from helpers import run, until


def win(app_id, active=True, pid=0, home=False):
    return {"id": 1, "pid": pid, "app_id": app_id, "title": "t", "active": active, "home": home}


def rule(tmp_path, manifests=()):
    cat = tmp_path / "catalog"
    cat.mkdir(exist_ok=True)
    for i, m in enumerate(manifests):
        (cat / f"{i}.json").write_text(m if isinstance(m, str) else json.dumps(m))
    return gamerule.GameRule(catalog_dirs=[cat], proc_root=tmp_path / "proc")


def test_builtin_game_app_ids(tmp_path):
    r = rule(tmp_path)
    for app_id in ["steam", "Steam", "steam_app_440", "com.moonlight_stream.Moonlight", "moonlight",
                   "gamescope", "org.libretro.RetroArch"]:
        assert r.active_game([win(app_id)]), app_id
    for app_id in ["polaris-shell", "chromium", "brave-www.netflix.com__-Default", "mpv", "", "steamer"]:
        assert not r.active_game([win(app_id)]), app_id


def test_only_the_active_window_counts(tmp_path):
    r = rule(tmp_path)
    assert not r.active_game([win("steam", active=False), win("polaris-shell", home=True)])
    assert not r.active_game([])
    assert not r.active_game(None)
    assert not r.active_game([None, "x", {}])
    assert not r.active_game([win("steam", home=True)])


def test_catalog_games_and_native_input_web_apps(tmp_path):
    r = rule(tmp_path, [
        {"id": "a", "kind": "flatpak", "category": "games", "flatpak": {"appId": "org.example.Game"}},
        {"id": "b", "kind": "native", "category": "games", "native": {"command": ["/usr/bin/supertux2"]}},
        {"id": "c", "kind": "web", "category": "games",
         "web": {"url": "https://play.geforcenow.com/mall", "inputMode": "native"}},
        {"id": "d", "kind": "web", "category": "video",
         "web": {"url": "https://www.netflix.com", "inputMode": "pointer"}},
        {"id": "e", "kind": "native", "category": "tools", "native": {"command": ["foot"]}},
        {"id": "f", "kind": "flatpak", "category": "games", "flatpak": "broken"},
        "{broken", "[]",
    ])
    assert r.active_game([win("org.example.Game")])
    assert r.active_game([win("supertux2")])
    assert r.active_game([win("chrome-play.geforcenow.com__mall-Default")])
    assert r.active_game([win("brave-play.geforcenow.com__mall-Default")])
    assert not r.active_game([win("chrome-www.netflix.com__-Default")])
    assert not r.active_game([win("foot")])


def fake_proc(tmp_path, chain):
    for pid, comm, ppid in chain:
        d = tmp_path / "proc" / str(pid)
        d.mkdir(parents=True)
        (d / "stat").write_text(f"{pid} ({comm}) S {ppid} 1 1 0\n")


def test_process_ancestry_detects_games_started_by_steam(tmp_path):
    fake_proc(tmp_path, [(500, "Some (Game) x", 400), (400, "reaper", 300), (300, "steam", 1),
                         (600, "mpv", 1)])
    r = rule(tmp_path)
    assert r.active_game([win("somegame", pid=500)])
    assert not r.active_game([win("mpv", pid=600)])
    assert not r.active_game([win("x", pid=999)])


def test_default_catalog_dirs(monkeypatch, tmp_path):
    monkeypatch.setenv("POLARIS_CATALOG_DIRS", f"{tmp_path}/a:{tmp_path}/b")
    assert [str(p) for p in gamerule.default_catalog_dirs()] == [f"{tmp_path}/a", f"{tmp_path}/b"]
    monkeypatch.delenv("POLARIS_CATALOG_DIRS")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert [str(p) for p in gamerule.default_catalog_dirs()] == \
        ["/usr/share/polaris/catalog", f"{tmp_path}/polaris/apps"]


def test_socket_path(monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/run/user/5")
    monkeypatch.delenv("POLARIS_SOCKET", raising=False)
    assert compositor.socket_path() == "/run/user/5/polaris-compositor.sock"
    monkeypatch.setenv("POLARIS_SOCKET", "/x.sock")
    assert compositor.socket_path() == "/x.sock"


class FakeCompositor:
    def __init__(self):
        self.windows = [win("polaris-shell", home=True)]
        self.subscribers = []
        self.server = None

    async def handle(self, reader, writer):
        try:
            while line := await reader.readline():
                req = json.loads(line)
                if req["cmd"] == "subscribe":
                    self.subscribers.append(writer)
                    writer.write(b'{"ok": true}\n')
                elif req["cmd"] == "list_windows":
                    writer.write(json.dumps({"ok": True, "windows": self.windows}).encode() + b"\n")
                else:
                    writer.write(b'{"ok": false, "error": "no"}\n')
                await writer.drain()
        except ConnectionError:
            pass
        finally:
            writer.close()

    def emit(self, obj):
        for w in self.subscribers:
            w.write((obj if isinstance(obj, bytes) else json.dumps(obj).encode()) + b"\n")

    async def start(self, path):
        self.server = await asyncio.start_unix_server(self.handle, path)

    async def stop(self):
        self.server.close()
        for w in self.subscribers:
            w.close()
        self.subscribers.clear()


def test_watch_follows_events_and_survives_restarts(tmp_path):
    async def scenario():
        path = str(tmp_path / "c.sock")
        seen = []
        client = compositor.Client(path, retry=0.02, poll=0.05)
        task = asyncio.create_task(client.watch(seen.append))
        await until(lambda: seen and seen[-1] is None)          # not running yet
        fake = FakeCompositor()
        await fake.start(path)
        await until(lambda: seen and seen[-1] == fake.windows)
        await until(lambda: fake.subscribers)
        fake.emit(b"not json")
        fake.emit({"event": "windows", "windows": [win("steam")]})
        await until(lambda: [win("steam")] in seen)
        # a missed event is picked up by polling
        fake.windows = [win("moonlight")]
        await until(lambda: seen[-1] == [win("moonlight")])
        await fake.stop()
        (tmp_path / "c.sock").unlink(missing_ok=True)
        await until(lambda: seen[-1] is None)
        await fake.start(path)
        await until(lambda: seen[-1] == [win("moonlight")])
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        await fake.stop()

    run(scenario())
