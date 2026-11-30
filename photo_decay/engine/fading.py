"""Plaques de décoloration aux contours diffus."""
import cv2
import numpy as np
from .utils import Effect, cloud


class Fading(Effect):
    name = "fade"

    def reset(self, shape: tuple[int, int], rng: np.random.Generator) -> dict:
        h, w = shape
        small = (max(2, round(h/8)), max(2, round(w/8)))
        field = .7*cloud(small,rng,8) + .3*cloud(small,rng,24)
        return {"field": field, "age": 0., "last": 0.}

    def step(self, state, dt: float, intensity: float, rng: np.random.Generator) -> None:
        data = state.effects[self.name]
        data["age"] += dt * intensity
        if data["age"] - data["last"] < .085:
            return
        data["last"] = data["age"]
        growth = 1-np.exp(-data["age"]*.044)
        coverage = np.clip((data["field"]-.83+.48*growth)*4,0,1) * (.32+.68*growth)
        coverage *= coverage * (3-2*coverage)
        cv2.resize(np.rint(coverage*255).astype(np.uint8), state.shape[::-1],
                   dst=state.layers["fade"], interpolation=cv2.INTER_LINEAR)
