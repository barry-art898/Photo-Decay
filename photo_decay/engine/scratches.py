"""Rayures progressives d’émulsion, abrasions et relief sous une lumière commune."""
from __future__ import annotations

from typing import TYPE_CHECKING

import cv2
import numpy as np

from .utils import Effect, cloud, ink, jagged, occurs

if TYPE_CHECKING:
    from .decay_engine import State

# La lumière vient du haut gauche pour toutes les traces du support.
LIGHT_DIRECTION = (-.62, -.78)
TRACE_LAYERS = ("scratch", "scratch_shadow", "scratch_rim")


def smooth_noise(count: int, rng: np.random.Generator, sigma: float) -> np.ndarray:
    """Produit une variation continue le long d’une trajectoire."""
    samples = rng.normal(0, 1, (1, count)).astype(np.float32)
    return cv2.GaussianBlur(samples, (0, 0), sigma).ravel()


def polygon_mask(shape: tuple[int, int], polygon: np.ndarray, opacity: int) -> np.ndarray:
    """Rasterise à une précision sous-pixel, y compris les extrémités effilées."""
    mask = np.zeros(shape, np.uint8)
    points = np.rint(polygon * 256).astype(np.int32)
    cv2.fillPoly(mask, [points], int(opacity), cv2.LINE_AA, shift=8)
    return mask


def paper_fibers(body: np.ndarray, left: np.ndarray, right: np.ndarray, scale: float,
                 rng: np.random.Generator) -> np.ndarray:
    """Sépare une abrasion large en filaments irréguliers et matière résiduelle."""
    fibers = np.zeros_like(body)
    for position in np.linspace(.12, .88, int(rng.integers(3, 6))):
        wandering = np.clip(position + .17 * smooth_noise(len(left), rng, 2), .04, .96)
        path = left * wandering[:, None] + right * (1 - wandering[:, None])
        opacity = int(rng.integers(110, 235))
        cv2.polylines(fibers, [np.rint(path * 256).astype(np.int32)], False,
                      opacity, max(1, round(.55 * scale)), cv2.LINE_AA, shift=8)
    fibers = cv2.multiply(fibers, body, scale=1 / 255)
    residue = cv2.convertScaleAbs(body, alpha=.28)
    return cv2.max(residue, fibers)


def build_trace(shape: tuple[int, int], scale: float, intensity: float,
                rng: np.random.Generator, *, paper: bool) -> dict | None:
    """Prépare une empreinte de matière complète avant sa révélation progressive."""
    height, width = shape
    x, y = rng.uniform(0, width), rng.uniform(0, height)
    if rng.random() < .4:
        x = rng.choice([0., width - 1.]) + rng.normal(0, width * .075)
    length = min(shape) * rng.uniform(.045, .21 if paper else .46)
    count = max(12, min(220, round(length / max(1., 2.4 * scale))))
    phase = np.linspace(0, 1, count)
    angle = rng.uniform(-np.pi, np.pi) if paper else np.pi / 2 + rng.normal(0, .19)
    along = np.array([np.cos(angle), np.sin(angle)])
    across = np.array([-along[1], along[0]])
    bend = np.sin(phase * np.pi * rng.uniform(.6, 1.5)) * rng.uniform(-4, 4)
    bend += np.cumsum(smooth_noise(count, rng, 2.1)) * .48
    path = (x, y) + phase[:, None] * length * along + bend[:, None] * scale * across
    tangents = np.gradient(path, axis=0)
    tangents /= np.maximum(np.linalg.norm(tangents, axis=1, keepdims=True), 1e-6)
    normals = np.column_stack((-tangents[:, 1], tangents[:, 0]))
    radius = rng.uniform(1.5, 4.2) if paper else rng.uniform(.26, .85)
    taper = np.sin(phase * np.pi) ** .6
    widths = radius * scale * taper * np.clip(1 + .65 * smooth_noise(count, rng, 2.2), .4, 1.7)
    widths *= .65 + .35 * min(intensity, 1)
    pressure = np.clip(.82 + .42 * smooth_noise(count, rng, 2.4), .2, 1)
    for _ in range(int(rng.integers(1, 4))):
        center = rng.uniform(.12, .88)
        span = rng.uniform(.008, .04)
        pressure *= 1 - rng.uniform(.5, .95) * np.exp(-((phase - center) / span) ** 2)
    offset = widths[:, None] * normals
    left, right = path + offset, path - offset
    margin = max(3, round(4 * scale))
    minimum = np.floor(np.minimum(left.min(axis=0), right.min(axis=0))).astype(int) - margin
    maximum = np.ceil(np.maximum(left.max(axis=0), right.max(axis=0))).astype(int) + margin + 1
    x0, y0 = max(0, minimum[0]), max(0, minimum[1])
    x1, y1 = min(width, maximum[0]), min(height, maximum[1])
    if x1 <= x0 or y1 <= y0:
        return None
    left -= (x0, y0)
    right -= (x0, y0)
    patch_shape = (y1 - y0, x1 - x0)
    body = np.zeros(patch_shape, np.uint8)
    gain = rng.uniform(.58, .92) * (.6 + .4 * min(intensity, 1))
    for index in range(count - 1):
        contour = np.array([left[index], left[index + 1], right[index + 1], right[index]])
        opacity = round(255 * gain * float(pressure[index:index + 2].mean()))
        cv2.max(body, polygon_mask(patch_shape, contour, opacity), dst=body)
    # Une faible rugosité de surface laisse varier la matière sur toute la largeur.
    texture = rng.uniform(.68, 1, patch_shape).astype(np.float32)
    texture = cv2.GaussianBlur(texture, (3, 3), .6)
    body = np.rint(body * texture).astype(np.uint8)
    softened = cv2.GaussianBlur(body, (0, 0), max(.45, .55 * scale))
    slope_x = cv2.Sobel(softened, cv2.CV_32F, 1, 0, ksize=3, scale=1 / 8)
    slope_y = cv2.Sobel(softened, cv2.CV_32F, 0, 1, ksize=3, scale=1 / 8)
    illumination = slope_x * LIGHT_DIRECTION[0] + slope_y * LIGHT_DIRECTION[1]
    ridge = np.rint(np.clip(illumination * (1.6 if paper else 1.2), 0, 110)).astype(np.uint8)
    shadow = np.clip(-illumination * 1.4, 0, 100).astype(np.uint8)
    shadow = cv2.GaussianBlur(shadow, (0, 0), max(.35, .65 * scale))
    material = paper_fibers(softened, left, right, scale, rng) if paper else softened
    removed = cv2.convertScaleAbs(material, alpha=.86 if paper else .57)
    return {
        "origin": (x0, y0), "left": left, "right": right,
        "patches": dict(zip(TRACE_LAYERS, (removed, shadow, ridge))),
        "reveal_radius": max(2, round(3 * .65 * scale) + 1),
        "progress": 1., "exposed": 0, "duration": rng.uniform(.28, 1.3),
    }


