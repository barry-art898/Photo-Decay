"""Vérification des fragments, des fichiers, de l’historique et de la composition."""
from __future__ import annotations

import pickle
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zlib
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

from photo_decay import strings_fr as text
from photo_decay.engine.decay_engine import DecayEngine
from photo_decay.engine.material import premultiply, resize_bgra, unpremultiply
from photo_decay.engine.tears import make_tear
from photo_decay.history import History
from photo_decay.io_utils import export_images, load_image, write_image


def sample_image(height: int = 180, width: int = 270) -> np.ndarray:
    """Fournit une mire reproductible avec des couleurs et un alpha opaque."""
    image = np.random.default_rng(21).integers(30, 220, (height, width, 4), np.uint8)
    image[:, :, 3] = 255
    return image


class CompositionTests(unittest.TestCase):
    def setUp(self) -> None:
        cv2.setNumThreads(4)

    def test_displacement_carries_damage_and_holes(self) -> None:
        engine = DecayEngine(sample_image(80, 100), 8)
        engine.state.ticks = 1
        engine.state.layers["scratch"][30:36, 40:46] = 180
        engine.state.layers["holes"][50:57, 70:77] = 255
        baseline = engine.render()
        engine.state.layers["dx"].fill(7)
        shifted = engine.render()
        np.testing.assert_array_equal(premultiply(shifted[:, :-7]), premultiply(baseline[:, 7:]))
        self.assertTrue(np.all(shifted[:, -7:, 3] == 0))
        self.assertTrue(np.all(shifted[:, -7:, :3] == 0))

    def test_transparent_colors_do_not_bleed_in_resize_or_remap(self) -> None:
        image = sample_image(91, 113)
        image[:, :, 3] = 0
        image[20:72, 25:89] = (80, 130, 190, 255)
        alternative = image.copy()
        alternative[image[:, :, 3] == 0, :3] = (255, 0, 255)
        np.testing.assert_array_equal(resize_bgra(image, (39, 31)), resize_bgra(alternative, (39, 31)))
        outputs = []
        for source in (image, alternative):
            engine = DecayEngine(source, 4)
            engine.state.ticks = 1
            engine.state.layers["dx"].fill(.45)
            engine.state.layers["dy"].fill(.3)
            outputs.append(engine.render())
        np.testing.assert_array_equal(*outputs)

    def test_premultiplication_roundtrip(self) -> None:
        image = sample_image(47, 63)
        image[:, :, 3] = np.random.default_rng(7).integers(0, 256, (47, 63), np.uint8)
        restored = unpremultiply(premultiply(image))
        mask = image[:, :, 3] > 0
        self.assertLessEqual(int(np.abs(restored[mask].astype(int) - image[mask].astype(int)).max()), 1)
        self.assertTrue(np.all(restored[~mask] == 0))

    def test_progressive_cut_and_detached_alpha(self) -> None:
        engine = DecayEngine(sample_image(220, 330), 3)
        piece = make_tear(engine.shape, engine.state.scale, np.random.default_rng(5))
        self.assertIsNotNone(piece)
        engine.state.effects["tears"]["pieces"].append(piece)
        engine.advance(.1, 100, {"tears"})
        self.assertGreater(piece["cut"], 0)
        self.assertLess(piece["cut"], 1)
        self.assertEqual(piece["lift"], 0)
        self.assertGreater(cv2.countNonZero(engine.state.layers["fiber"]), 0)
        piece.update(cut=1., lift=1., fade=1.)
        output = engine.render()
        x, y = piece["origin"]
        height, width = piece["mask"].shape
        self.assertTrue(np.all(output[y:y+height, x:x+width, 3][piece["mask"] == 255] == 0))

    def test_rotation_changes_fragment_geometry(self) -> None:
        engine = DecayEngine(sample_image(220, 330), 3)
        engine.state.ticks = 1
        piece = make_tear(engine.shape, engine.state.scale, np.random.default_rng(5))
        piece.update(cut=1., lift=1., fade=0., angle=0.)
        engine.state.effects["tears"]["pieces"].append(piece)
        translated = engine.render()
        piece["angle"] = 4.
        rotated = engine.render()
        self.assertGreater(np.count_nonzero(rotated[:, :, 3] != translated[:, :, 3]), 10)

    def test_fragment_bands_match_whole_render(self) -> None:
        engine = DecayEngine(sample_image(299, 383), 11)
        engine.state.ticks = 1
        piece = make_tear(engine.shape, engine.state.scale, np.random.default_rng(4))
        piece.update(cut=1., lift=.8, fade=.2)
        engine.state.effects["tears"]["pieces"].append(piece)
        engine.state.effects["optics"]["value"][:] = (.6, .5, .3)
        engine.state.layers["dx"].fill(1.2)
        engine.state.layers["dy"].fill(2.4)
        whole = engine._compose(engine.original, 0, 299)
        pieces = [engine._compose(engine.original, row, min(299, row+52)) for row in range(0, 299, 52)]
        banded = np.concatenate(pieces)
        difference = np.abs(premultiply(banded).astype(int) - premultiply(whole).astype(int))
        self.assertLessEqual(int(difference.max()), 2 * 257)

    def test_all_effects_resume_exactly(self) -> None:
        engine = DecayEngine(sample_image(), 172)
        active = set(text.EFFECTS)
        engine.advance(40, 95, active)
        snapshot = pickle.dumps(engine.snapshot(), protocol=5)
        engine.advance(2, 95, active)
        expected = engine.render()
        engine.restore(pickle.loads(snapshot))
        for _ in range(60):
            engine.advance(1/30, 95, active)
        np.testing.assert_array_equal(engine.render(), expected)
        previous_time = engine.elapsed
        self.assertFalse(engine.advance(3, 95, set()))
        self.assertEqual(engine.elapsed, previous_time)
        self.assertTrue(np.any(expected[:, :, 3] > 0))


