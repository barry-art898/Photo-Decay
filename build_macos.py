"""Construction native des éditions macOS Apple Silicon et Intel."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import platform
import plistlib
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from build_windows import collect_licenses, source_archive
from photo_decay import __version__


def bundle_spec(root: Path, notices: Path, sources: Path, architecture: str) -> str:
    """Décrit un paquet .app en conservant les métadonnées et les ressources."""
    if architecture not in ("arm64", "x86_64"):
        raise ValueError("Architecture macOS non prise en charge.")
    data = [(str(notices), "Licences"), (str(sources), "Sources"), (str(root / "README.md"), ".")]
    info = {
        "CFBundleDisplayName": "Photo Decay",
        "CFBundleShortVersionString": __version__,
        "CFBundleVersion": __version__,
        "CFBundleDevelopmentRegion": "fr",
        "CFBundleLocalizations": ["fr"],
        "NSHighResolutionCapable": True,
    }
    return (
        "# Description de la construction macOS de Photo Decay.\n"
        f"a = Analysis([{str(root / 'main.py')!r}], pathex=[{str(root)!r}], "
        f"binaries=[], datas={data!r}, hiddenimports=[], hookspath=[], "
        "runtime_hooks=[], excludes=[], noarchive=False)\n"
        "pyz = PYZ(a.pure)\n"
        "exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Photo Decay', "
        f"console=False, target_arch={architecture!r}, codesign_identity=None)\n"
        "collection = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='Photo Decay')\n"
        "app = BUNDLE(collection, name='Photo Decay.app', "
        "bundle_identifier='io.github.asgator-coder.photodecay', "
        f"info_plist={info!r})\n"
    )


def verify_bundle(app: Path, architecture: str, environment: dict[str, str]) -> None:
    """Vérifie l’architecture, la signature locale et le démarrage du programme figé."""
    binary = app / "Contents" / "MacOS" / "Photo Decay"
    with (app / "Contents" / "Info.plist").open("rb") as stream:
        info = plistlib.load(stream)
    if info.get("CFBundleShortVersionString") != __version__:
        raise RuntimeError("La version du paquet macOS est incorrecte.")
    actual = subprocess.check_output(["/usr/bin/lipo", "-archs", str(binary)], text=True).split()
    if actual != [architecture]:
        raise RuntimeError("L’architecture du programme macOS est incorrecte.")
    subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(app)], check=True)
    test_environment = environment.copy()
    test_environment["QT_QPA_PLATFORM"] = "offscreen"
    subprocess.run([str(binary), "--verification-demarrage"], env=test_environment,
                   cwd=app.parent, check=True, timeout=90)


def main() -> int:
    if sys.platform != "darwin":
        raise RuntimeError("Le paquet macOS doit être construit sur un Mac ou un serveur macOS.")
    architecture = platform.machine().lower()
    if architecture not in ("arm64", "x86_64"):
        raise RuntimeError("Cette architecture de Mac n’est pas prise en charge.")
    root = Path(__file__).resolve().parent
    output = root / "dist"
    output.mkdir(exist_ok=True)
    name = f"Photo-Decay-{__version__}-macOS-{architecture}"
    sources = output / f"{name}-Sources.zip"
    with TemporaryDirectory(prefix="photo-decay-construction-mac-") as temporary:
        staging = Path(temporary)
        notices = staging / "Licences"
        notices.mkdir()
        collect_licenses(notices)
        shutil.copy2(root / "LICENSE", notices / "Photo-Decay-GPL-3.0.txt")
        source_archive(root, sources, notices)
        specification = staging / "Photo Decay.spec"
        specification.write_text(bundle_spec(root, notices, sources, architecture), encoding="utf-8")
        environment = os.environ.copy()
        environment.pop("QT_QPA_PLATFORM", None)
        subprocess.run([
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", str(staging / "dist"),
            "--workpath", str(staging / "travail"), str(specification),
        ], cwd=root, env=environment, check=True)
        app = staging / "dist" / "Photo Decay.app"
        verify_bundle(app, architecture, environment)
        target = output / f"{name}.zip"
        subprocess.run(["/usr/bin/ditto", "-c", "-k", "--sequesterRsrc", "--keepParent",
                        str(app), str(target)], check=True)
        with target.open("rb") as stream:
            checksum = hashlib.sha256()
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                checksum.update(block)
        target.with_suffix(".sha256").write_text(
            f"{checksum.hexdigest()}  {target.name}\n", encoding="utf-8")
    print(f"Paquet macOS vérifié et créé dans {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
