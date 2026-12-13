import os
import unittest
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout
from ui_layout import status_grid,status_row

class LayoutTests(unittest.TestCase):
    def test_wrapped_status_grows_and_shrinks(self):
        app=QApplication.instance() or QApplication([])
        parent=QWidget()
        grid=status_grid(parent)
        value=status_row(grid,"Maintenance status","Waiting for first maintenance cycle")
        parent.resize(300,100)
        parent.show()
        for width in (300,550,220,450):
            parent.resize(width,100)
            value.setText("Waiting for first maintenance cycle. "*4)
            for _ in range(10): app.processEvents()
            self.assertGreaterEqual(value.height(),value.heightForWidth(value.width()))
            value.setText("Ready")
            for _ in range(10): app.processEvents()
            self.assertGreaterEqual(value.height(),value.heightForWidth(value.width()))
        parent.close()
