"""Transitions de lumière et virages de couleur inspirés de la pellicule."""
from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

from .utils import Effect

if TYPE_CHECKING:
    from .decay_engine import State


class Drift(Effect):
    looks: tuple[tuple[float, ...], ...]
    first_change: float
    interval: tuple[float, float]
    response: tuple[float, float]

    def reset(self, shape: tuple[int, int], rng: np.random.Generator) -> dict:
        return {
            "value": np.zeros(len(self.looks[0])),
            "target": np.zeros(len(self.looks[0])),
            "wait": self.first_change,
            "response": self.response[0],
            "look": -1,
        }

    def step(self, state: State, dt: float, intensity: float, rng: np.random.Generator) -> None:
        data = state.effects[self.name]
        data["wait"] -= dt * (0.24 + intensity)
        if data["wait"] <= 0:
            # Choisir un autre virage pour rendre chaque bascule perceptible.
            look = int(rng.integers(len(self.looks) - (data["look"] >= 0)))
            if look >= data["look"] >= 0:
                look += 1
            data["look"] = look
            amplitude = min(1., intensity * 1.65)
            data["target"][:] = np.asarray(self.looks[look]) * amplitude
            data["wait"] = rng.uniform(*self.interval)
            data["response"] = rng.uniform(*self.response)
        value = data["value"]
        value += (data["target"] - value) * -np.expm1(-dt / data["response"])


class LightDrift(Drift):
    name = "light"
    first_change = .24
    interval = (.7, 2.7)
    response = (.16, .65)
    # Exposition, contraste, puis relèvement ou densification des ombres.
    looks = ((.82, .43, .21), (-.77, .88, -.71), (.29, -.72, .9),
             (.62, .95, -.32), (-.46, -.25, .34), (.08, .74, -.67))


class ColorDrift(Drift):
    name = "color"
    first_change = .48
    interval = (.95, 3.2)
    response = (.12, .72)
    # Saturation, teinte, chaleur, vert/magenta et tons foncés/clairs.
    looks = ((.45, .42, .85, -.22, -.56, .92),       # Ambre
             (.25, -.68, -.86, .20, -.86, .28),     # Bleu nocturne
             (.72, .22, .25, -.94, -.36, .82),      # Rose
             (-.5, .78, -.48, .83, -.65, .29),      # Vert minéral
             (-.82, -.22, .66, .31, -.17, .51),    # Sépia pâle
             (.83, -.9, -.41, -.36, .65, -.57),    # Violet
             (.3, .08, .44, .62, -.87, .87))       # Turquoise et or
