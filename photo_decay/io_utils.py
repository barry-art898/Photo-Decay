"""Lecture et écriture OpenCV compatibles avec les chemins Unicode."""
from __future__ import annotations

from pathlib import Path
from tempfile import NamedTemporaryFile, mkdtemp
from collections.abc import Iterable
import shutil

import cv2
import numpy as np

from . import strings_fr as text

MAX_PIXELS = 64_000_000
MAX_SIDE = 32766


def load_image(path: Path) -> np.ndarray:
    orientation = 1
    try:
        if path.stat().st_size > MAX_PIXELS*8:
            raise ValueError(text.TOO_LARGE)
        # Lire les dimensions sans décoder l’image complète quand le format le permet.
        from PIL import Image
        try:
            with Image.open(path) as header:
                w,h = header.size
                if w*h > MAX_PIXELS or max(w,h) > MAX_SIDE:
                    raise ValueError(text.TOO_LARGE)
                try:
                    orientation = int(header.getexif().get(274, 1))
                except (OSError, ValueError, TypeError):
                    orientation = 1
        except Image.DecompressionBombError as error:
            raise ValueError(text.TOO_LARGE) from error
        except OSError:
            pass
        source = cv2.imdecode(np.fromfile(path,dtype=np.uint8),cv2.IMREAD_UNCHANGED)
        if source is None:
            raise ValueError(text.READ_ERROR)
        h,w = source.shape[:2]
        if w*h > MAX_PIXELS or max(w,h)>MAX_SIDE:
            raise ValueError(text.TOO_LARGE)
        if orientation == 2:
            source = cv2.flip(source, 1)
        elif orientation == 3:
            source = cv2.rotate(source, cv2.ROTATE_180)
        elif orientation == 4:
            source = cv2.flip(source, 0)
        elif orientation == 5:
            source = cv2.transpose(source)
        elif orientation == 6:
            source = cv2.rotate(source, cv2.ROTATE_90_CLOCKWISE)
        elif orientation == 7:
            source = cv2.flip(cv2.transpose(source), -1)
        elif orientation == 8:
            source = cv2.rotate(source, cv2.ROTATE_90_COUNTERCLOCKWISE)
        if source.dtype == np.uint16:
            source = cv2.convertScaleAbs(source,alpha=1/257)
        elif source.dtype != np.uint8:
            source = np.rint(np.clip(np.nan_to_num(source),0,1)*255).astype(np.uint8)
        if source.ndim == 2:
            return cv2.cvtColor(source,cv2.COLOR_GRAY2BGRA)
        if source.shape[2] == 3:
            return cv2.cvtColor(source,cv2.COLOR_BGR2BGRA)
        if source.shape[2] == 4:
            return source
        if source.shape[2] == 2:
            gray, alpha = cv2.split(source)
            return cv2.merge((gray, gray, gray, alpha))
    except (OSError,cv2.error) as error:
        raise ValueError(text.READ_ERROR) from error
    except MemoryError as error:
        raise ValueError(text.MEMORY_ERROR) from error
    raise ValueError(text.READ_ERROR)


def write_image(path: Path, image: np.ndarray) -> None:
    temp = None
    try:
        extension = path.suffix.lower()
        if extension not in (".png", ".jpg", ".jpeg"):
            raise OSError()
        if extension in (".jpg",".jpeg"):
            b,g,r,a = cv2.split(image)
            background = cv2.multiply(cv2.bitwise_not(a),24.,scale=1/255)
            image = cv2.merge(tuple(cv2.add(cv2.multiply(c,a,scale=1/255),background) for c in (b,g,r)))
            options = [cv2.IMWRITE_JPEG_QUALITY,94]
        else:
            extension = ".png"
            options = [cv2.IMWRITE_PNG_COMPRESSION,3]
        ok, encoded = cv2.imencode(extension,image,options)
        if not ok:
            raise OSError()
        with NamedTemporaryFile(dir=path.parent,suffix=".tmp",delete=False) as stream:
            temp = Path(stream.name)
        encoded.tofile(temp)
        temp.replace(path)
    except (OSError,cv2.error,MemoryError) as error:
        raise ValueError(text.WRITE_ERROR.format(path=path)) from error
    finally:
        if temp is not None:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass


def export_images(paths: list[Path], images: Iterable[np.ndarray]) -> None:
    """Prépare tous les fichiers avant de remplacer les éventuelles étapes existantes."""
    if not paths or len(set(paths)) != len(paths) or any(path.parent != paths[0].parent for path in paths):
        raise ValueError(text.INVALID_DIR)
    folder = paths[0].parent
    staging = Path(mkdtemp(prefix=".photo-decay-", dir=folder))
    cleanup = True
    try:
        iterator = iter(images)
        for index, path in enumerate(paths):
            write_image(staging / f"{index}{path.suffix}", next(iterator))
        backups = []
        installed = []
        try:
            for index, path in enumerate(paths):
                if path.exists():
                    backup = staging / f"{index}.precedent"
                    path.replace(backup)
                    backups.append((path, backup))
                (staging / f"{index}{path.suffix}").replace(path)
                installed.append(path)
        except OSError as error:
            rollback_failed = False
            for path in reversed(installed):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    rollback_failed = True
            for path, backup in reversed(backups):
                try:
                    backup.replace(path)
                except OSError:
                    rollback_failed = True
            if rollback_failed:
                cleanup = False
                raise ValueError(text.EXPORT_RECOVERY.format(path=staging)) from error
            raise ValueError(text.WRITE_ERROR.format(path=folder)) from error
    finally:
        if cleanup and staging.resolve().parent == folder.resolve():
            shutil.rmtree(staging)
