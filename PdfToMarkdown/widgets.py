from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout
from qfluentwidgets import (BodyLabel, CaptionLabel, CardWidget, FluentIcon as FIF,
                            IconWidget, IndeterminateProgressRing,
                            TransparentToolButton)


class FileRow(CardWidget):

    def __init__(self, path: Path, remove_cb, parent=None):
        super().__init__(parent)
        self.path = path
        self.setFixedHeight(64)

        self._icon = IconWidget(FIF.DOCUMENT, self)
        self._icon.setFixedSize(24, 24)

        self._name = BodyLabel(path.name, self)
        self._name.setToolTip(path.name)
        self._dir = CaptionLabel(str(path.parent), self)
        self._dir.setTextColor("#7a7a7a", "#a0a0a0")
        self._dir.setToolTip(str(path.parent))

        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(self._name)
        text.addWidget(self._dir)

        self._ring = IndeterminateProgressRing(self)
        self._ring.setFixedSize(22, 22)
        self._ring.setStrokeWidth(3)
        self._ring.hide()

        self._status = IconWidget(self)
        self._status.setFixedSize(20, 20)
        self._status.hide()

        self._del_btn = TransparentToolButton(FIF.CLOSE, self)
        self._del_btn.setFixedSize(32, 32)
        self._del_btn.clicked.connect(lambda: remove_cb(self))

        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 8, 12, 8)
        lay.setSpacing(14)
        lay.addWidget(self._icon)
        lay.addLayout(text, 1)
        lay.addWidget(self._ring, 0, Qt.AlignVCenter)
        lay.addWidget(self._status, 0, Qt.AlignVCenter)
        lay.addWidget(self._del_btn)

    def set_status(self, state: str):
        self._ring.setVisible(state == "running")
        if state == "ok":
            self._status.setIcon(FIF.ACCEPT)
            self._status.show()
        elif state == "error":
            self._status.setIcon(FIF.CANCEL)
            self._status.show()
        else:
            self._status.hide()

    def set_removable(self, enabled: bool):
        self._del_btn.setEnabled(enabled)
