"""polaris-launch plugin: new, validate, pack, install."""
import io
import shutil
import tempfile
import zipfile
from pathlib import Path

from . import catalog, package
from .util import LaunchError, locked, tr, write_atomic, write_json

ARCHIVE_LIMIT = 5 * 1024 * 1024
ENTRY_LIMIT = 40


def validate(path):
    manifest, errors = package.check(Path(path))
    if errors:
        raise LaunchError(tr("Balíček má chyby: ", "The package has errors: ")
                          + "; ".join(errors) + ".")
    return manifest


def _unpack(archive, target):
    """Extract a zip of flat files (optionally inside one folder) safely."""
    bad = LaunchError(tr("Archiv není platný balíček aplikace.",
                         "The archive is not a valid app package."))
    try:
        if archive.stat().st_size > ARCHIVE_LIMIT:
            raise bad
        with zipfile.ZipFile(io.BytesIO(archive.read_bytes())) as z:
            entries = [e for e in z.infolist() if not e.is_dir()]
            # The declared sizes are enforced by zipfile while reading.
            if not entries or len(entries) > ENTRY_LIMIT \
                    or sum(e.file_size for e in entries) > ARCHIVE_LIMIT:
                raise bad
            parts = [e.filename.split("/") for e in entries]
            depths = {len(p) for p in parts}
            if depths == {2} and len({p[0] for p in parts}) == 1:
                parts = [p[1:] for p in parts]
            elif depths != {1}:
                raise bad
            for entry, (name,) in zip(entries, parts):
                if not package.FILE_RE.fullmatch(name):
                    raise bad
                (target / name).write_bytes(z.read(entry))
    except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError):
        raise bad from None


def install(path, trust, replace):
    source = Path(path)
    with tempfile.TemporaryDirectory() as scratch:
        if source.is_file():
            _unpack(source, Path(scratch))
            source = Path(scratch)
        manifest = validate(source)
        app_id = manifest["id"]
        powers = package.privileges(manifest)
        if powers and not trust:
            raise LaunchError(tr(
                f"Balíček {app_id} {', '.join(powers)}; instalujte ho jen od autora, kterému "
                "věříte, a přidejte --trust.",
                f"Package {app_id} {', '.join(powers)}; install it only from an author you "
                "trust, and add --trust."))
        with locked(".catalog"):
            if app_id in catalog.load() and not replace:
                raise LaunchError(tr(
                    f"Aplikace {app_id} už existuje; pro nahrazení přidejte --replace.",
                    f"The app {app_id} already exists; add --replace to replace it."))
            root = catalog.user_dir()
            root.mkdir(parents=True, exist_ok=True)
            staging = Path(tempfile.mkdtemp(dir=root, prefix=".install-"))
            try:
                for name in package.files(manifest):
                    write_atomic(staging / name, (source / name).read_bytes())
                staging.chmod(0o755)
                catalog.delete_user_package(root / app_id)
                staging.rename(root / app_id)
            finally:
                shutil.rmtree(staging, ignore_errors=True)
    return app_id


def pack(path, output):
    source = Path(path)
    manifest = validate(source)
    target = Path(output or f"{manifest['id']}-{manifest['version']}.polarisapp.zip")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as z:
        for name in package.files(manifest):
            z.writestr(f"{manifest['id']}/{name}", (source / name).read_bytes())
    write_atomic(target, buffer.getvalue())
    return target


def new(app_id, name, url, flatpak, directory):
    """Scaffold a package a person can edit by hand."""
    if (url is None) == (flatpak is None):
        raise LaunchError(tr("Zadejte právě jedno z --url nebo --flatpak.",
                             "Give exactly one of --url or --flatpak."))
    manifest = {"schema": package.SCHEMA, "id": app_id, "version": "1.0.0", "name": name,
                "category": "custom", "color": "#2a2f3b", "textColor": "#ffffff", "icon": "",
                "default": True}
    if url is not None:
        manifest.update(kind="web", web={"url": url, "userAgent": "", "inputMode": "pointer",
                                         "scripts": [], "styles": []})
    else:
        manifest.update(kind="flatpak", flatpak={"appId": flatpak})
    with tempfile.TemporaryDirectory() as scratch:
        write_json(Path(scratch) / package.MANIFEST, manifest)
        validate(scratch)
    target = Path(directory) / app_id
    if target.exists():
        raise LaunchError(tr(f"Složka {target} už existuje.",
                             f"The folder {target} already exists."))
    write_json(target / package.MANIFEST, manifest)
    return target
