"""Entailles progressives, fibres de papier et fragments en rotation."""
from __future__ import annotations

from typing import TYPE_CHECKING

import cv2
import numpy as np

from .utils import Effect, ink, occurs

if TYPE_CHECKING:
    from .decay_engine import State


def make_tear(shape: tuple[int, int], scale: float, rng: np.random.Generator) -> dict | None:
    """Construit une découpe irrégulière qui rejoint deux points du même bord."""
    height, width = shape
    side = int(rng.integers(4))
    length, depth_limit = (height, width) if side < 2 else (width, height)
    span = max(2., length * rng.uniform(.12, .34))
    start = rng.uniform(-span * .22, max(.1, length - span * .7))
    count = max(24, min(220, round(span / max(1., 2 * scale))))
    phase = np.linspace(0, 1, count)
    coarse = np.interp(phase, np.linspace(0, 1, 9), rng.normal(0, 1, 9))
    fine = np.interp(phase, np.linspace(0, 1, 47), rng.normal(0, 1, 47))
    envelope = np.sin(np.pi * phase) ** .75
    depth = envelope * (depth_limit * rng.uniform(.035, .15) + scale * (2.2 * coarse + .75 * fine))
    depth = np.maximum(depth, 0)
    along = start + phase * span
    if side == 0:
        path = np.column_stack((depth, along))
    elif side == 1:
        path = np.column_stack((width - 1 - depth, along))
    elif side == 2:
        path = np.column_stack((along, depth))
    else:
        path = np.column_stack((along, height - 1 - depth))
    x, y, roi_width, roi_height = cv2.boundingRect(np.rint(path).astype(np.int32))
    x0, y0 = max(0, x - 2), max(0, y - 2)
    x1, y1 = min(width, x + roi_width + 2), min(height, y + roi_height + 2)
    if x1 <= x0 or y1 <= y0:
        return None
    mask = np.zeros((y1-y0, x1-x0), np.uint8)
    local = np.rint((path - (x0, y0)) * 256).astype(np.int32)
    cv2.fillPoly(mask, [local], 255, cv2.LINE_AA, shift=8)
    if cv2.countNonZero(mask) < 6:
        return None
    outward = ((-1, 0), (1, 0), (0, -1), (0, 1))[side]
    translation = np.array(outward, np.float32) * rng.uniform(2.5, 8) * scale
    translation[1] += rng.uniform(1, 3) * scale
    # Les fibres sont préparées une seule fois et révélées avec leur segment.
    fibers = path + rng.normal(0, 1.1 * scale, path.shape)
    return {
        "path": path, "fibers": fibers, "origin": (x0, y0), "mask": mask,
        "pivot": path[0].copy(), "translation": translation,
        "angle": float(rng.uniform(-4, 4)), "cut": 0., "drawn": 1,
        "lift": 0., "fade": 0., "detach": bool(rng.random() < .26),
        "cut_duration": float(rng.uniform(1.2, 3.8)),
    }


class Tears(Effect):
    name = "tears"

    def reset(self, shape: tuple[int, int], rng: np.random.Generator) -> dict:
        return {"pieces": [], "reserved": np.zeros(shape, np.uint8)}

    def step(self, state: State, dt: float, intensity: float, rng: np.random.Generator) -> None:
        data = state.effects[self.name]
        pieces = data["pieces"]
        growing = sum(piece["cut"] < 1 or piece["lift"] < 1 for piece in pieces)
        if len(pieces) < 12 and growing < 3 and occurs(.19 * intensity ** 1.45, dt, rng):
            piece = make_tear(state.shape, state.scale, rng)
            if piece is not None:
                x, y = piece["origin"]
                height, width = piece["mask"].shape
                occupied = data["reserved"][y:y+height, x:x+width]
                overlap = cv2.countNonZero(cv2.bitwise_and(occupied, piece["mask"]))
                if overlap < .08 * cv2.countNonZero(piece["mask"]):
                    cv2.max(occupied, piece["mask"], dst=occupied)
                    pieces.append(piece)
        for piece in pieces:
            if piece["cut"] < 1:
                piece["cut"] = min(1., piece["cut"] + dt * (.25 + intensity) / piece["cut_duration"])
                end = min(len(piece["path"]), 1 + int(piece["cut"] * (len(piece["path"]) - 1)))
                self.draw_cut(piece, end, state)
            elif piece["lift"] < 1:
                piece["lift"] = min(1., piece["lift"] + dt * (.2 + .45 * intensity))
            elif piece["detach"]:
                piece["fade"] = min(1., piece["fade"] + dt * (.35 + intensity))

    @staticmethod
    def draw_cut(piece: dict, end: int, state: State) -> None:
        """Inscrit une entaille et des fibres sous-pixel autour de son avancée."""
        start = piece["drawn"]
        if end <= start:
            return
        path = piece["path"]
        for index in range(start, end):
            segment = path[index-1:index+1]
            ink(state.layers["missing"], segment, max(1, round(.6 * state.scale)), .72)
            ink(state.layers["tear_shadow"], segment + (state.scale, state.scale),
                max(1, round(2 * state.scale)), .38)
            ink(state.layers["fiber"], segment - (.5 * state.scale, .5 * state.scale),
                max(1, round(1.2 * state.scale)), .5)
            if index % 2 == 0:
                ink(state.layers["fiber"], [path[index], piece["fibers"][index]], 1, .54)
        piece["drawn"] = end


def piece_transform(piece: dict, fx: float, fy: float, *, shadow: bool = False) -> np.ndarray:
    """Transforme un fragment en respectant le centre des pixels à chaque échelle."""
    lift = piece["lift"]
    eased = lift * lift * (3 - 2 * lift)
    angle = piece["angle"] * eased
    pivot = (piece["pivot"] + .5) * (fx, fy) - .5
    matrix = cv2.getRotationMatrix2D(tuple(pivot), angle, 1)
    matrix[:, 2] += piece["translation"] * (fx, fy) * eased
    if shadow:
        matrix[:, 2] += np.array([1.1 * fx, 1.6 * fy]) * (.25 + eased)
    return matrix
