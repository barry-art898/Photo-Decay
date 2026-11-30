"""Fenêtre principale et dialogues de l’atelier."""
from __future__ import annotations

from pathlib import Path
from secrets import randbits
import sys

from PyQt6.QtCore import QRegularExpression, QThread, QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QKeySequence, QRegularExpressionValidator, QShortcut
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QPushButton, QScrollArea, QSlider, QSpinBox, QVBoxLayout, QWidget,
)

from .. import strings_fr as text
from .image_view import ImageView
from .worker import Worker


class MainWindow(QMainWindow):
    command = pyqtSignal(str, object)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{text.TITLE} — {text.SUBTITLE}")
        self.setAcceptDrops(True)
        self.setMinimumSize(650,430)
        screen = self.screen()
        if screen is None:
            self.resize(1200,870)
        else:
            available = screen.availableGeometry()
            self.resize(max(650,min(1200,available.width()-32)),
                        max(430,min(870,available.height()-48)))
        self.data = dict(running=False,path=None,elapsed=0,size=None,seed=randbits(64),fps=0,
                         index=-1,count=0,dirty=False,has_effect=True)
        self.message = text.IDLE
        self.pending = None
        self.callback = None
        self.closing = False
        self.close_requested = False
        self.close_prompt = False
        self.confirming = False
        self.shown_path = None
        self._build()

        self.thread = QThread(self)
        self.worker = Worker(self.data["seed"])
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.setup)
        self.thread.finished.connect(self.worker.deleteLater)
        self.command.connect(self.worker.dispatch)
        self.worker.frame.connect(self.accept_frame)
        self.worker.changed.connect(self.accept_info)
        self.worker.error.connect(self.alert)
        self.worker.finished.connect(self.finished)
        self.thread.start()
        self.refresh()

    def _build(self) -> None:
        central = QWidget()
        row = QHBoxLayout(central)
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(0)
        self.view = ImageView()
        row.addWidget(self.view,1)
        self.setCentralWidget(central)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(312)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        panel = QWidget(objectName="panel")
        controls = QVBoxLayout(panel)
        controls.setContentsMargins(12,12,12,12)
        controls.setSpacing(7)
        scroll.setWidget(panel)
        row.addWidget(scroll)
        controls.addWidget(QLabel(text.TITLE,objectName="title"))
        controls.addWidget(QLabel(text.SUBTITLE,objectName="subtitle"))
        self.load_button = self.button(controls,text.LOAD,self.choose_image)
        self.start_button = self.button(controls,text.START,self.toggle)
        self.start_button.setObjectName("start")

        intensity = QHBoxLayout()
        intensity.addWidget(QLabel(text.INTENSITY),1)
        self.power_value = QLabel("46")
        intensity.addWidget(self.power_value)
        controls.addLayout(intensity)
        self.power = QSlider(Qt.Orientation.Horizontal)
        self.power.setAccessibleName(text.INTENSITY)
        self.power.setRange(1,100)
        self.power.setValue(46)
        self.power.valueChanged.connect(self.settings)
        controls.addWidget(self.power)

        effects = self.group(controls,text.EFFECTS_TITLE)
        self.effects = {}
        for key,label in text.EFFECTS.items():
            box = QCheckBox(label)
            box.setToolTip(text.EFFECT_TIPS.get(key, label))
            box.setChecked(True)
            box.toggled.connect(self.settings)
            effects.addWidget(box)
            self.effects[key] = box
        bulk = QHBoxLayout()
        self.button(bulk,text.ALL,lambda: self.select_all(True))
        self.button(bulk,text.NONE,lambda: self.select_all(False))
        effects.addLayout(bulk)

        self.save_button = self.button(controls,text.SAVE,self.choose_save)
        self.reset_button = self.button(controls,text.RESET,self.reset)
        history = self.group(controls,text.HISTORY)
        actions = QHBoxLayout()
        self.undo_button = self.button(actions,text.UNDO,lambda: self.move(-1))
        self.redo_button = self.button(actions,text.REDO,lambda: self.move(1))
        history.addLayout(actions)
        self.step_label = QLabel(objectName="step")
        history.addWidget(self.step_label)
        interval = QHBoxLayout()
        interval.addWidget(QLabel(text.INTERVAL),1)
        self.interval = QSpinBox()
        self.interval.setRange(1,60)
        self.interval.setValue(5)
        self.interval.setSuffix(text.SECONDS)
        self.interval.setAccessibleName(text.INTERVAL)
        self.interval.valueChanged.connect(self.settings)
        interval.addWidget(self.interval)
        history.addLayout(interval)

        export = self.group(controls,text.EXPORT)
        self.export_button = self.button(export,text.EXPORT_STEPS,self.prepare_export)
        self.full = QCheckBox(text.FULL)
        export.addWidget(self.full)

        seed_row = QHBoxLayout()
        seed_row.addWidget(QLabel(text.SEED))
        self.seed = QLineEdit(str(self.data["seed"]))
        self.seed.setAccessibleName(text.SEED)
        self.seed.setToolTip(text.SEED_TIP)
        self.seed.setValidator(QRegularExpressionValidator(QRegularExpression("[0-9]{1,20}"),self.seed))
        self.seed.editingFinished.connect(self.apply_seed)
        seed_row.addWidget(self.seed,1)
        controls.addLayout(seed_row)
        self.seed_button = self.button(controls,text.NEW_SEED,lambda: self.apply_seed(randbits(64)))
        background = QHBoxLayout()
        background.addWidget(QLabel(text.BACKGROUND))
        choices = QComboBox()
        choices.setAccessibleName(text.BACKGROUND)
        choices.addItems([text.CHECKER,text.DARK])
        choices.currentIndexChanged.connect(self.view.set_background)
        background.addWidget(choices,1)
        controls.addLayout(background)
        controls.addStretch(1)

        self.shortcuts = []
        bindings = [("Space",self.toggle),(QKeySequence.StandardKey.Save,self.choose_save),
                    (QKeySequence.StandardKey.Undo,lambda: self.move(-1)),
                    (QKeySequence.StandardKey.Redo,lambda: self.move(1))]
        if sys.platform == "darwin":
            bindings.append((QKeySequence.StandardKey.Quit,self.close))
        for keys,handler in bindings:
            shortcut = QShortcut(QKeySequence(keys),self)
            shortcut.activated.connect(handler)
            self.shortcuts.append(shortcut)
        self.statusBar().setSizeGripEnabled(False)

    @staticmethod
    def button(layout, label: str, handler) -> QPushButton:
        button = QPushButton(label)
        button.clicked.connect(handler)
        layout.addWidget(button)
        return button

    @staticmethod
    def group(layout: QVBoxLayout, label: str) -> QVBoxLayout:
        box = QGroupBox(label)
        inner = QVBoxLayout(box)
        inner.setContentsMargins(7,5,7,6)
        inner.setSpacing(2)
        layout.addWidget(box)
        return inner

    def submit(self, action: str, payload=None, callback=None) -> None:
        if self.pending:
            return
        self.pending,self.callback = action,callback
        self.refresh()
        self.command.emit(action,payload)

    @pyqtSlot(object)
    def accept_info(self, data: dict) -> None:
        self.data = data
        self.refresh()

    @pyqtSlot(object, object)
    def accept_frame(self, image, data: dict) -> None:
        if data["path"] != self.shown_path or self.pending == "load":
            self.view.fit(fill=True)
            self.shown_path = data["path"]
        self.view.set_image(image)
        self.accept_info(data)

    @pyqtSlot(str, bool)
    def finished(self, action: str, ok: bool) -> None:
        if action != self.pending:
            return
        callback = self.callback
        self.pending,self.callback = None,None
        if action == "shutdown":
            self.thread.quit()
            self.thread.wait()
            self.closing = True
            self.close()
            return
        if ok:
            self.message = {"load":text.LOADED,"start":text.RUNNING,"stop":text.PAUSED,
                            "seed":text.RESET_DONE,"move":text.RESTORED}.get(action,self.message)
        if action == "seed":
            self.seed.setText(str(self.data["seed"]))
        self.refresh()
        if callback:
            callback(ok)
        if self.close_requested and not self.pending:
            self.close_requested = False
            QTimer.singleShot(0,self.close)

    def refresh(self) -> None:
        data = self.data
        available,busy,running = bool(data["path"]),bool(self.pending),data["running"]
        checked = any(box.isChecked() for box in self.effects.values())
        self.start_button.setEnabled(available and not busy and (checked or running))
        if self.start_button.text() != (text.STOP if running else text.START):
            self.start_button.setText(text.STOP if running else text.START)
            self.start_button.setProperty("running",running)
            self.start_button.style().unpolish(self.start_button)
            self.start_button.style().polish(self.start_button)
        self.load_button.setEnabled(not busy)
        self.save_button.setEnabled(available and not busy)
        self.reset_button.setEnabled(available and not busy)
        self.undo_button.setEnabled(available and not busy and (running or data["index"]>0))
        self.redo_button.setEnabled(available and not busy and not running and data["index"]<data["count"]-1)
        self.export_button.setEnabled(available and not busy and (running or data["index"]>=1))
        self.seed.setEnabled(not busy and not running)
        self.seed_button.setEnabled(not busy and not running)
        self.full.setEnabled(available and max(data["size"] or (0,))>2048 and not busy)
        self.step_label.setText(text.STEP.format(current=data["index"]+1,total=data["count"]))
        size = text.SIZE.format(width=data["size"][1],height=data["size"][0]) if data["size"] else "—"
        minutes,seconds = divmod(int(data["elapsed"]),60)
        message = (text.WORKING if busy and self.pending in ("load","save","export") else
                   text.NO_EFFECT if available and not checked else self.message)
        self.statusBar().showMessage(text.STATUS.format(minutes=minutes,seconds=seconds,
                                          fps=data["fps"],size=size,message=message))

    def settings(self) -> None:
        self.power_value.setText(str(self.power.value()))
        active = {key for key,box in self.effects.items() if box.isChecked()}
        self.command.emit("settings",(self.power.value(),active,self.interval.value()))
        self.refresh()

    def select_all(self, checked: bool) -> None:
        for box in self.effects.values():
            box.blockSignals(True)
            box.setChecked(checked)
            box.blockSignals(False)
        self.settings()

    def toggle(self) -> None:
        if not self.start_button.isEnabled() or self.seed.hasFocus():
            return
        self.submit("stop" if self.data["running"] else "start")

    def move(self, delta: int) -> None:
        if (self.undo_button if delta < 0 else self.redo_button).isEnabled():
            self.submit("move",delta)

    def ask(self, prompt: str, labels: tuple[str, ...]) -> int:
        box = QMessageBox(QMessageBox.Icon.Question,text.TITLE,prompt,parent=self)
        buttons = [box.addButton(label,QMessageBox.ButtonRole.AcceptRole if i==0 else
                   QMessageBox.ButtonRole.DestructiveRole if len(labels)==3 and i==1 else
                   QMessageBox.ButtonRole.RejectRole) for i,label in enumerate(labels)]
        box.setEscapeButton(buttons[-1])
        box.setDefaultButton(buttons[-1])
        box.exec()
        return buttons.index(box.clickedButton()) if box.clickedButton() in buttons else len(labels)-1

    @pyqtSlot(str)
    def alert(self, message: str) -> None:
        self.message = message
        self.refresh()
        box = QMessageBox(QMessageBox.Icon.Warning,text.ERROR,message,parent=self)
        box.addButton(text.OK,QMessageBox.ButtonRole.AcceptRole)
        box.exec()

    def reset(self) -> None:
        if self.ask(text.RESET_ASK,(text.YES,text.CANCEL)) == 0:
            self.submit("seed",self.data["seed"])

    def apply_seed(self, value: int | None = None) -> None:
        if self.pending or self.confirming or self.data["running"]:
            return
        try:
            new = int(self.seed.text()) if value is None else value
            if not 0 <= new < 2**64:
                raise ValueError()
        except ValueError:
            self.seed.setText(str(self.data["seed"]))
            self.alert(text.INVALID_SEED)
            return
        if new == self.data["seed"]:
            return
        self.confirming = True
        try:
            if self.data["elapsed"] and self.ask(text.SEED_ASK,(text.YES,text.CANCEL)) != 0:
                self.seed.setText(str(self.data["seed"]))
                return
            self.submit("seed",new)
        finally:
            self.confirming = False

    def file_dialog(self, mode: str, default: Path | None = None) -> tuple[Path | None, str]:
        labels = {"open":text.LOAD,"save":text.SAVE,"directory":text.DIRECTORY}
        dialog = QFileDialog(self,labels[mode])
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog)
        dialog.setOption(QFileDialog.Option.DontConfirmOverwrite)
        if mode == "save":
            dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
            dialog.setNameFilter(text.OUTPUT_FILTER)
            dialog.setFileMode(QFileDialog.FileMode.AnyFile)
            if default:
                def update_name(selected: str) -> None:
                    files = dialog.selectedFiles()
                    if files:
                        suffix = ".jpg" if selected == text.JPG_FILTER else ".png"
                        name = Path(files[0]).name
                        dialog.selectFile(str(Path(name).with_suffix(suffix)))
                dialog.filterSelected.connect(update_name)
        elif mode == "open":
            dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
            dialog.setNameFilter(text.INPUT_FILTER)
        else:
            dialog.setFileMode(QFileDialog.FileMode.Directory)
            dialog.setOption(QFileDialog.Option.ShowDirsOnly)
        if default:
            dialog.setDirectory(str(default if mode=="directory" else default.parent))
            if mode=="save":
                dialog.selectFile(default.name)
        for key,value in {"LookIn":text.SAVE_IN if mode=="save" else text.LOOK_IN,
                          "FileName":text.FILE_NAME,"FileType":text.FILE_TYPE,
                          "Accept": {"open":text.OPEN,"save":text.SAVE_FILE,"directory":text.SELECT}[mode],
                          "Reject":text.CANCEL}.items():
            dialog.setLabelText(QFileDialog.DialogLabel[key],value)
        if not dialog.exec():
            return None,""
        return Path(dialog.selectedFiles()[0]),dialog.selectedNameFilter()

    def when_stopped(self, callback) -> None:
        if self.data["running"]:
            self.submit("stop",callback=lambda ok: callback() if ok else None)
        else:
            callback()

    def choose_image(self) -> None:
        if self.pending:
            return
        path,_ = self.file_dialog("open",self.data["path"])
        if path:
            self.load_path(path)

    def load_path(self, path: Path) -> None:
        if not self.pending:
            self.when_stopped(lambda: self.after_unsaved(
                text.REPLACE_BEFORE,lambda: self.submit("load",(path,self.data["seed"]))))

    def after_unsaved(self, prompt: str, callback) -> None:
        if not self.data["dirty"]:
            callback()
            return
        answer = self.ask(prompt,(text.SAVE_FILE,text.DISCARD,text.CANCEL))
        if answer == 0:
            self.choose_save(callback)
        elif answer == 1:
            callback()

    def choose_save(self, continuation=None) -> None:
        if self.pending or not self.data["path"]:
            return
        self.when_stopped(lambda: self.save_dialog(continuation))

    def save_dialog(self, continuation) -> None:
        src = self.data["path"]
        default = src.with_name(src.stem+text.FILE_SUFFIX+".png")
        path,selected = self.file_dialog("save",default)
        if not path:
            return
        if path.suffix.lower() not in (".jpg",".jpeg",".png"):
            path = path.with_suffix(".jpg" if selected==text.JPG_FILTER else ".png")
        if path.exists() and self.ask(text.FILE_EXISTS.format(path=path),(text.YES,text.CANCEL)) != 0:
            return
        def done(ok: bool) -> None:
            if ok:
                self.message = text.SAVED.format(path=path)
                self.refresh()
                if callable(continuation):
                    continuation()
        self.submit("save",(path,self.full.isChecked()),done)

    def prepare_export(self) -> None:
        if self.export_button.isEnabled():
            self.when_stopped(self.export_dialog)

    def export_dialog(self) -> None:
        count = self.data["index"] + 1
        if count<2:
            self.alert(text.NEED_HISTORY)
            return
        dialog = QDialog(self)
        dialog.setWindowTitle(text.EXPORT_STEPS)
        dialog.setMinimumWidth(390)
        outer = QVBoxLayout(dialog)
        intro = QLabel(text.EXPORT_TIP)
        intro.setWordWrap(True)
        outer.addWidget(intro)
        fields = QFormLayout()
        outer.addLayout(fields)
        folder = QLineEdit(str(self.data["path"].parent))
        row = QHBoxLayout()
        row.addWidget(folder,1)
        def browse() -> None:
            path,_ = self.file_dialog("directory",Path(folder.text()))
            if path:
                folder.setText(str(path))
        self.button(row,text.BROWSE,browse)
        fields.addRow(text.DIRECTORY,row)
        amount = QSpinBox()
        amount.setRange(2,min(20,count))
        amount.setValue(min(8,count))
        fields.addRow(text.COUNT,amount)
        kind = QComboBox()
        kind.addItems(text.FORMATS)
        fields.addRow(text.FORMAT,kind)
        notice = QLabel()
        outer.addWidget(notice)
        actions = QHBoxLayout()
        outer.addLayout(actions)
        actions.addStretch(1)
        self.button(actions,text.CANCEL,dialog.reject)
        def validate() -> None:
            if not folder.text().strip() or not Path(folder.text()).is_dir():
                notice.setText(text.INVALID_DIR)
                return
            dialog.accept()
        self.button(actions,text.OK,validate)
        if not dialog.exec():
            return
        directory = Path(folder.text())
        files = [directory/text.STEP_FILE.format(stem=self.data["path"].stem,index=i+1,
                 extension=kind.currentText().lower()) for i in range(amount.value())]
        if any(path.exists() for path in files) and self.ask(text.OVERWRITE,(text.YES,text.CANCEL)) != 0:
            return
        def done(ok: bool) -> None:
            if ok:
                self.message = text.EXPORTED.format(count=len(files),path=directory)
                self.refresh()
        self.submit("export",(files,self.full.isChecked()),done)

    def dragEnterEvent(self, event) -> None:
        if not self.pending and event.mimeData().hasUrls() and any(
                url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        for url in event.mimeData().urls():
            if url.isLocalFile():
                event.acceptProposedAction()
                self.load_path(Path(url.toLocalFile()))
                break

    def closeEvent(self, event) -> None:
        if self.closing:
            event.accept()
            return
        event.ignore()
        if self.pending:
            self.close_requested = True
            self.statusBar().showMessage(text.BUSY_CLOSE)
            return
        if self.close_prompt:
            return
        self.close_prompt = True
        if self.data["running"]:
            def stopped(ok: bool) -> None:
                if ok:
                    self.confirm_close()
                else:
                    self.close_prompt = False
            self.submit("stop",callback=stopped)
        else:
            QTimer.singleShot(0,self.confirm_close)

    def confirm_close(self) -> None:
        """Garde un seul dialogue de fermeture et respecte l’annulation."""
        try:
            if self.data["dirty"]:
                answer = self.ask(text.SAVE_BEFORE,(text.SAVE_FILE,text.DISCARD,text.CANCEL))
                if answer == 2:
                    return
                if answer == 0:
                    self.choose_save(lambda: self.submit("shutdown"))
                    return
            self.submit("shutdown")
        finally:
            self.close_prompt = False
