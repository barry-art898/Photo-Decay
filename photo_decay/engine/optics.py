"""Diffusion de lumière, défocalisation et netteté en lumière linéaire."""
from __future__ import annotations

import math

import cv2
import numpy as np

from .adjustments import Drift

_LEVELS = np.arange(256, dtype=np.float32) / 255
_TO_LINEAR = np.where(_LEVELS <= .04045, _LEVELS / 12.92,
                      ((_LEVELS + .055) / 1.055) ** 2.4).astype(np.float32)
_TO_LINEAR_16 = np.rint(_TO_LINEAR * 65535).astype(np.uint16)
_LINEAR_LEVELS = np.linspace(0, 1, 65536, dtype=np.float32)
_TO_SRGB = np.rint(255 * np.where(
    _LINEAR_LEVELS <= .0031308, 12.92 * _LINEAR_LEVELS,
    1.055 * _LINEAR_LEVELS ** (1 / 2.4) - .055,
)).astype(np.uint8)


class OpticalDrift(Drift):
    """Les propriétés optiques évoluent indépendamment des palettes."""

    name = "optics"
    first_change = .55
    interval = (1.8, 4.8)
    response = (.45, 1.35)
    # Défocalisation, diffusion des hautes lumières, puis netteté.
    looks = ((.08, .34, .64), (.74, .48, .03), (.27, .76, .17),
             (.04, .18, .83), (.92, .25, .0), (.18, .57, .39))


def filter_sigmas(values: np.ndarray, scale: float) -> tuple[float, float, float]:
    """Exprime les rayons dans le repère du papier, à chaque résolution."""
    focus, glow, sharpness = values
    focus_sigma = (.38 + 3.2 * float(focus)) * scale if focus > .01 else 0.
    glow_sigma = (3 + 7 * float(glow)) * scale if glow > .01 else 0.
    detail_sigma = .8 * scale if sharpness > .01 else 0.
    return focus_sigma, glow_sigma, detail_sigma


def filter_support(values: np.ndarray, scale: float) -> int:
    """Marge cumulée des convolutions successives pour les exports par bandes."""
    return sum(math.ceil(3 * sigma) + (20 if sigma >= 5 else 8 if sigma >= 2 else 0)
               for sigma in filter_sigmas(values, scale))


def gaussian(image: np.ndarray, sigma: float) -> np.ndarray:
    """Utilise un support fini identique en aperçu et dans les exports."""
    levels = 2 if sigma >= 5 else 1 if sigma >= 2 else 0
    sizes = []
    reduced = image
    for _ in range(levels):
        if min(reduced.shape[:2]) < 4:
            break
        sizes.append(reduced.shape[1::-1])
        reduced = cv2.pyrDown(reduced)
    # Soustraire la diffusion des étapes de réduction et de reconstruction.
    pyramid_variance = 2 * (4 ** len(sizes) - 1) / 3
    reduced_sigma = math.sqrt(max(.05, sigma * sigma - pyramid_variance)) / (2 ** len(sizes))
    radius = math.ceil(3 * reduced_sigma)
    blurred = cv2.GaussianBlur(reduced, (2 * radius + 1, 2 * radius + 1), reduced_sigma,
                              borderType=cv2.BORDER_REFLECT_101)
    for size in reversed(sizes):
        blurred = cv2.pyrUp(blurred, dstsize=size)
    return blurred


def normalized_blur(image: np.ndarray, alpha: np.ndarray | None, sigma: float) -> np.ndarray:
    """Convolue des couleurs prémultipliées et ignore les pixels invisibles."""
    if alpha is None:
        return gaussian(image, sigma)
    coverage = gaussian(alpha, sigma)
    weighted = cv2.multiply(image, cv2.merge((alpha, alpha, alpha)), scale=1 / 65535)
    weighted = gaussian(weighted, sigma)
    safe_coverage = cv2.max(coverage, 1)
    return cv2.divide(weighted, cv2.merge((safe_coverage, safe_coverage, safe_coverage)), scale=65535)


def sharpen_details(image: np.ndarray, alpha: np.ndarray | None,
                    sigma: float, amount: float) -> np.ndarray:
    """Accentue les détails sans dépasser l’enveloppe locale de luminance."""
    luma = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    if alpha is None:
        softened = gaussian(luma, sigma)
    else:
        weighted = cv2.multiply(luma, alpha, scale=1 / 65535, dtype=cv2.CV_16U)
        blurred = gaussian(weighted, sigma)
        softened = cv2.divide(blurred, cv2.max(gaussian(alpha, sigma), 1),
                              scale=65535, dtype=cv2.CV_8U)
    detail = cv2.subtract(luma, softened, dtype=cv2.CV_16S)
    # La table signée atténue le bruit et borne le renforcement à huit niveaux.
    signed = np.arange(-255, 256, dtype=np.float32)
    enhancement = np.sign(signed) * np.minimum(np.maximum(np.abs(signed) - 1, 0), 8)
    enhancement = np.rint(enhancement * (.8 * amount)).astype(np.int16)
    boost = enhancement[detail + 255]
    kernel = np.ones((3, 3), np.uint8)
    lower = cv2.erode(luma, kernel)
    upper = cv2.dilate(luma, kernel)
    proposed = cv2.add(luma, boost, dtype=cv2.CV_8U)
    proposed = cv2.max(cv2.min(proposed, upper), lower)
    boost = cv2.subtract(proposed, luma, dtype=cv2.CV_16S)
    channels = cv2.split(image)
    minimum = cv2.min(cv2.min(channels[0], channels[1]), channels[2])
    maximum = cv2.max(cv2.max(channels[0], channels[1]), channels[2])
    boost = cv2.max(cv2.min(boost, cv2.bitwise_not(maximum).astype(np.int16)),
                    -minimum.astype(np.int16))
    return cv2.add(image, cv2.merge((boost, boost, boost)), dtype=cv2.CV_8U)


def apply_optics(image: np.ndarray, alpha: np.ndarray,
                 values: np.ndarray, scale: float) -> np.ndarray:
    """Garde la silhouette alpha et diffuse uniquement la lumière de l’image."""
    focus, glow, sharpness = map(float, values)
    focus_sigma, glow_sigma, detail_sigma = filter_sigmas(values, scale)
    if not any((focus_sigma, glow_sigma, detail_sigma)):
        return image
    opaque = cv2.countNonZero(alpha) == alpha.size
    coverage = None if opaque else cv2.multiply(alpha, 257, dtype=cv2.CV_16U)
    linear = cv2.LUT(image, _TO_LINEAR_16)
    if focus_sigma:
        blurred = normalized_blur(linear, coverage, focus_sigma)
        linear = cv2.addWeighted(linear, 1 - focus, blurred, focus, 0)
    if glow_sigma:
        luma = cv2.cvtColor(linear, cv2.COLOR_BGR2GRAY)
        highlights = cv2.subtract(luma, 24903)
        highlights = cv2.multiply(highlights, highlights, scale=65535 / 40632 ** 2)
        emission = cv2.multiply(linear, cv2.merge((highlights, highlights, highlights)), scale=1 / 65535)
        emission = normalized_blur(emission, coverage, glow_sigma)
        # Le mélange se rapproche doucement du blanc dans les hautes lumières.
        headroom = cv2.bitwise_not(linear)
        emission = cv2.multiply(emission, headroom, scale=.70 * glow / 65535)
        cv2.add(linear, emission, dst=linear)
    result = _TO_SRGB[linear]
    if detail_sigma:
        result = sharpen_details(result, coverage, detail_sigma, sharpness)
    return result
