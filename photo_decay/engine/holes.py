"""Petites pertes de matière aux contours persistants et irréguliers."""
from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from .utils import Effect, ink, jagged, occurs

if TYPE_CHECKING:
    from .decay_engine import State


class Holes(Effect):
    name = "holes"

    def reset(self, shape: tuple[int, int], rng: np.random.Generator) -> dict:
        return {"growing": [], "age": 0.}

    def step(self, state: State, dt: float, intensity: float, rng: np.random.Generator) -> None:
        data = state.effects[self.name]
        data["age"] += dt
        height, width = state.shape
        rate = .39 * intensity ** 1.65 * min(1, data["age"] / 15)
        if len(data["growing"]) < 8 and occurs(rate, dt, rng):
            x, y = rng.uniform(0, width), rng.uniform(0, height)
            if rng.random() < .58:
                if rng.random() < .5:
                    x = rng.choice([0, width-1]) + rng.normal(0, .065 * width)
                else:
                    y = rng.choice([0, height-1]) + rng.normal(0, .065 * height)
            coarse = np.interp(np.arange(48), np.arange(0, 49, 4), rng.uniform(.7, 1.2, 13))
            rays = coarse * rng.uniform(.88, 1.12, 48)
            radius = rng.uniform(3, 23) * state.scale * (.5 + .65 * intensity)
            data["growing"].append({"center": (x, y), "radius": radius,
                                    "size": max(.5, radius * .3), "rays": rays, "credit": .13})
        growing = []
        for hole in data["growing"]:
            hole["credit"] += dt
            if hole["credit"] >= .13:
                hole["credit"] -= .13
                hole["size"] = min(hole["radius"], hole["size"] + state.scale * (.21 + .5 * intensity))
                contour = jagged(hole["center"], hole["size"], hole["rays"])
                ink(state.layers["holes"], contour, 1, 1, fill=True)
            if hole["size"] < hole["radius"]:
                growing.append(hole)
        data["growing"] = growing
