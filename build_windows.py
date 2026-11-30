"""Construction reproductible du programme Windows autonome et de ses sources."""
from __future__ import annotations

import importlib.metadata
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from photo_decay import __version__


def collect_licenses(destination: Path) -> None:
    """Rassemble les avis livrés avec les dépendances effectivement utilisées."""
    for package in ("PyQt6", "PyQt6-Qt6", "PyQt6-sip", "opencv-python", "numpy", "Pillow", "PyInstaller"):
        distribution = importlib.metadata.distribution(package)
        for entry in distribution.files or ():
            relative = Path(str(entry))
            if "licenses" not in relative.parts and not relative.name.upper().startswith(
                    ("LICENSE", "NOTICE", "COPYING")):
                continue
            source = Path(distribution.locate_file(entry))
            if source.is_file():
                target = destination / package / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
    python_license = Path(sys.executable).parent / "LICENSE.txt"
    if python_license.is_file():
        shutil.copy2(python_license, destination / "Python-LICENSE.txt")


def source_archive(root: Path, target: Path, notices: Path) -> None:
    """Fournit le code exact, les tests, les instructions et les avis de licence."""
    archived = root / "Archives-nettoyage-2026-11-22"
    paths = [root / name for name in (
        "main.py", "build_windows.py", "build_macos.py", "requirements.txt", "README.md", "LICENSE",
        "PLAN_AMELIORATIONS.md", ".gitignore",
    )]
    for folder in ("photo_decay", "tests"):
        directory = root / folder
        if not directory.exists():
            directory = archived / folder
        paths.extend(sorted(directory.rglob("*.py")))
    paths.extend(sorted((root / ".github" / "workflows").glob("*.yml")))
    with ZipFile(target, "w", ZIP_DEFLATED, compresslevel=6) as archive:
        for path in paths:
            relative = path.relative_to(root)
            if not path.exists():
                path = archived / relative
            if path.is_relative_to(archived):
                relative = path.relative_to(archived)
            archive.write(path, relative)
        for path in sorted(notices.rglob("*")):
            if path.is_file():
                archive.write(path, Path("Licences") / path.relative_to(notices))
    with ZipFile(target) as archive:
        if archive.testzip() is not None:
            raise RuntimeError("L’archive des sources est endommagée.")


def main() -> int:
    if sys.platform != "win32":
        raise RuntimeError("Cette construction doit être exécutée sous Windows.")
    root = Path(__file__).resolve().parent
    output = root / "dist"
    output.mkdir(exist_ok=True)
    version = __version__.removesuffix(".0")
    name = f"Photo-Decay-{version}-Windows-x64"
    sources = output / f"Photo-Decay-{version}-Sources.zip"
    with TemporaryDirectory(prefix="photo-decay-construction-") as temporary:
        staging = Path(temporary)
        notices = staging / "Licences"
        notices.mkdir()
        collect_licenses(notices)
        source_archive(root, sources, notices)
        environment = os.environ.copy()
        # Éviter de figer des DLL homonymes appartenant à d’autres logiciels.
        system_root = Path(environment.get("SystemRoot", "C:/Windows"))
        environment["PATH"] = os.pathsep.join(map(str, (
            system_root / "System32", system_root, Path(sys.executable).parent,
        )))
        command = [
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed",
            "--name", name, "--distpath", str(output), "--workpath", str(staging / "travail"),
            "--specpath", str(staging), "--add-data", f"{notices};Licences",
            "--add-data", f"{sources};Sources", "--add-data", f"{root / 'README.md'};.",
            str(root / "main.py"),
        ]
        subprocess.run(command, cwd=root, env=environment, check=True)
    print(f"Programme autonome créé dans {output / (name + '.exe')}")
    print(f"Sources et licences disponibles dans {sources}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
