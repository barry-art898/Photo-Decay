"""Réseau ramifié qui grandit segment après segment."""
import math
import numpy as np
from .utils import Effect, ink, occurs


class Cracks(Effect):
    name = "cracks"

    def reset(self, shape: tuple[int, int], rng: np.random.Generator) -> dict:
        return {"tips": [], "ends": [], "credit": 0.}

    def step(self, state, dt: float, intensity: float, rng: np.random.Generator) -> None:
        h, w = state.shape
        data = state.effects[self.name]
        tips, ends = data["tips"], data["ends"]
        if len(tips) < 14 and occurs(.7 * intensity, dt, rng):
            side = rng.integers(4)
            x, y = [(0, rng.uniform(0,h)), (w-1, rng.uniform(0,h)),
                    (rng.uniform(0,w), 0), (rng.uniform(0,w), h-1)][side]
            angle = [0, math.pi, math.pi/2, -math.pi/2][side] + rng.normal(0,.48)
            if ends and rng.random() < .3:
                x, y = ends[int(rng.integers(len(ends)))]
                angle = rng.uniform(0, 2*math.pi)
            tips.append([x, y, angle, int(rng.integers(12, 38)), 0])
        data["credit"] += dt * (8 + 23*intensity)
        count = int(data["credit"])
        data["credit"] -= count
        for _ in range(count):
            for tip in tips[:]:
                x, y, angle, remaining, depth = tip
                angle += rng.normal(0, .39)
                length = rng.uniform(3, 12) * state.scale
                nx, ny = x+math.cos(angle)*length, y+math.sin(angle)*length
                width = max(1, min(4, round(rng.uniform(1,3.5)*state.scale/(1+.5*depth))))
                ink(state.layers["crack"], [(x,y),(nx,ny)], width, rng.uniform(.48,.91))
                ink(state.layers["crack_rim"], [(x+1,y-1),(nx+1,ny-1)], 1, rng.uniform(.2,.48))
                if remaining % 5 == 0 and 0 <= nx < w and 0 <= ny < h:
                    ends.append((nx,ny))
                    del ends[:-70]
                if not (-2 <= nx < w+2 and -2 <= ny < h+2) or remaining <= 1:
                    tips.remove(tip)
                    continue
                tip[:] = [nx,ny,angle,remaining-1,depth]
                if depth < 2 and len(tips) < 18 and rng.random() < .073/(depth+1):
                    tips.append([nx,ny,angle+rng.choice([-1,1])*rng.uniform(.45,1.2),
                                 max(3,remaining//2),depth+1])
