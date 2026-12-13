"""Responsive, height-aware Qt text and status rows."""
from PySide6.QtCore import Qt, QSize
from PySide6.QtWidgets import QLabel, QSizePolicy, QGridLayout

class WrapLabel(QLabel):
    """Keep enough vertical space for the actual allocated wrapping width."""
    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setTextFormat(Qt.PlainText)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        policy = QSizePolicy(QSizePolicy.Ignored, QSizePolicy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def minimumSizeHint(self):
        hint = super().minimumSizeHint()
        return QSize(0, hint.height())

    def _fit(self):
        if self.width() > 0:
            needed = max(self.fontMetrics().height(), self.heightForWidth(self.width()))
            if self.minimumHeight() != needed:
                self.setMinimumHeight(needed)
                self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def setText(self, text):
        super().setText(text)
        self._fit()

def status_grid(parent):
    grid = QGridLayout(parent)
    grid.setHorizontalSpacing(14)
    grid.setVerticalSpacing(9)
    grid.setColumnStretch(0, 2)
    grid.setColumnStretch(1, 3)
    return grid

def status_row(grid, name, text="—"):
    row = grid.rowCount()
    label = WrapLabel(name)
    value = WrapLabel(text)
    grid.addWidget(label, row, 0)
    grid.addWidget(value, row, 1)
    return value
