"""Outils de dessin et contrat commun des effets."""
from __future__ import annotations

from typing import TYPE_CHECKING
import cv2
import numpy as np

if TYPE_CHECKING:
    from .decay_engine import State


class Effect:
    """Un effet évolue uniquement dans ses propres couches."""

    name: str

    def reset(self, shape: tuple[int, int], rng: np.random.Generator) -> dict:
        return {}

    def step(self, state: State, dt: float, intensity: float, rng: np.random.Generator) -> None:
        raise NotImplementedError


def occurs(rate: float, dt: float, rng: np.random.Generator) -> bool:
    return bool(rng.random() < -np.expm1(-rate * dt))


def cloud(shape: tuple[int, int], rng: np.random.Generator, cells: int) -> np.ndarray:
    """Produit un champ continu dont les plaques suivent le format de l’image."""
    h, w = shape
    small = rng.random((max(2, round(cells*h/max(h,w))), max(2, round(cells*w/max(h,w)))), dtype=np.float32)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_CUBIC)


def ink(mask: np.ndarray, points: list, width: int, opacity: float, fill: bool = False,
        closed: bool = False) -> None:
    """Dessine dans une région locale en préservant les marques précédentes."""
    pts = np.rint(points).astype(np.int32)
    x, y, w, h = cv2.boundingRect(pts)
    pad = width + 2
    x0, y0 = max(0, x-pad), max(0, y-pad)
    x1, y1 = min(mask.shape[1], x+w+pad), min(mask.shape[0], y+h+pad)
    if x1 <= x0 or y1 <= y0:
        return
    patch = np.zeros((y1-y0, x1-x0), np.uint8)
    pts -= (x0, y0)
    value = round(255 * np.clip(opacity, 0, 1))
    if fill:
        cv2.fillPoly(patch, [pts], value, cv2.LINE_AA)
    else:
        cv2.polylines(patch, [pts], closed, value, width, cv2.LINE_AA)
    dst = mask[y0:y1, x0:x1]
    source = patch.astype(np.float32) / 255 if mask.dtype == np.float32 else patch
    np.maximum(dst, source, out=dst)


def jagged(center: tuple[float, float], radius: float, rays: np.ndarray) -> np.ndarray:
    angles = np.arange(len(rays)) * (2*np.pi / len(rays))
    return np.column_stack((np.cos(angles), np.sin(angles))) * (radius*rays[:, None]) + center