class FileAndHistoryTests(unittest.TestCase):
    def test_unicode_png_and_jpeg_alpha(self) -> None:
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            image = sample_image(20, 30)
            path = folder / "été — dégradation.png"
            write_image(path, image)
            np.testing.assert_array_equal(load_image(path), image)
            image[:, :, 3] = 0
            jpg = folder / "épreuve.jpg"
            write_image(jpg, image)
            output = load_image(jpg)
            self.assertLessEqual(int(np.abs(output[:, :, :3].astype(int)-24).max()), 2)
            self.assertTrue(np.all(output[:, :, 3] == 255))

    def test_exif_orientations(self) -> None:
        rgb = np.asarray(sample_image(17, 29)[:, :, :3]).copy()
        transforms = {
            2: lambda image: cv2.flip(image, 1),
            3: lambda image: cv2.rotate(image, cv2.ROTATE_180),
            4: lambda image: cv2.flip(image, 0),
            5: cv2.transpose,
            6: lambda image: cv2.rotate(image, cv2.ROTATE_90_CLOCKWISE),
            7: lambda image: cv2.flip(cv2.transpose(image), -1),
            8: lambda image: cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE),
        }
        with TemporaryDirectory() as directory:
            for orientation, transform in transforms.items():
                with self.subTest(orientation=orientation):
                    path = Path(directory) / "orientation.jpg"
                    exif = Image.Exif()
                    exif[274] = orientation
                    Image.fromarray(rgb).save(path, exif=exif, quality=95)
                    raw = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
                    expected = cv2.cvtColor(transform(raw), cv2.COLOR_BGR2BGRA)
                    np.testing.assert_array_equal(load_image(path), expected)

    def test_grayscale_and_sixteen_bit(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "gris.png"
            gray = np.arange(256, dtype=np.uint16).reshape(16, 16) * 257
            cv2.imencode(".png", gray)[1].tofile(path)
            output = load_image(path)
            np.testing.assert_array_equal(output[:, :, 0], np.arange(256, dtype=np.uint8).reshape(16, 16))
            np.testing.assert_array_equal(output[:, :, 0], output[:, :, 2])
            self.assertTrue(np.all(output[:, :, 3] == 255))

    def test_unreadable_and_unwritable_files(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "invalide.png"
            path.write_bytes(b"image illisible")
            with self.assertRaisesRegex(ValueError, "Impossible de lire"):
                load_image(path)
            with self.assertRaisesRegex(ValueError, "Impossible d’écrire"):
                write_image(Path(directory) / "absent" / "image.png", sample_image(2, 2))

    def test_oversized_header_is_rejected_before_decoding(self) -> None:
        def chunk(kind: bytes, data: bytes) -> bytes:
            return struct.pack(">I",len(data)) + kind + data + struct.pack(">I",zlib.crc32(kind+data))
        header = struct.pack(">IIBBBBB",9000,9000,8,2,0,0,0)
        with TemporaryDirectory() as directory:
            path = Path(directory)/"trop_grande.png"
            path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR",header) +
                             chunk(b"IDAT",zlib.compress(b"")) + chunk(b"IEND",b""))
            with patch("photo_decay.io_utils.cv2.imdecode",side_effect=AssertionError("décodage inattendu")):
                with self.assertRaisesRegex(ValueError,"trop grande"):
                    load_image(path)

    def test_export_prepares_every_image_before_replacement(self) -> None:
        with TemporaryDirectory() as directory:
            paths = [Path(directory)/f"étape_{index}.png" for index in range(2)]
            for path in paths:
                path.write_bytes(b"contenu precedent")
            original = write_image
            calls = []
            def fail_second(path, image):
                calls.append(path)
                if len(calls) == 2:
                    raise ValueError(text.WRITE_ERROR.format(path=path))
                original(path, image)
            with patch("photo_decay.io_utils.write_image", side_effect=fail_second):
                with self.assertRaises(ValueError):
                    export_images(paths, [sample_image(2, 2)] * 2)
            self.assertTrue(all(path.read_bytes() == b"contenu precedent" for path in paths))
            self.assertEqual(len(list(Path(directory).iterdir())), 2)

    def test_export_rolls_back_partial_installation(self) -> None:
        with TemporaryDirectory() as directory:
            paths = [Path(directory)/f"étape_{index}.png" for index in range(2)]
            for path in paths:
                path.write_bytes(b"contenu precedent")
            replace = Path.replace
            def fail_second(source, target):
                if source.name == "1.png":
                    raise PermissionError("écriture refusée")
                return replace(source, target)
            with patch.object(Path, "replace", fail_second):
                with self.assertRaisesRegex(ValueError, "Impossible d’écrire"):
                    export_images(paths, [sample_image(2, 2)] * 2)
            self.assertTrue(all(path.read_bytes() == b"contenu precedent" for path in paths))

    def test_export_preserves_backups_if_restoration_is_denied(self) -> None:
        with TemporaryDirectory() as directory:
            paths = [Path(directory)/f"étape_{index}.png" for index in range(2)]
            for path in paths:
                path.write_bytes(b"contenu precedent")
            replace = Path.replace
            def fail_install_and_restore(source, target):
                if source.name in ("1.png", "0.precedent"):
                    raise PermissionError("écriture refusée")
                return replace(source, target)
            with patch.object(Path, "replace", fail_install_and_restore):
                with self.assertRaisesRegex(ValueError, "récupération"):
                    export_images(paths, [sample_image(2, 2)] * 2)
            backups = list(Path(directory).glob(".photo-decay-*/0.precedent"))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_bytes(), b"contenu precedent")

    def test_history_limit_branch_and_export_cursor(self) -> None:
        engine = DecayEngine(sample_image(12, 18), 6)
        history = History()
        try:
            history.push(engine, 0)
            for revision in range(1, 26):
                engine.advance(.2, 70, {"color"})
                engine.current = engine.render()
                history.push(engine, revision)
            self.assertEqual(len(history.entries), 20)
            self.assertEqual(history.entries[0].revision, 0)
            history.move(-5, engine)
            current = history.entries[history.index]
            selected = history.spaced(4)
            self.assertEqual(selected[-1], current)
            self.assertTrue(all(entry.elapsed <= engine.elapsed for entry in selected))
            engine.advance(.2, 70, {"color"})
            history.push(engine, 26)
            self.assertEqual(history.index, len(history.entries)-1)
            self.assertTrue(all(entry.revision <= current.revision or entry.revision == 26 for entry in history.entries))
        finally:
            history.close()

    def test_failed_snapshot_keeps_previous_history(self) -> None:
        engine = DecayEngine(sample_image(12, 18), 6)
        history = History()
        try:
            history.push(engine, 0)
            with patch("photo_decay.history.pickle.dump", side_effect=OSError("disque plein")):
                with self.assertRaises(OSError):
                    history.push(engine, 1)
            self.assertEqual(len(history.entries), 1)
            self.assertEqual(history.index, 0)
            self.assertEqual(len(list(Path(history.directory.name).iterdir())), 1)
        finally:
            history.close()


if __name__ == "__main__":
    unittest.main()
