"""Régressions de l’étalonnage et de sa reprise dans la simulation."""
from __future__ import annotations

import pickle
import unittest

import numpy as np

from photo_decay.engine.adjustments import ColorDrift, LightDrift
from photo_decay.engine.decay_engine import DecayEngine
from photo_decay.engine.grading import build_color_lut, grade_image, tone_curve


class GradingTests(unittest.TestCase):
    def test_neutral_is_exact(self) -> None:
        image = np.random.default_rng(3).integers(0, 256, (31, 57, 3), np.uint8)
        np.testing.assert_array_equal(grade_image(image, np.zeros(3), np.zeros(7)), image)

    def test_contrast_preserves_gray_order_and_endpoints(self) -> None:
        ramp = np.broadcast_to(np.arange(256, dtype=np.uint8)[None, :, None], (1, 256, 3)).copy()
        for profile in LightDrift.looks:
            with self.subTest(profile=profile):
                light = np.asarray(profile)
                curve = tone_curve(light)
                self.assertTrue(np.all(np.diff(curve) > 0))
                output = grade_image(ramp, light, np.zeros(7))[0]
                self.assertTrue(np.all(np.diff(output[:, 0].astype(int)) >= 0))
                np.testing.assert_array_equal(output[:, 0], output[:, 1])
                np.testing.assert_array_equal(output[:, 1], output[:, 2])
                np.testing.assert_array_equal(output[[0, -1], 0], [0, 255])
                # Les valeurs proches des extrêmes ne forment pas de longues plages écrêtées.
                self.assertLessEqual(np.count_nonzero(output[:, 0] == 0), 8)
                self.assertLessEqual(np.count_nonzero(output[:, 0] == 255), 8)

    def test_positive_contrast_strengthens_midtones(self) -> None:
        curve = tone_curve(np.array([0., .95, 0.]))
        self.assertGreater(curve[176] - curve[80], (176 - 80) / 255)

    def test_color_profiles_are_finite_and_in_gamut(self) -> None:
        light = np.array([.5, .8, -.4])
        for profile in ColorDrift.looks:
            with self.subTest(profile=profile):
                table = build_color_lut(light, np.asarray(profile))
                self.assertTrue(np.all(np.isfinite(table)))
                self.assertGreaterEqual(float(table.min()), 0)
                self.assertLessEqual(float(table.max()), 1)

    def test_output_does_not_depend_on_image_partition(self) -> None:
        image = np.random.default_rng(4).integers(0, 256, (73, 87, 3), np.uint8)
        light = np.array(LightDrift.looks[1])
        color = np.array(ColorDrift.looks[2])
        whole = grade_image(image, light, color)
        parts = np.concatenate([grade_image(part, light, color) for part in np.array_split(image, 5)])
        np.testing.assert_array_equal(whole, parts)

    def test_snapshot_resume_and_disabled_effects(self) -> None:
        image = np.random.default_rng(5).integers(0, 256, (84, 126, 4), np.uint8)
        engine = DecayEngine(image, 938)
        active = {"light", "color"}
        engine.advance(3, 75, active)
        original_state = pickle.dumps(engine.snapshot(), protocol=5)
        engine.advance(2, 75, active)
        expected = engine.render()
        engine.restore(pickle.loads(original_state))
        for _ in range(60):
            engine.advance(1 / 30, 75, active)
        np.testing.assert_array_equal(engine.render(), expected)
        frozen = engine.state.effects["color"]["value"].copy()
        engine.advance(1, 75, {"light"})
        np.testing.assert_array_equal(engine.state.effects["color"]["value"], frozen)
        np.testing.assert_array_equal(engine.render()[:, :, 3], image[:, :, 3])
        np.testing.assert_array_equal(engine.original, image)


if __name__ == "__main__":
    unittest.main()
