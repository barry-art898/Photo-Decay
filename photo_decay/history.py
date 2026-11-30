"""Historique circulaire ; instantanés sans perte sur disque temporaire."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import pickle
from tempfile import TemporaryDirectory
import zlib

import numpy as np

from .engine.decay_engine import DecayEngine


@dataclass(frozen=True)
class Entry:
    path: Path
    elapsed: float
    revision: int


class History:
    capacity = 20

    def __init__(self) -> None:
        self.directory = TemporaryDirectory(prefix="photo-decay-")
        self.entries: list[Entry] = []
        self.index = -1
        self.serial = 0

    def clear(self) -> None:
        for entry in self.entries:
            entry.path.unlink(missing_ok=True)
        self.entries.clear()
        self.index = -1

    def close(self) -> None:
        self.directory.cleanup()

    def truncate(self) -> None:
        for entry in self.entries[self.index+1:]:
            entry.path.unlink(missing_ok=True)
        del self.entries[self.index+1:]

    def push(self, engine: DecayEngine, revision: int) -> None:
        if self.index >= 0 and self.entries[self.index].revision == revision:
            return
        self.serial += 1
        path = Path(self.directory.name)/str(self.serial)
        compressor = zlib.compressobj(level=1)
        try:
            with path.open("wb") as stream:
                class Sink:
                    def write(self, data: bytes) -> int:
                        if isinstance(data, pickle.PickleBuffer):
                            data = data.raw()
                        stream.write(compressor.compress(data))
                        return len(data)
                pickle.dump(engine.snapshot(),Sink(),protocol=5)
                stream.write(compressor.flush())
        except Exception:
            path.unlink(missing_ok=True)
            raise
        self.truncate()
        self.entries.append(Entry(path,engine.elapsed,revision))
        if len(self.entries)>self.capacity:
            # L’étape originale reste disponible ; les autres places sont circulaires.
            self.entries.pop(1).path.unlink(missing_ok=True)
        self.index = len(self.entries)-1

    @staticmethod
    def read(entry: Entry) -> tuple:
        # Seuls les fichiers temporaires créés par cette instance sont lus.
        return pickle.loads(zlib.decompress(entry.path.read_bytes()))

    def move(self, delta: int, engine: DecayEngine) -> int:
        target = self.index + delta
        if 0 <= target < len(self.entries):
            engine.restore(self.read(self.entries[target]))
            self.index = target
        return self.entries[self.index].revision

    def spaced(self, count: int) -> list[Entry]:
        entries = self.entries[:self.index+1]
        if not 2 <= count <= len(entries):
            raise ValueError(count)
        times = np.array([entry.elapsed for entry in entries])
        indices = [0]
        for i, t in enumerate(np.linspace(times[0],times[-1],count)[1:-1],1):
            lo,hi = indices[-1]+1,len(times)-(count-i)+1
            indices.append(lo+int(np.argmin(np.abs(times[lo:hi]-t))))
        return [entries[i] for i in (*indices,len(times)-1)]
