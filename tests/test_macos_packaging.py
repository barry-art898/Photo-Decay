"""Contrôles des paquets natifs avant leur construction sur macOS."""
from pathlib import Path
import plistlib
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from build_macos import bundle_spec, verify_bundle
from photo_decay import __version__


class MacPackagingTests(unittest.TestCase):
    def test_paths_with_accents_and_quotes_are_valid_specification(self) -> None:
        root = Path("/Volumes/Données d'atelier/Photo Decay")
        for architecture in ("arm64", "x86_64"):
            specification = bundle_spec(root, root / "Licences", root / "Sources.zip", architecture)
            compile(specification, "Photo Decay.spec", "exec")
        with self.assertRaises(ValueError):
            bundle_spec(root, root, root, "amd64")

    def test_wrong_binary_architecture_is_rejected_before_execution(self) -> None:
        with TemporaryDirectory() as temporary:
            app = Path(temporary) / "Photo Decay.app"
            contents = app / "Contents"
            contents.mkdir(parents=True)
            with (contents / "Info.plist").open("wb") as stream:
                plistlib.dump({"CFBundleShortVersionString": __version__}, stream)
            with patch("build_macos.subprocess.check_output", return_value="x86_64\n"), \
                    patch("build_macos.subprocess.run") as run:
                with self.assertRaises(RuntimeError):
                    verify_bundle(app, "arm64", {})
                run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
