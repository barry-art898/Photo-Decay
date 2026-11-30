"""Accumulation de glissements, d’ondulations et de cisaillements locaux."""
import numpy as np
from .utils import Effect, occurs


class Displacement(Effect):
    name = "shift"

    def step(self, state, dt: float, intensity: float, rng: np.random.Generator) -> None:
        if not occurs(1.35*intensity, dt, rng):
            return
        dx, dy = state.layers["dx"], state.layers["dy"]
        h, w = dx.shape
        x, y = rng.uniform(0,w), rng.uniform(0,h)
        rows, cols = np.ogrid[:h,:w]
        amp = state.scale * (2+16*intensity)
        mode = rng.integers(3)
        if mode == 0:
            mask = np.broadcast_to(np.abs(rows-y)<rng.uniform(1,max(1.01,h*.035)), (h,w))
            dx += mask * rng.uniform(-amp,amp)
        else:
            radius_x, radius_y = max(1,w*rng.uniform(.06,.26)), max(1,h*rng.uniform(.025,.19))
            envelope = np.exp(-2*((cols-x)/radius_x)**2 - 2*((rows-y)/radius_y)**2)
            wave = np.sin((rows-y)/radius_y*3) if mode == 1 else np.clip((cols-x)/radius_x,-1,1)
            dx += (envelope*wave*amp*rng.choice([-1,1])).astype(np.float32)
            dy += (envelope*amp*rng.uniform(-.42,.42)).astype(np.float32)
        np.clip(dx,-38*state.scale,38*state.scale,out=dx)
        np.clip(dy,-24*state.scale,24*state.scale,out=dy)
