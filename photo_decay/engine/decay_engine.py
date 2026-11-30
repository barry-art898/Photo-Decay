"""Simulation à pas fixe et composition depuis l’original intact."""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from .adjustments import ColorDrift, LightDrift
from .cracks import Cracks
from .displacement import Displacement
from .fading import Fading
from .holes import Holes
from .grading import grade_image
from .material import compose_fragments, geometry_margin, premultiply, resize_bgra, sample_layer, unpremultiply
from .optics import OpticalDrift, apply_optics, filter_support
from .scratches import Scratches
from .tears import Tears
from .utils import cloud

MASKS = ("crack", "crack_rim", "fade", "missing", "fiber", "tear_shadow", "scratch",
         "scratch_shadow", "scratch_rim", "dust", "abrasion", "holes")
FIELDS = ("dx", "dy")
STEP_TIME = 1/60
EFFECT_WEIGHTS = {"light": 1.85, "color": 1.95, "cracks": .62, "fade": .78,
                  "tears": .47, "shift": .39, "wear": .86, "holes": .54, "optics": 1.3}


@dataclass
class State:
    shape: tuple[int, int]
    scale: float
    layers: dict[str, np.ndarray]
    effects: dict[str, dict]
    ticks: int = 0
    remainder: float = 0.


class DecayEngine:
    def __init__(self, original: np.ndarray, seed: int) -> None:
        self.original = original.copy()
        self.original.flags.writeable = False
        h,w = original.shape[:2]
        factor = min(1., 2048/max(h,w))
        self.preview = self.original if factor == 1 else resize_bgra(
            original, (max(1,round(w*factor)),max(1,round(h*factor))))
        self.preview.flags.writeable = False
        self.set_preview_limit(880)
        self.shape = self.preview.shape[:2]
        self.new_seed(seed)

    def set_preview_limit(self, side: int) -> None:
        """Ajuste uniquement l’affichage animé au temps de calcul disponible."""
        self.preview_limit = side
        height, width = self.preview.shape[:2]
        factor = min(1., side / max(height, width))
        self.screen = self.preview if factor == 1 else resize_bgra(
            self.preview, (max(1, round(width * factor)), max(1, round(height * factor))))

    def new_seed(self, seed: int) -> None:
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.effects = tuple(cls() for cls in
                             (LightDrift, ColorDrift, OpticalDrift, Cracks, Fading, Tears,
                              Displacement, Scratches, Holes))
        h,w = self.shape
        small = (max(1,round(h/5)), max(1,round(w/5)))
        layers = {name: np.zeros(self.shape,np.float32 if name.startswith("crack") else np.uint8)
                  for name in MASKS}
        layers.update({name: np.zeros(small,np.float32) for name in FIELDS})
        data = {effect.name: effect.reset(self.shape,self.rng) for effect in self.effects}
        self.state = State(self.shape,max(.12,max(h,w)/1150),layers,data)
        grain_rng = np.random.default_rng(seed ^ 0x7E492DB3)
        grain = grain_rng.normal(0,1.6,self.shape).astype(np.float32)
        self.grain = cv2.GaussianBlur(grain,(3,3),.54) + (cloud(self.shape,grain_rng,35)-.5)*1.1
        self.grain_light = np.rint(np.maximum(self.grain,0)*16).astype(np.uint8)
        self.grain_dark = np.rint(np.maximum(-self.grain,0)*16).astype(np.uint8)
        del self.grain
        self.current = self.preview.copy()

    @property
    def elapsed(self) -> float:
        return self.state.ticks * STEP_TIME + self.state.remainder

    def advance(self, dt: float, strength: int, active: set[str]) -> bool:
        if not active or dt <= 0:
            return False
        self.state.remainder += dt
        count = int((self.state.remainder + 1e-12)/STEP_TIME)
        self.state.remainder = max(0.,self.state.remainder-count*STEP_TIME)
        for _ in range(count):
            t = self.state.ticks * STEP_TIME
            power = (strength/100)**1.24
            power *= .49 + .76*(-np.expm1(-t/27))
            for effect in self.effects:
                control = "color" if effect.name == "optics" else effect.name
                if control in active:
                    effect_power = min(1.25, power * EFFECT_WEIGHTS[effect.name])
                    effect.step(self.state, STEP_TIME, float(effect_power), self.rng)
            self.state.ticks += 1
        return bool(count)

    def snapshot(self) -> tuple[State, dict, np.ndarray]:
        return self.state, self.rng.bit_generator.state, self.current

    def restore(self, snapshot: tuple[State, dict, np.ndarray]) -> None:
        self.state, rng, self.current = snapshot
        self.rng.bit_generator.state = rng

    def render(self, full: bool = False, *, screen: bool = False) -> np.ndarray:
        source = self.original if full else self.screen if screen else self.preview
        if self.state.ticks == 0:
            return source.copy()
        h,w = source.shape[:2]
        # Les grandes sorties sont calculées par bandes avec marge de convolution.
        if full and h*w > 5_000_000:
            dest = np.empty_like(source)
            band = max(24,1_500_000//w)
            for y in range(0,h,band):
                end = min(h,y+band)
                dest[y:end] = self._compose(source,y,end)
            return dest
        return self._compose(source,0,h)

    def _compose(self, source: np.ndarray, lo: int, hi: int) -> np.ndarray:
        """Déplace ensemble le papier, les couleurs, les dégâts et leur alpha."""
        height, width = source.shape[:2]
        fx, fy = width / self.shape[1], height / self.shape[0]
        scale = self.state.scale * fx
        pieces = [piece for piece in self.state.effects["tears"]["pieces"]
                  if piece["cut"] >= 1 and piece["lift"] > 0]
        dx, dy = self.state.layers["dx"], self.state.layers["dy"]
        displaced = bool(np.any(dx) or np.any(dy))
        margin = filter_support(self.state.effects["optics"]["value"], scale)
        margin += int(np.ceil(5 * scale)) + 4
        if displaced:
            margin += int(np.ceil(float(np.abs(dy).max()) * fy))
        if pieces:
            margin += geometry_margin(pieces, fx, scale)
        start = max(0, (lo-margin) // 4 * 4)
        stop = min(height, (hi+margin+3) // 4 * 4)
        material = self._material(source, start, stop)
        if not pieces and not displaced:
            return material[lo-start:hi-start].copy()
        packed = compose_fragments(material, pieces, fx, fy, scale, start, stop) if pieces else premultiply(material)
        if displaced:
            map_x = sample_layer(dx, (width, height), lo, hi) * fx
            map_y = sample_layer(dy, (width, height), lo, hi) * fy
            map_x += np.arange(width, dtype=np.float32)
            map_y += np.arange(lo-start, hi-start, dtype=np.float32)[:, None]
            packed = cv2.remap(packed, map_x, map_y, cv2.INTER_LINEAR,
                               borderMode=cv2.BORDER_CONSTANT, borderValue=0)
        else:
            packed = packed[lo-start:hi-start]
        return unpremultiply(packed)

    def _material(self, source: np.ndarray, lo: int, hi: int) -> np.ndarray:
        """Compose la matière dans son repère avant toute transformation géométrique."""
        layers = self.state.layers
        h,w = source.shape[:2]
        fx = w / self.shape[1]
        fy = h / self.shape[0]
        window = source[lo:hi]
        def sample(arr: np.ndarray) -> np.ndarray:
            return sample_layer(arr, (w, h), lo, hi)

        light = self.state.effects["light"]["value"]
        color = self.state.effects["color"]["value"]
        b,g,r,a = cv2.split(window)

        for channel, warmth in ((b,-1),(r,1)):
            offset = float(warmth * color[1] * 1.1 * self.state.scale)
            if abs(offset) > .11:
                transform = np.array([[1,0,offset*fx],[0,1,-offset*.35*fy]],np.float32)
                if a.min() == 255:
                    channel[:] = cv2.warpAffine(channel,transform,(w,hi-lo),borderMode=cv2.BORDER_REFLECT_101)
                else:
                    weighted = cv2.multiply(channel, a, scale=1/255, dtype=cv2.CV_32F)
                    weighted = cv2.warpAffine(weighted,transform,(w,hi-lo),borderMode=cv2.BORDER_REFLECT_101)
                    coverage = cv2.warpAffine(a.astype(np.float32),transform,(w,hi-lo),
                                              borderMode=cv2.BORDER_REFLECT_101)
                    channel[:] = cv2.divide(weighted,coverage,scale=255,dtype=cv2.CV_8U)
        image = grade_image(cv2.merge((b,g,r)), light, color)
        fade = sample(layers["fade"])

        age = self.state.effects["wear"]["age"]
        channels = cv2.split(image)
        if cv2.countNonZero(fade):
            gray = cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
            keep = cv2.bitwise_not(fade)
            for ch, gain, bias in zip(channels,(.8,.83,.89),(19,34,47)):
                tint = cv2.addWeighted(gray,gain,gray,0,bias)
                mixed = cv2.multiply(ch,keep,scale=1/255)
                cv2.add(mixed,cv2.multiply(tint,fade,scale=1/255),dst=ch)

        image = apply_optics(cv2.merge(channels), a, self.state.effects["optics"]["value"],
                             self.state.scale * fx)
        channels = cv2.split(image)
        # Les ombres modulent l’encre ; l’abrasion et les fibres révèlent le papier.
        dark = cv2.convertScaleAbs(sample(layers["crack"]),alpha=196)
        bright = cv2.convertScaleAbs(sample(layers["crack_rim"]),alpha=116)
        for name, factor in (("tear_shadow",.60),("dust",.34),("scratch_shadow",.55)):
            cv2.addWeighted(dark,1,sample(layers[name]),factor,0,dst=dark)
        for name, factor in (("scratch",.85),("scratch_rim",.72),("abrasion",.51),
                             ("fiber",1.)):
            cv2.addWeighted(bright,1,sample(layers[name]),factor,0,dst=bright)
        missing = cv2.max(sample(layers["missing"]),sample(layers["holes"]))
        if cv2.countNonZero(missing):
            radius = max(1, round(self.state.scale * fx))
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2*radius+1, 2*radius+1))
            rim = cv2.subtract(cv2.dilate(missing,kernel),missing)
            cv2.addWeighted(bright,1,rim,.55,0,dst=bright)
            shadow = cv2.GaussianBlur(rim,(2*radius+1,2*radius+1),max(.3,radius*.65))
            cv2.addWeighted(dark,1,shadow,.22,0,dst=dark)
        if age > .1:
            strength = min(2.,age*.15)/16
            cv2.addWeighted(bright,1,sample(self.grain_light),strength,0,dst=bright)
            cv2.addWeighted(dark,1,sample(self.grain_dark),strength,0,dst=dark)
        if cv2.countNonZero(dark) or cv2.countNonZero(bright):
            paper = cv2.bitwise_not(bright)
            shade = cv2.bitwise_not(dark)
            for ch, tint in zip(channels,(.79,.90,.96)):
                cv2.multiply(ch,shade,scale=1/255,dst=ch)
                cv2.multiply(ch,paper,scale=1/255,dst=ch)
                cv2.addWeighted(ch,1,bright,tint,0,dst=ch)
        if cv2.countNonZero(missing):
            a = cv2.multiply(a,cv2.bitwise_not(missing),scale=1/255)
        return cv2.merge((*channels,a))
