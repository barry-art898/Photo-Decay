"""Étalonnage flottant avec courbe photographique et compression du gamut."""
from __future__ import annotations

import cv2
import numpy as np

LUT_SIZE = 33
_POSITIONS = np.arange(256, dtype=np.float32) * ((LUT_SIZE - 1) / 255)
_LOWER_RED = np.minimum(np.floor(_POSITIONS), LUT_SIZE - 2)
_RED_ROWS = _LOWER_RED * LUT_SIZE
_RED_BLEND = _POSITIONS - _LOWER_RED


def tone_curve(light: np.ndarray, count: int = 256) -> np.ndarray:
    """Renforce les tons moyens sans écrêter les extrémités de la courbe."""
    levels = np.linspace(0, 1, count, dtype=np.float32)
    contrast = 1 + float(light[1]) * (.6 if light[1] >= 0 else .4)
    exposure = 2 ** (-1.25 * float(light[0]))
    numerator = levels ** contrast
    curve = numerator / (numerator + (1 - levels) ** contrast * exposure)
    # La correction des ombres s’annule au noir et au blanc.
    curve += float(light[2]) * .28 * curve * (1 - curve) ** 2
    return curve.astype(np.float32)


def compress_chroma(image: np.ndarray, luminance: np.ndarray) -> np.ndarray:
    """Rapproche les couleurs hors gamut du gris en conservant leur direction."""
    channels = cv2.split(image)
    lower = cv2.min(cv2.min(channels[0], channels[1]), channels[2])
    upper = cv2.max(cv2.max(channels[0], channels[1]), channels[2])
    limit_dark = luminance / np.maximum(luminance - lower, 1e-6)
    limit_light = (1 - luminance) / np.maximum(upper - luminance, 1e-6)
    limit = np.minimum(limit_dark, limit_light)
    # Compression progressive dès les couleurs proches de la frontière.
    distance = 1 / np.maximum(limit, 1e-6)
    excess = np.maximum(distance - .78, 0)
    compressed = .78 + .22 * excess / (.22 + excess)
    factor = np.ones_like(distance)
    np.divide(compressed, distance, out=factor, where=distance > .78)
    for channel in channels:
        channel -= luminance
        channel *= factor
        channel += luminance
    return cv2.merge(channels)


def build_color_lut(light: np.ndarray, color: np.ndarray) -> np.ndarray:
    """Calcule l’étalonnage sur une grille RGB régulière en virgule flottante."""
    curve = tone_curve(light, LUT_SIZE)
    # Les tranches rouges contiennent chacune un plan bleu/vert.
    red, blue, green = np.meshgrid(curve, curve, curve, indexing="ij")
    graded = np.stack((blue, green, red), axis=-1).reshape(-1, LUT_SIZE, 3)
    # Une rotation autour de l’axe des gris conserve les tons neutres.
    angle = float(color[1]) * np.deg2rad(28)
    cosine, sine = np.cos(angle), np.sin(angle)
    axis = np.ones(3, dtype=np.float32) / np.sqrt(3)
    skew = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]],
                     [-axis[1], axis[0], 0]], dtype=np.float32)
    rotation = cosine * np.eye(3) + (1 - cosine) * np.outer(axis, axis) + sine * skew
    graded = cv2.transform(graded, rotation.astype(np.float32))
    luminance = cv2.cvtColor(graded, cv2.COLOR_BGR2GRAY)
    shadows = (1 - luminance) ** 2
    highlights = luminance ** 2
    split_tone = .20 * (float(color[4]) * shadows + float(color[5]) * highlights)
    warmth = .15 * float(color[2])
    tint = .13 * float(color[3])
    channels = cv2.split(graded)
    for channel, temperature, green in zip(channels, (-1, 0, 1), (-.5, 1, -.5)):
        # Les noirs et blancs restent stables pendant les virages de couleur.
        bounded = np.clip(channel, 0, 1)
        envelope = 4 * bounded * (1 - bounded)
        channel += (temperature * (warmth + split_tone) + green * tint) * envelope
    graded = cv2.merge(channels)
    luminance = np.clip(cv2.cvtColor(graded, cv2.COLOR_BGR2GRAY), 0, 1)
    saturation = float(1 + .7 * color[0])
    for channel in channels:
        channel -= luminance
        channel *= saturation
        channel += luminance
    graded = compress_chroma(cv2.merge(channels), luminance)
    return np.clip(graded, 0, 1)


def grade_image(image: np.ndarray, light: np.ndarray, color: np.ndarray) -> np.ndarray:
    """Applique une table 3D interpolée sans calcul flottant lourd par pixel."""
    if not np.any(light) and not np.any(color[:6]):
        return image.copy()
    table = build_color_lut(light, color)
    blue, green, red = cv2.split(image)
    map_x = cv2.LUT(green, _POSITIONS)
    map_y = cv2.add(cv2.LUT(blue, _POSITIONS), cv2.LUT(red, _RED_ROWS))
    blend = cv2.LUT(red, _RED_BLEND)
    # Deux interpolations bilinéaires puis une interpolation entre les rouges.
    lower = cv2.remap(table, map_x, map_y, cv2.INTER_LINEAR,
                      borderMode=cv2.BORDER_REPLICATE)
    upper = cv2.remap(table, map_x, map_y + LUT_SIZE, cv2.INTER_LINEAR,
                      borderMode=cv2.BORDER_REPLICATE)
    cv2.subtract(upper, lower, dst=upper)
    cv2.multiply(upper, cv2.merge((blend, blend, blend)), dst=upper)
    cv2.add(upper, lower, dst=upper)
    return cv2.convertScaleAbs(upper, alpha=255)
