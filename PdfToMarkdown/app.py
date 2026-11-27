import os
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QVBoxLayout,
                               QWidget)
from qfluentwidgets import (BodyLabel, CaptionLabel, CardWidget, FluentIcon as FIF,
                            FluentWindow, InfoBar, InfoBarPosition, MessageBox,
                            PrimaryPushButton, ProgressBar, PushButton,
                            SmoothScrollArea, SubtitleLabel, Theme, TitleLabel,
                            setTheme, setThemeColor)

from . import converter
from .widgets import FileRow


class _LoadWorker(QThread):
    loaded = Signal(object)
    failed = Signal(str)

    def run(self):
        try:
            self.loaded.emit(converter.load_markitdown())
        except RuntimeError as e:
            self.failed.emit(str(e))


class _BatchWorker(QThread):
    event = Signal(str, tuple)

    def __init__(self, items, dest_dir, markitdown_cls, cancel, parent=None):
        super().__init__(parent)
        self._args = (items, dest_dir, markitdown_cls, cancel)

    def run(self):
        items, dest_dir, cls, cancel = self._args
        converter.run_batch(items, dest_dir, cls, cancel,
                            lambda kind, *a: self.event.emit(kind, a))


class MainPage(QWidget):
    def __init__(self, window: FluentWindow):
        super().__init__(window)
        self.setObjectName("mainPage")
        self._win = window
        self._rows: list[FileRow] = []
        self._dest_dir: Path | None = None
        self._last_src_dir = ""
        self._converting = False
        self._cancel = threading.Event()
        self._markitdown_cls = None
        self._batch: _BatchWorker | None = None

        self._build_ui()
        QShortcut(QKeySequence("Ctrl+O"), self, activated=self._add_files)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self._start)

        self._loader = _LoadWorker(self)
        self._loader.loaded.connect(self._on_loaded)
        self._loader.failed.connect(
            lambda m: self._alert("Falta una dependencia", m))
        self._loader.start()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(36, 24, 36, 28)
        root.setSpacing(16)

        root.addWidget(TitleLabel("PdfToMarkdown"))
        sub = BodyLabel("Convierte PDFs a Markdown sin borrar los originales")
        sub.setTextColor("#7a7a7a", "#a0a0a0")
        root.addWidget(sub)

        files_head = QHBoxLayout()
        files_head.setSpacing(12)
        files_head.addWidget(SubtitleLabel("Archivos"))
        files_head.addStretch(1)
        self._clear_btn = PushButton(FIF.DELETE, "Limpiar")
        self._clear_btn.clicked.connect(self._clear_all)
        self._add_btn = PrimaryPushButton(FIF.ADD, "Agregar PDFs")
        self._add_btn.clicked.connect(self._add_files)
        files_head.addWidget(self._clear_btn)
        files_head.addWidget(self._add_btn)
        root.addLayout(files_head)

        self._scroll = SmoothScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(SmoothScrollArea.NoFrame)
        self._scroll.setStyleSheet("background: transparent;")
        host = QWidget()
        host.setStyleSheet("background: transparent;")
        self._list = QVBoxLayout(host)
        self._list.setContentsMargins(0, 0, 8, 0)
        self._list.setSpacing(8)
        self._empty = CaptionLabel(
            "Aún no hay archivos.\nHaz clic en «Agregar PDFs» (Ctrl+O) para comenzar.")
        self._empty.setAlignment(Qt.AlignCenter)
        self._list.addWidget(self._empty)
        self._list.addStretch(1)
        self._scroll.setWidget(host)
        root.addWidget(self._scroll, 1)

        card = CardWidget()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(20, 16, 20, 16)
        cl.setSpacing(14)

        dest = QHBoxLayout()
        dest.setSpacing(12)
        dest.addWidget(BodyLabel("Guardar en"))
        self._dest_lbl = CaptionLabel("Ninguna carpeta seleccionada")
        self._dest_lbl.setTextColor("#7a7a7a", "#a0a0a0")
        dest.addWidget(self._dest_lbl, 1)
        self._dest_btn = PushButton(FIF.FOLDER, "Cambiar")
        self._dest_btn.clicked.connect(self._pick_dest)
        dest.addWidget(self._dest_btn)
        cl.addLayout(dest)

        act = QHBoxLayout()
        act.setSpacing(12)
        self._progress = ProgressBar()
        self._progress.setRange(0, 1000)
        self._progress.setValue(0)
        act.addWidget(self._progress, 1)
        self._cancel_btn = PushButton("Cancelar")
        self._cancel_btn.setEnabled(False)
        self._cancel_btn.clicked.connect(self._request_cancel)
        self._convert_btn = PrimaryPushButton(FIF.PLAY, "Convertir")
        self._convert_btn.clicked.connect(self._start)
        act.addWidget(self._cancel_btn)
        act.addWidget(self._convert_btn)
        cl.addLayout(act)

        foot = QHBoxLayout()
        self._msg = CaptionLabel("")
        self._msg.setWordWrap(True)
        foot.addWidget(self._msg, 1)
        self._open_btn = PushButton(FIF.FOLDER, "Abrir carpeta")
        self._open_btn.clicked.connect(self._open_dest)
        self._open_btn.hide()
        foot.addWidget(self._open_btn)
        cl.addLayout(foot)
        root.addWidget(card)

    def _bar(self, fn, title: str, content: str = "", duration: int = 4000):
        fn(title=title, content=content, orient=Qt.Horizontal, isClosable=True,
           position=InfoBarPosition.TOP, duration=duration, parent=self._win)

    def _alert(self, title: str, text: str):
        box = MessageBox(title, text, self._win)
        box.cancelButton.hide()
        box.yesButton.setText("Aceptar")
        box.exec()

    def _set_msg(self, text: str):
        self._msg.setText(text)

    def _on_loaded(self, cls):
        self._markitdown_cls = cls

    def _add_files(self):
        if self._converting:
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self._win, "Seleccionar PDFs", self._last_src_dir,
            "PDF (*.pdf);;Todos (*.*)")
        if not paths:
            return
        self._last_src_dir = str(Path(paths[0]).parent)

        existing = {r.path for r in self._rows}
        added, rejected = 0, []
        for p in paths:
            path = Path(p)
            if path in existing:
                continue
            reason = converter.validate_pdf(path)
            if reason:
                rejected.append(f"{path.name} ({reason})")
                continue
            self._add_row(path)
            existing.add(path)
            added += 1

        self._refresh_empty()
        self._open_btn.hide()
        if added and rejected:
            self._bar(InfoBar.warning, f"{added} agregado(s)",
                      f"Ignorados: {', '.join(rejected)}", 6000)
        elif added:
            self._bar(InfoBar.success, f"{added} archivo(s) agregado(s)")
        elif rejected:
            self._bar(InfoBar.error, "Ningún archivo válido",
                      ", ".join(rejected), 6000)

    def _add_row(self, path: Path):
        row = FileRow(path, self._remove_row)
        self._list.insertWidget(len(self._rows), row)
        self._rows.append(row)

    def _remove_row(self, row: FileRow):
        if self._converting or row not in self._rows:
            return
        self._rows.remove(row)
        self._list.removeWidget(row)
        row.deleteLater()
        self._refresh_empty()

    def _clear_all(self):
        if self._converting:
            return
        for r in self._rows:
            self._list.removeWidget(r)
            r.deleteLater()
        self._rows.clear()
        self._progress.setValue(0)
        self._set_msg("")
        self._open_btn.hide()
        self._refresh_empty()

    def _refresh_empty(self):
        self._empty.setVisible(not self._rows)

    def _pick_dest(self):
        if self._converting:
            return
        folder = QFileDialog.getExistingDirectory(
            self._win, "Elegir carpeta de destino",
            str(self._dest_dir) if self._dest_dir else self._last_src_dir)
        if not folder:
            return
        self._dest_dir = Path(folder)
        s = str(self._dest_dir)
        if len(s) > 52:
            s = s[:20] + "…" + s[-29:]
        self._dest_lbl.setText(s)
        self._dest_lbl.setToolTip(str(self._dest_dir))
        self._dest_lbl.setTextColor("#0a0a0a", "#ffffff")

    def _open_dest(self):
        if self._dest_dir and self._dest_dir.is_dir():
            os.startfile(self._dest_dir)

    def _start(self):
        if self._converting:
            return
        if not self._rows:
            self._bar(InfoBar.warning, "Sin archivos", "Agrega al menos un PDF.")
            return
        if not self._dest_dir:
            self._bar(InfoBar.warning, "Sin destino",
                      "Elige una carpeta donde guardar los archivos.")
            return
        if not self._dest_dir.is_dir():
            self._bar(InfoBar.error, "Destino inválido",
                      f"La carpeta ya no existe: {self._dest_dir}", 6000)
            return
        if self._markitdown_cls is None:
            try:
                self._markitdown_cls = converter.load_markitdown()
            except RuntimeError as e:
                self._alert("Falta una dependencia", str(e))
                return
        err = converter.check_writable(self._dest_dir)
        if err:
            self._alert("Sin permisos de escritura",
                        f"No se puede escribir en:\n{self._dest_dir}\n\n{err}")
            return

        self._set_busy(True)
        self._progress.setValue(0)
        self._open_btn.hide()
        self._set_msg("Iniciando conversión…")
        self._cancel.clear()
        for row in self._rows:
            row.set_status("pending")

        self._batch = _BatchWorker(list(self._rows), self._dest_dir,
                                   self._markitdown_cls, self._cancel, self)
        self._batch.event.connect(self._on_event)
        self._batch.start()

    def _set_busy(self, busy: bool):
        self._converting = busy
        self._convert_btn.setEnabled(not busy)
        self._convert_btn.setText("Convirtiendo…" if busy else "Convertir")
        self._cancel_btn.setEnabled(busy)
        self._cancel_btn.setText("Cancelar")
        for b in (self._dest_btn, self._add_btn, self._clear_btn):
            b.setEnabled(not busy)
        for row in self._rows:
            row.set_removable(not busy)

    def _request_cancel(self):
        if self._converting:
            self._cancel.set()
            self._cancel_btn.setEnabled(False)
            self._cancel_btn.setText("Cancelando…")
            self._set_msg("Cancelando tras el archivo actual…")

    def _on_event(self, kind: str, args: tuple):
        if kind == "status":
            args[0].set_status(args[1])
        elif kind == "msg":
            self._set_msg(args[0])
        elif kind == "progress":
            self._progress.setValue(int(args[0] * 1000))
        elif kind == "finish":
            self._on_finish(args[0])

    def _on_finish(self, d: dict):
        self._set_busy(False)
        ok, errors, total = d["ok"], d["errors"], d["total"]

        if d["cancelled"]:
            msg = f"Conversión cancelada. {ok} de {total} convertidos."
            self._bar(InfoBar.warning, "Cancelado", msg)
        elif errors == 0:
            self._progress.setValue(1000)
            msg = f"{ok} archivo(s) convertido(s) correctamente."
            self._bar(InfoBar.success, "Listo", msg)
        elif ok == 0:
            msg = f"No se pudo convertir ningún archivo ({errors} errores)."
            self._bar(InfoBar.error, "Error", msg)
        else:
            msg = f"{ok} convertido(s), {errors} con error."
            self._bar(InfoBar.warning, "Terminado con errores", msg)
        self._set_msg(msg)

        if ok:
            self._open_btn.show()

        details = d["details"]
        if details:
            resumen = "\n".join(details[:12])
            if len(details) > 12:
                resumen += f"\n… y {len(details) - 12} más."
            self._alert("Errores de conversión", resumen)

    def shutdown(self) -> bool:
        if self._converting:
            box = MessageBox("Confirmar",
                             "Hay una conversión en curso. ¿Salir de todos modos?",
                             self._win)
            box.yesButton.setText("Salir")
            box.cancelButton.setText("Cancelar")
            if not box.exec():
                return False
            self._cancel.set()
            if self._batch and not self._batch.wait(3000):
                self._batch.terminate()
                self._batch.wait()
        if self._loader.isRunning():
            self._loader.wait(3000)
        return True


class App(FluentWindow):
    def __init__(self):
        super().__init__()
        setTheme(Theme.AUTO)
        setThemeColor("#0078d4")
        self.setWindowTitle("PdfToMarkdown")
        self.resize(760, 760)
        self.setMinimumSize(640, 640)

        self.page = MainPage(self)
        self.addSubInterface(self.page, FIF.DOCUMENT, "PdfToMarkdown")
        self.navigationInterface.hide()

        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.center().x() - self.width() // 2,
                  screen.center().y() - self.height() // 2)

    def closeEvent(self, e):
        if self.page.shutdown():
            e.accept()
        else:
            e.ignore()
