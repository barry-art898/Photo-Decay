"""Thread propriétaire du moteur, de l’historique et des opérations sur fichiers."""
from __future__ import annotations

from collections import deque
from pathlib import Path
from time import perf_counter

import cv2
from PyQt6.QtCore import QObject, QTimer, Qt, pyqtSignal, pyqtSlot

from .. import strings_fr as text
from ..engine.decay_engine import DecayEngine
from ..history import History
from ..io_utils import export_images, load_image, write_image


class Worker(QObject):
    frame = pyqtSignal(object, object)
    changed = pyqtSignal(object)
    error = pyqtSignal(str)
    finished = pyqtSignal(str, bool)

    def __init__(self, seed: int) -> None:
        super().__init__()
        self.engine: DecayEngine | None = None
        self.history: History | None = None
        self.timer = None
        self.running = False
        self.last = 0.
        self.last_snapshot = 0.
        self.interval = 5
        self.power = 46
        self.active = set(text.EFFECTS)
        self.seed = seed
        self.path: Path | None = None
        self.serial = self.revision = self.saved = 0
        self.times: deque[float] = deque(maxlen=30)
        self.render_costs: deque[float] = deque(maxlen=90)

    def info(self) -> dict:
        entries = self.history.entries if self.history else []
        e = self.engine
        span = self.times[-1]-self.times[0] if len(self.times)>1 else 0
        return dict(running=self.running,path=self.path,elapsed=e.elapsed if e else 0,
                    size=e.original.shape[:2] if e else None,seed=self.seed,
                    fps=(len(self.times)-1)/span if self.running and span else 0,
                    index=self.history.index if self.history else -1,count=len(entries),
                    dirty=self.revision not in (self.saved,0),has_effect=bool(self.active))

    def publish(self) -> None:
        self.changed.emit(self.info())

    def show_frame(self) -> None:
        self.frame.emit(self.engine.current,self.info())

    @pyqtSlot()
    def setup(self) -> None:
        cv2.setNumThreads(4)
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.tick)

    @pyqtSlot()
    def tick(self) -> None:
        try:
            if not self.running:
                return
            now = perf_counter()
            changed = self.engine.advance(now-self.last,self.power,self.active)
            self.last = now
            if changed:
                self.serial += 1
                self.revision = self.serial
                self.engine.current = self.engine.render(screen=True)
                self.adapt_preview(perf_counter() - now)
                self.times.append(perf_counter())
                if self.engine.elapsed-self.last_snapshot >= self.interval - 1e-8:
                    self.checkpoint()
                self.show_frame()
        except Exception:
            self.running = False
            self.timer.stop()
            self.publish()
            self.error.emit(text.SIM_ERROR)

    def adapt_preview(self, duration: float) -> None:
        """Garde le détail maximal compatible avec une animation fluide."""
        self.render_costs.append(duration)
        count = len(self.render_costs)
        average = sum(self.render_costs) / count
        side = self.engine.preview_limit
        if count >= 8 and average > .042 and side > 560:
            self.engine.set_preview_limit(side - 80)
            self.render_costs.clear()
        elif count == 90 and average < .019 and side < 880:
            self.engine.set_preview_limit(side + 80)
            self.render_costs.clear()

    def checkpoint(self) -> None:
        self.history.push(self.engine,self.revision)
        self.last_snapshot = self.engine.elapsed

    def stop(self) -> None:
        if self.running:
            self.tick()
            self.running = False
            self.timer.stop()
            self.engine.current = self.engine.render()
            self.checkpoint()
            self.show_frame()

    def new_history(self, engine: DecayEngine) -> None:
        history = History()
        try:
            history.push(engine,0)
        except Exception:
            history.close()
            raise
        if self.history:
            self.history.close()
        self.engine,self.history = engine,history
        self.serial = self.revision = self.saved = 0
        self.last_snapshot = 0.
        self.render_costs.clear()

    @pyqtSlot(str, object)
    def dispatch(self, action: str, payload: object) -> None:
        ok = False
        try:
            if action == "settings":
                if self.running:
                    self.tick()
                self.power,active,self.interval = payload
                self.active = set(active)
                self.times.clear()
                self.publish()
            elif action == "load":
                self.stop()
                path,seed = payload
                self.new_history(DecayEngine(load_image(path),seed))
                self.path,self.seed = path,seed
                self.show_frame()
            elif action == "start":
                if self.engine and self.active and not self.running:
                    self.history.truncate()
                    self.running = True
                    self.times.clear()
                    self.last_snapshot = self.engine.elapsed
                    self.last = perf_counter()
                    self.timer.start()
                self.publish()
            elif action == "stop":
                self.stop()
            elif action == "seed":
                if self.engine:
                    self.stop()
                    self.new_history(DecayEngine(self.engine.original,payload))
                self.seed = payload
                if self.engine:
                    self.show_frame()
                else:
                    self.publish()
            elif action == "move":
                self.stop()
                self.revision = self.history.move(payload,self.engine)
                self.last_snapshot = self.engine.elapsed
                self.engine.current = self.engine.render()
                self.show_frame()
            elif action == "save":
                self.stop()
                path,full = payload
                write_image(path,self.engine.render(full))
                self.saved = self.revision
                self.publish()
            elif action == "export":
                self.stop()
                paths,full = payload
                previous = self.engine.snapshot()
                try:
                    entries = self.history.spaced(len(paths))
                    def frames():
                        for entry in entries:
                            self.engine.restore(self.history.read(entry))
                            yield self.engine.render(full)
                    export_images(paths, frames())
                finally:
                    self.engine.restore(previous)
            elif action == "shutdown":
                try:
                    self.stop()
                finally:
                    self.running = False
                    self.timer.stop()
                    if self.history:
                        self.history.close()
            ok = True
        except Exception as error:
            if isinstance(error,MemoryError):
                message = text.MEMORY_ERROR
            elif isinstance(error,ValueError) and str(error) in (
                    text.READ_ERROR,text.TOO_LARGE,text.INVALID_DIR,text.MEMORY_ERROR):
                message = str(error)
            elif isinstance(error,ValueError) and str(error).startswith(text.WRITE_ERROR.split("{")[0]):
                message = str(error)
            elif isinstance(error,ValueError) and str(error).startswith(text.EXPORT_RECOVERY.split("{")[0]):
                message = str(error)
            elif action == "load":
                message = text.READ_ERROR
            elif action == "export" and isinstance(error,OSError):
                message = text.WRITE_ERROR.format(path=payload[0][0].parent)
            else:
                message = text.SIM_ERROR
            self.error.emit(message)
            self.publish()
        finally:
            if action != "settings":
                self.finished.emit(action,ok)
