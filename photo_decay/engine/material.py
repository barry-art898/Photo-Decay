"""Échantillonnage du papier et composition géométrique en alpha prémultiplié."""
from __future__ import annotations

import math

import cv2
import numpy as np

from .tears import piece_transform


def premultiply(image: np.ndarray) -> np.ndarray:
    """Conserve la précision des franges avec quatre canaux sur 16 bits."""
    blue, green, red, alpha = cv2.split(image)
    channels = [cv2.multiply(channel, alpha, scale=257 / 255, dtype=cv2.CV_16U)
                for channel in (blue, green, red)]
    channels.append(cv2.multiply(alpha, 257, dtype=cv2.CV_16U))
    return cv2.merge(channels)


def unpremultiply(image: np.ndarray) -> np.ndarray:
    """Rend les pixels transparents noirs et restaure les couleurs visibles."""
    blue, green, red, alpha = cv2.split(image)
    channels = [cv2.divide(channel, alpha, scale=255, dtype=cv2.CV_8U)
                for channel in (blue, green, red)]
    channels.append(cv2.convertScaleAbs(alpha, alpha=1 / 257))
    return cv2.merge(channels)


def resize_bgra(image: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    """Réduit l’image sans mélanger les couleurs cachées sous son alpha."""
    if image[:, :, 3].min() == 255:
        return cv2.resize(image, size, interpolation=cv2.INTER_AREA)
    return unpremultiply(cv2.resize(premultiply(image), size, interpolation=cv2.INTER_AREA))


def sample_layer(layer: np.ndarray, size: tuple[int, int], lo: int, hi: int) -> np.ndarray:
    """Garde le même repère et le même échantillonnage pour toutes les bandes."""
    width, height = size
    source_height, source_width = layer.shape[:2]
    if (source_width, source_height) == size:
        return layer[lo:hi]
    if lo == 0 and hi == height and max(size) <= 880:
        return cv2.resize(layer, size, interpolation=cv2.INTER_LINEAR)
    transform = np.array([[source_width / width, 0, (source_width / width - 1) / 2],
                          [0, source_height / height, (lo + .5) * source_height / height - .5]], np.float32)
    return cv2.warpAffine(layer, transform, (width, hi-lo),
                          flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_REPLICATE)


def warp_patch(image: np.ndarray, matrix: np.ndarray, origin: tuple[int, int],
               width: int, lo: int, hi: int, padding: int = 2) -> tuple | None:
    """Limite une transformation affine à son emprise utile dans la bande."""
    x, y = origin
    height, patch_width = image.shape[:2]
    corners = np.array([[x, y], [x+patch_width, y], [x, y+height], [x+patch_width, y+height]], np.float64)
    transformed = corners @ matrix[:, :2].T + matrix[:, 2]
    minimum = np.floor(transformed.min(axis=0)).astype(int) - padding
    maximum = np.ceil(transformed.max(axis=0)).astype(int) + padding
    x0, y0 = max(0, minimum[0]), max(lo, minimum[1])
    x1, y1 = min(width, maximum[0]), min(hi, maximum[1])
    if x1 <= x0 or y1 <= y0:
        return None
    local = matrix.copy()
    local[:, 2] += matrix[:, :2] @ (x, y) - (x0, y0)
    result = cv2.warpAffine(image, local, (x1-x0, y1-y0), flags=cv2.INTER_LINEAR,
                            borderMode=cv2.BORDER_CONSTANT, borderValue=0)
    return (x0, y0-lo, x1, y1-lo), result


def piece_source(piece: dict, fx: float, fy: float, width: int, lo: int, hi: int) -> tuple | None:
    """Échantillonne le masque du fragment dans le repère de l’original."""
    x, y = piece["origin"]
    source_height, source_width = piece["mask"].shape
    x0, y0 = max(0, math.floor(x * fx) - 1), max(lo, math.floor(y * fy) - 1)
    x1 = min(width, math.ceil((x + source_width) * fx) + 1)
    y1 = min(hi, math.ceil((y + source_height) * fy) + 1)
    if x1 <= x0 or y1 <= y0:
        return None
    transform = np.array([[fx, 0, (x+.5)*fx-.5-x0], [0, fy, (y+.5)*fy-.5-y0]], np.float64)
    mask = cv2.warpAffine(piece["mask"], transform, (x1-x0, y1-y0), flags=cv2.INTER_LINEAR)
    return (x0, y0, x1, y1), mask


def cast_shadow(canvas: np.ndarray, fragment: np.ndarray, piece: dict, origin: tuple[int, int],
                fx: float, fy: float, scale: float, lo: int, hi: int) -> None:
    """Pose une pénombre locale dans la direction commune de l’éclairage."""
    sigma = max(.35, (.5 + 1.25 * piece["lift"]) * scale)
    radius = math.ceil(3 * sigma)
    shadow = warp_patch(fragment[:, :, 3], piece_transform(piece, fx, fy, shadow=True),
                        origin, canvas.shape[1], lo, hi, padding=radius+2)
    if shadow is None:
        return
    (x0, y0, x1, y1), alpha = shadow
    alpha = cv2.GaussianBlur(alpha, (2*radius+1, 2*radius+1), sigma,
                             borderType=cv2.BORDER_CONSTANT)
    opacity = .36 * piece["lift"] * (1-piece["fade"])
    factor = 1 - alpha.astype(np.float32) * (opacity / 65535)
    region = canvas[y0:y1, x0:x1]
    channels = list(cv2.split(region))
    for channel in channels[:3]:
        cv2.multiply(channel, factor, dst=channel, dtype=cv2.CV_16U)
    region[:] = cv2.merge(channels)


def compose_fragments(image: np.ndarray, pieces: list[dict], fx: float, fy: float,
                      scale: float, lo: int, hi: int) -> np.ndarray:
    """Retire les morceaux du support puis repose leur matière déplacée."""
    canvas = premultiply(image)
    if not pieces:
        return canvas
    original = canvas.copy()
    width = canvas.shape[1]
    for piece in pieces:
        if piece["cut"] < 1 or piece["lift"] <= 0:
            continue
        source = piece_source(piece, fx, fy, width, lo, hi)
        if source is None:
            continue
        (x0, y0, x1, y1), mask = source
        region = canvas[y0-lo:y1-lo, x0:x1]
        keep = cv2.bitwise_not(mask)
        cv2.multiply(region, cv2.merge((keep, keep, keep, keep)), scale=1/255,
                     dst=region, dtype=cv2.CV_16U)
        if piece["fade"] >= 1:
            continue
        fragment = cv2.multiply(original[y0-lo:y1-lo, x0:x1],
                               cv2.merge((mask, mask, mask, mask)), scale=1/255, dtype=cv2.CV_16U)
        cast_shadow(canvas, fragment, piece, (x0, y0), fx, fy, scale, lo, hi)
        transformed = warp_patch(fragment, piece_transform(piece, fx, fy), (x0, y0), width, lo, hi)
        if transformed is None:
            continue
        (dx0, dy0, dx1, dy1), front = transformed
        front = cv2.multiply(front, (1-piece["fade"],) * 4)
        back = canvas[dy0:dy1, dx0:dx1]
        remaining = cv2.bitwise_not(front[:, :, 3])
        cv2.multiply(back, cv2.merge((remaining, remaining, remaining, remaining)),
                     scale=1/65535, dst=back)
        cv2.add(back, front, dst=back)
    return canvas


def geometry_margin(pieces: list[dict], fx: float, scale: float) -> int:
    """Borne la rotation, la translation et l’ombre des fragments."""
    margin = 0.
    for piece in pieces:
        if piece["cut"] < 1 or piece["lift"] <= 0 or piece["fade"] >= 1:
            continue
        x, y = piece["origin"]
        height, width = piece["mask"].shape
        corners = np.array([[x,y], [x+width,y], [x,y+height], [x+width,y+height]])
        span = float(np.linalg.norm(corners-piece["pivot"],axis=1).max())
        rotation = 2 * span * np.sin(np.deg2rad(abs(piece["angle"])) / 2)
        margin = max(margin, float(np.linalg.norm(piece["translation"])) + rotation)
    return math.ceil(margin * fx + 8 * scale + 4)