def reveal_trace(trace: dict, layers: dict[str, np.ndarray], dt: float) -> bool:
    """Expose la matière sans créer de faux relief à la pointe temporaire."""
    count = len(trace["left"])
    trace["progress"] = min(count - 1, trace["progress"] + dt * (count - 1) / trace["duration"])
    end = min(count, 1 + int(trace["progress"]))
    if end <= trace["exposed"]:
        return end == count
    trace["exposed"] = end
    shape = trace["patches"]["scratch"].shape
    contour = np.concatenate((trace["left"][:end], trace["right"][:end][::-1]))
    visible = polygon_mask(shape, contour, 255)
    # Une petite marge révèle également le liseré et la pénombre de la trace.
    radius = trace["reveal_radius"]
    visible = cv2.dilate(visible, np.ones((2 * radius + 1, 2 * radius + 1), np.uint8))
    x, y = trace["origin"]
    height, width = shape
    for name, patch in trace["patches"].items():
        target = layers[name][y:y + height, x:x + width]
        stamp = cv2.multiply(patch, visible, scale=1 / 255)
        cv2.max(target, stamp, dst=target)
    return end == count


class Scratches(Effect):
    name = "wear"

    def reset(self, shape: tuple[int, int], rng: np.random.Generator) -> dict:
        height, width = shape
        yy, xx = np.ogrid[-1:1:complex(height), -1:1:complex(width)]
        edge = np.maximum(np.abs(xx), np.abs(yy))
        texture = .68 * cloud(shape, rng, 15) + .32 * cloud(shape, rng, 51)
        return {"edge": np.clip((edge - .69) * 2.8, 0, 1).astype(np.float32) * texture,
                "age": 0., "last": 0., "traces": []}

    def step(self, state: State, dt: float, intensity: float, rng: np.random.Generator) -> None:
        data = state.effects[self.name]
        data["age"] += dt * intensity
        if data["age"] - data["last"] >= .35:
            data["last"] = data["age"]
            strength = 1 - np.exp(-data["age"] * .032)
            state.layers["abrasion"][:] = np.rint(data["edge"] * strength * 180).astype(np.uint8)
        if len(data["traces"]) < 8 and occurs(1.7 * intensity, dt, rng):
            if rng.random() < .76:
                trace = build_trace(state.shape, state.scale, intensity, rng, paper=rng.random() < .24)
                if trace is not None:
                    data["traces"].append(trace)
            else:
                self.flakes(state, intensity, rng)
        growing = []
        for trace in data["traces"]:
            if not reveal_trace(trace, state.layers, dt * (.4 + .6 * intensity)):
                growing.append(trace)
        data["traces"] = growing

    @staticmethod
    def flakes(state: State, intensity: float, rng: np.random.Generator) -> None:
        height, width = state.shape
        x, y = rng.uniform(0, width), rng.uniform(0, height)
        for _ in range(int(rng.integers(4, 14))):
            center = (x + rng.normal(0, 11 * state.scale), y + rng.normal(0, 17 * state.scale))
            radius = max(.35, rng.uniform(.3, 1.8) * state.scale)
            polygon = jagged(center, radius, rng.uniform(.55, 1.4, 7))
            layer = state.layers["scratch" if rng.random() < .57 else "dust"]
            ink(layer, polygon, 1, rng.uniform(.12, .5) * min(1., intensity), fill=True)
