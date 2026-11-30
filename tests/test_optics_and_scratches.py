"""Régressions du relief, des filtres optiques et de leur état persistant."""
from __future__ import annotations

import pickle
import unittest

import cv2
import numpy as np

from photo_decay.engine.decay_engine import DecayEngine
from photo_decay.engine.optics import apply_optics, filter_support
from photo_decay.engine.scratches import TRACE_LAYERS, build_trace, reveal_trace


class OpticsTests(unittest.TestCase):
    def setUp(self) -> None:
        cv2.setNumThreads(4)

    def test_neutral_and_uniform_surface(self) -> None:
        image = np.full((75, 87, 3), 80, np.uint8)
        alpha = np.full(image.shape[:2], 255, np.uint8)
        np.testing.assert_array_equal(apply_optics(image, alpha, np.zeros(3), 1), image)
        np.testing.assert_array_equal(
            apply_optics(image, alpha, np.array([.8, .7, .6]), 1), image)

    def test_focus_softens_details_and_glow_surrounds_highlights(self) -> None:
        image = np.zeros((129, 129, 3), np.uint8)
        image[56:73, 56:73] = 255
        alpha = np.full(image.shape[:2], 255, np.uint8)
        glow = apply_optics(image, alpha, np.array([0, .9, 0]), 1)
        self.assertGreater(int(glow[64, 78, 0]), 0)
        np.testing.assert_array_equal(glow[0, 0], image[0, 0])
        checker = ((np.indices((96, 96)).sum(axis=0) % 2) * 150 + 40).astype(np.uint8)
        texture = cv2.merge((checker, checker, checker))
        result = apply_optics(texture, alpha[:96, :96], np.array([.8, 0, 0]), 1)
        self.assertLess(float(result.std()), float(texture.std()) * .55)

    def test_sharpening_has_no_hard_edge_overshoot(self) -> None:
        image = np.full((75, 90, 3), 40, np.uint8)
        image[:, 45:] = 190
        alpha = np.full(image.shape[:2], 255, np.uint8)
        result = apply_optics(image, alpha, np.array([0, 0, .9]), 1)
        np.testing.assert_array_equal(result, image)

    def test_hidden_colors_cannot_pollute_visible_edges(self) -> None:
        image = np.full((97, 115, 3), (10, 40, 240), np.uint8)
        alpha = np.zeros(image.shape[:2], np.uint8)
        alpha[20:77, 28:87] = 255
        image[alpha > 0] = (170, 180, 190)
        second = image.copy()
        second[alpha == 0] = (255, 0, 15)
        settings = np.array([.85, .8, .65])
        first_result = apply_optics(image, alpha, settings, 1.3)
        second_result = apply_optics(second, alpha, settings, 1.3)
        np.testing.assert_array_equal(first_result[alpha > 0], second_result[alpha > 0])

    def test_bands_match_whole_image(self) -> None:
        image = np.random.default_rng(8).integers(0, 256, (259, 173, 3), np.uint8)
        alpha = np.full(image.shape[:2], 255, np.uint8)
        settings = np.array([.8, .7, .6])
        scale = 1.3
        whole = apply_optics(image, alpha, settings, scale)
        output = np.empty_like(whole)
        margin = filter_support(settings, scale)
        for start in range(0, image.shape[0], 52):
            end = min(image.shape[0], start + 52)
            lo = max(0, (start - margin) // 4 * 4)
            hi = min(image.shape[0], (end + margin + 3) // 4 * 4)
            band = apply_optics(image[lo:hi], alpha[lo:hi], settings, scale)
            output[start:end] = band[start-lo:end-lo]
        error = np.abs(output.astype(np.int16) - whole.astype(np.int16))
        self.assertLessEqual(int(error.max()), 1)

    def test_tiny_images(self) -> None:
        for shape in ((1, 1), (1, 17), (19, 1)):
            image = np.full((*shape, 3), 90, np.uint8)
            alpha = np.full(shape, 128, np.uint8)
            result = apply_optics(image, alpha, np.array([.9, .8, .7]), .12)
            self.assertEqual(result.shape, image.shape)
            self.assertLessEqual(int(np.abs(result.astype(int) - 90).max()), 1)


class ScratchTests(unittest.TestCase):
    def test_trace_grows_and_preserves_existing_marks(self) -> None:
        shape = (260, 380)
        trace = build_trace(shape, 1, 1, np.random.default_rng(5), paper=True)
        self.assertIsNotNone(trace)
        layers = {name: np.zeros(shape, np.uint8) for name in TRACE_LAYERS}
        self.assertFalse(reveal_trace(trace, layers, .01))
        initial = {name: layer.copy() for name, layer in layers.items()}
        initial_area = np.count_nonzero(layers["scratch"])
        self.assertTrue(reveal_trace(trace, layers, 3))
        self.assertGreater(np.count_nonzero(layers["scratch"]), initial_area)
        for name in TRACE_LAYERS:
            self.assertTrue(np.all(layers[name] >= initial[name]))
            self.assertGreater(np.count_nonzero(layers[name]), 0)

    def test_freeze_and_resume_with_growing_traces(self) -> None:
        image = np.full((180, 270, 4), 190, np.uint8)
        image[:, :, 3] = 255
        engine = DecayEngine(image, 9)
        active = {"color", "wear"}
        for _ in range(600):
            engine.advance(1 / 60, 90, active)
            if engine.state.effects["wear"]["traces"]:
                break
        self.assertTrue(engine.state.effects["wear"]["traces"])
        snapshot = pickle.dumps(engine.snapshot(), protocol=5)
        engine.advance(2, 90, active)
        expected = engine.render()
        engine.restore(pickle.loads(snapshot))
        for _ in range(60):
            engine.advance(1 / 30, 90, active)
        np.testing.assert_array_equal(engine.render(), expected)
        frozen = pickle.dumps((engine.state.effects["wear"], engine.state.effects["optics"]))
        marks = {name: engine.state.layers[name].copy() for name in TRACE_LAYERS}
        engine.advance(1, 90, {"light"})
        self.assertEqual(pickle.dumps((engine.state.effects["wear"], engine.state.effects["optics"])), frozen)
        for name, layer in marks.items():
            np.testing.assert_array_equal(engine.state.layers[name], layer)


if __name__ == "__main__":
    unittest.main()
