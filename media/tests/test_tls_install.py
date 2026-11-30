"""TLS verification with a self-signed certificate, and `make install`."""
import json
import os
import shutil
import ssl
import subprocess

import pytest

from conftest import MEDIA
from fake_servers import MediaBrowser


@pytest.fixture
def certificate(tmp_path):
    if not shutil.which("openssl"):
        pytest.skip("openssl is missing")
    cert, key = tmp_path / "cert.pem", tmp_path / "key.pem"
    # The command recommended in the documentation.
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2",
                    "-subj", "/CN=media", "-addext", "subjectAltName=IP:127.0.0.1",
                    "-keyout", str(key), "-out", str(cert)], check=True, capture_output=True)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    return cert, context


def test_untrusted_certificate_is_refused(run, servers, certificate):
    fake = servers(MediaBrowser, ssl_context=certificate[1])
    result = run("add", "--type", "jellyfin", "--url", fake.url)
    assert result.code == 1 and "certifikát" in result.err
    assert fake.requests == []


def test_pinned_certificate_works(env, run, servers, certificate):
    cert, context = certificate
    fake = servers(MediaBrowser, ssl_context=context)
    added = run("add", "--type", "jellyfin", "--url", fake.url, "--ca-file", cert)
    assert added.code == 0, added.err
    cert.unlink()  # a private copy is kept
    server_id = added.out.strip()
    assert run("login", server_id, "--user", "alice", stdin=fake.password).code == 0
    assert run("refresh").code == 0
    data = run("continue", "--json", "--no-refresh").json()
    assert len(data["items"]) == 2 and data["items"][0]["backdrop"]
    assert run("list", "--json").json()[0]["secure"] is True
    assert run("remove", server_id).code == 0
    assert not list((env / "config").rglob("*.pem"))


def test_bad_certificate_file(run, servers, tmp_path):
    bad = tmp_path / "bad.pem"
    bad.write_text("nonsense")
    fake = servers(MediaBrowser)
    for path in (bad, tmp_path / "missing"):
        assert run("add", "--type", "jellyfin", "--url", fake.url, "--ca-file", path).code == 1


def test_make_install(tmp_path, env):
    if not shutil.which("make"):
        pytest.skip("make is missing")
    dest = tmp_path / "pkg"
    subprocess.run(["make", "-C", str(MEDIA), "install", f"DESTDIR={dest}"], check=True,
                   capture_output=True)
    binary = dest / "usr/bin/polaris-media"
    assert os.access(binary, os.X_OK)
    assert (dest / "usr/share/polaris/media/lib/polaris_media/cli.py").is_file()
    assert not list(dest.rglob("__pycache__"))
    done = subprocess.run(["python", str(binary), "continue", "--json", "--no-refresh"],
                          capture_output=True, text=True, cwd="/")
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["items"] == []
