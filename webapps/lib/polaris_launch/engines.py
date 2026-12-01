"""Download Brave into the user's home: "polaris-launch engine ...".

Brave is not in the Arch repositories and the image would not fit it, so the official
build is fetched on request from the project's GitHub releases. The checksum comes from
the same release: it protects against a damaged download, authenticity rests on TLS.
"""
import hashlib
import json
import os
import re
import shutil
import stat
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from . import browser
from .util import LaunchError, data_dir, locked, read_json, state_dir, tr, write_json

API = "https://api.github.com/repos/brave/brave-browser/releases/latest"
DOWNLOADS = "https://github.com/brave/brave-browser/releases/download/"
ASSET_RE = re.compile(r"brave-browser-[0-9.]+-linux-amd64\.zip")
VERSION_FILE = "polaris-version.json"
SPACE_FACTOR = 4  # the archive, its unpacked contents and some air
CHUNK = 1 << 20


def _source():
    """(release API, required prefix of the download). The override is for tests."""
    override = os.environ.get("POLARIS_BRAVE_API")
    if override:
        return override, override.rsplit("/", 1)[0] + "/"
    return API, DOWNLOADS


def _progress_file():
    return state_dir() / "brave-download.json"


def _open(url):
    request = urllib.request.Request(url, headers={"User-Agent": "polaris-launch"})
    return urllib.request.urlopen(request, timeout=30)


def _latest():
    """(version, download address, size, sha256) of the newest stable release."""
    api, prefix = _source()
    with _open(api) as answer:
        release = json.loads(answer.read(4 * CHUNK))
    for asset in release["assets"]:
        if not ASSET_RE.fullmatch(asset["name"]):
            continue
        url, digest = asset["browser_download_url"], str(asset.get("digest") or "")
        if not url.startswith(prefix) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            break
        return str(release["tag_name"]).lstrip("v"), url, int(asset["size"]), digest[7:]
    raise LaunchError(tr("Ve vydání Brave chybí balíček pro Linux nebo jeho kontrolní součet.",
                         "The Brave release has no Linux package with a checksum."))


def _download(url, target, size, digest):
    check, done, shown = hashlib.sha256(), 0, -1
    with _open(url) as answer, open(target, "wb") as out:
        while chunk := answer.read(CHUNK):
            done += len(chunk)
            if done > size:
                break
            check.update(chunk)
            out.write(chunk)
            percent = done * 100 // size
            if percent != shown:
                shown = percent
                write_json(_progress_file(), {"pid": os.getpid(), "percent": percent})
    if done != size or check.hexdigest() != digest:
        raise LaunchError(tr("Stažený soubor nesouhlasí s kontrolním součtem SHA-256.",
                             "The download does not match its SHA-256 checksum."))


def _extract(archive, target):
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            path = PurePosixPath(info.filename)
            mode = info.external_attr >> 16
            if path.is_absolute() or ".." in path.parts or stat.S_ISLNK(mode):
                raise LaunchError(tr("Stažený archiv obsahuje nebezpečné položky.",
                                     "The downloaded archive contains unsafe entries."))
        for info in z.infolist():
            written = z.extract(info, target)
            if not info.is_dir() and (info.external_attr >> 16) & 0o111:
                os.chmod(written, 0o755)


def _in_use(directory):
    prefix = str(directory.resolve()) + os.sep
    for link in Path("/proc").glob("[0-9]*/exe"):
        try:
            if os.readlink(link).startswith(prefix):
                return True
        except OSError:
            pass
    return False


def _refuse_running(directory):
    if directory.exists() and _in_use(directory):
        raise LaunchError(tr("Brave právě běží, nejprve zavřete jeho aplikace.",
                             "Brave is running, close its apps first."))


def _progress():
    """Percent of a download in progress, or -1."""
    value = read_json(_progress_file()) or {}
    pid, percent = value.get("pid"), value.get("percent")
    if isinstance(pid, int) and isinstance(percent, int) and Path(f"/proc/{pid}").exists():
        return percent
    return -1


def status():
    own = browser.downloaded("brave")
    system = None if own else any(map(shutil.which, browser.BINARIES["brave"]))
    version = ""
    if own:
        version = (read_json(own.parent / VERSION_FILE) or {}).get("version", "")
    return {"brave": {"installed": bool(own or system),
                      "source": "user" if own else "system" if system else "",
                      "version": version, "progress": _progress()}}


def _only_brave(name):
    if name != "brave":
        raise LaunchError(tr("Stáhnout lze jen prohlížeč Brave.", "Only Brave can be downloaded."))


def install(name):
    """Install, or update to the newest release. The old copy survives a failure."""
    _only_brave(name)
    if os.uname().machine != "x86_64":
        raise LaunchError(tr("Brave se stahuje jen pro 64bitové procesory Intel a AMD.",
                             "Brave is only downloaded for 64-bit Intel and AMD processors."))
    base = data_dir() / "browsers"
    target, work, old = base / "brave", base / ".brave-new", base / ".brave-old"
    with locked("engine-brave"):
        base.mkdir(parents=True, exist_ok=True)
        for leftover in (work, old):
            shutil.rmtree(leftover, ignore_errors=True)
        try:
            _refuse_running(target)
            version, url, size, digest = _latest()
            need = size * SPACE_FACTOR
            if shutil.disk_usage(base).free < need:
                raise LaunchError(tr(f"Na Brave není dost místa, je potřeba asi {need // 10**6} MB.",
                                     f"Not enough space for Brave, about {need // 10**6} MB is needed."))
            work.mkdir()
            archive = work / "download.zip"
            _download(url, archive, size, digest)
            _extract(archive, work / "files")
            if not (work / "files" / "brave").is_file():
                raise LaunchError(tr("V archivu chybí program Brave.", "The archive has no Brave program."))
            write_json(work / "files" / VERSION_FILE, {"version": version})
            if target.exists():
                target.rename(old)
            (work / "files").rename(target)
        except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as e:
            raise LaunchError(tr(f"Brave se nepodařilo stáhnout: {e}.",
                                 f"Downloading Brave failed: {e}.")) from e
        finally:
            for leftover in (work, old):
                shutil.rmtree(leftover, ignore_errors=True)
            _progress_file().unlink(missing_ok=True)


def uninstall(name):
    """Remove the downloaded copy; sign-ins in the profiles stay."""
    _only_brave(name)
    with locked("engine-brave"):
        own = browser.downloaded("brave")
        if not own:
            raise LaunchError(tr("Brave stažený v PolarisOS tu není.", "There is no Brave downloaded by PolarisOS."))
        _refuse_running(own.parent)
        shutil.rmtree(own.parent)
