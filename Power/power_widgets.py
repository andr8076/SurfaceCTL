"""Palette-aware, responsive presentation components for SurfaceCTL Power."""
from PySide6.QtCore import Qt, Signal, QRect, QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QFrame,QWidget,QLabel,QVBoxLayout,QHBoxLayout,QGridLayout,
    QPushButton,QButtonGroup,QScrollArea,QSizePolicy,QSpinBox,QAbstractSpinBox,QScroller)

STYLE = """
QWidget#powerWindow { background: palette(window); color: palette(window-text); }
QFrame[card="true"] { background: palette(base); border: 1px solid palette(mid);
    border-radius: 12px; }
QFrame[card="true"] QLabel { background: transparent; }
QLabel[muted="true"] { color: palette(placeholder-text); }
QLabel[role="eyebrow"] { font-weight: 600; }
QLabel[role="cardTitle"] { font-size: 15px; font-weight: 600; }
QLabel[role="headline"] { font-size: 23px; font-weight: 600; }
QLabel[role="batteryNumber"] { font-size: 42px; font-weight: 600; }
QLabel[role="batteryPercent"] { font-size: 25px; font-weight: 600; }
QScrollArea { border: none; background: transparent; }
QWidget#pageContent { background: palette(window); }
QTabWidget::pane { border: none; }
QTabBar::tab { background: transparent; padding: 10px 18px; min-height: 25px;
    border-bottom: 3px solid transparent; }
QTabBar::tab:selected { border-bottom-color: palette(highlight); font-weight: 600; }
QTabBar::tab:hover:!selected { background: palette(alternate-base); }
QPushButton, QComboBox, QSpinBox { min-height: 36px; padding: 3px 10px; }
QPushButton { background: palette(alternate-base); color: palette(button-text);
    border: 1px solid palette(mid); border-radius: 7px; }
QPushButton:hover { border-color: palette(highlight); }
QPushButton:focus { border-color: palette(highlight); }
QPushButton:disabled { color: palette(placeholder-text); }
QCheckBox { min-height: 34px; spacing: 9px; }
QCheckBox::indicator { width: 20px; height: 20px; }
QProgressBar { border: none; border-radius: 5px; background: palette(midlight); min-height: 10px; max-height: 10px; }
QProgressBar::chunk { border-radius: 5px; background: palette(highlight); }
QProgressBar#combinedBattery { min-height: 12px; max-height: 12px; }
QPushButton[primary="true"] { background: palette(highlight); color: palette(highlighted-text);
    border: 1px solid palette(highlight); border-radius: 7px; font-weight: 600; }
QPushButton[primary="true"]:hover { border-color: palette(text); }
QPushButton[primary="true"]:disabled { background: palette(midlight); color: palette(placeholder-text); border-color: palette(midlight); }
QPushButton[choice="true"] { border: 1px solid palette(mid); border-radius: 7px;
    background: palette(base); text-align: center; min-height: 54px; }
QPushButton[choice="true"]:checked { background: palette(highlight); color: palette(highlighted-text);
    border-color: palette(highlight); font-weight: 600; }
QPushButton[choice="true"]:disabled { color: palette(placeholder-text); }
QFrame#settingsFooter { border-top: 1px solid palette(mid); }
"""
class CompactLabel(QLabel):
    """Wrap using the actual styled font, without reserving stale multi-line height."""
    def __init__(self,text=""):
        super().__init__(text)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        policy=QSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
    def heightForWidth(self,width):
        fm=self.fontMetrics()
        flags=int(Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop)
        return max(fm.height(),fm.boundingRect(QRect(0,0,max(1,width),100000),flags,self.text()).height())+2
    def sizeHint(self):
        return QSize(120,self.heightForWidth(max(120,self.width())))
    def minimumSizeHint(self):
        return QSize(0,self.fontMetrics().height()+2)
    def fit(self):
        if self.width()>0:
            needed=self.heightForWidth(self.width())
            if needed!=self.minimumHeight() or needed!=self.maximumHeight():
                self.setFixedHeight(needed)
                self.updateGeometry()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.fit()
    def setText(self,text):
        super().setText(text)
        self.fit()

def label(text="", role=None, muted=False, wrap=True):
    w=CompactLabel(text) if wrap else QLabel(text)
    w.setTextFormat(Qt.PlainText)
    if role:w.setProperty("role",role)
    if muted:w.setProperty("muted",True)
    return w

class Card(QFrame):
    def __init__(self,title,icon=None,description=None):
        super().__init__()
        self.setProperty("card",True)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Minimum)
        self.body=QVBoxLayout(self)
        self.body.setContentsMargins(15,12,15,13)
        self.body.setSpacing(8)
        head=QHBoxLayout();head.setSpacing(9)
        if icon:
            glyph=QIcon.fromTheme(icon)
            if not glyph.isNull():
                pic=QLabel();pic.setPixmap(glyph.pixmap(20,20))
                pic.setFixedSize(22,22);head.addWidget(pic,0,Qt.AlignTop)
        head.addWidget(label(title,"cardTitle"),1)
        self.body.addLayout(head)
        if description:self.body.addWidget(label(description,muted=True))

class ResponsiveGrid(QWidget):
    """Two columns in landscape; one column in narrow tablet windows."""
    def __init__(self,items,breakpoint=690):
        super().__init__()
        self.items=list(items);self.breakpoint=breakpoint;self.columns=0
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Minimum)
        self.grid=QGridLayout(self)
        self.grid.setContentsMargins(0,0,0,0);self.grid.setSpacing(12)
        self.reflow(2)
    def reflow(self,cols):
        if cols==self.columns:return
        while self.grid.count():self.grid.takeAt(0)
        self.columns=cols
        for i,item in enumerate(self.items):
            self.grid.addWidget(item,i//cols,i%cols)
        self.grid.setColumnStretch(0,1)
        self.grid.setColumnStretch(1,1 if cols==2 else 0)
        self.updateGeometry()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.reflow(2 if event.size().width()>=self.breakpoint else 1)

def scroll_page():
    scroll=QScrollArea()
    scroll.setWidgetResizable(True)
    QScroller.grabGesture(scroll.viewport(), QScroller.TouchGesture)
    scroll.setFrameShape(QFrame.NoFrame)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    page=QWidget();page.setObjectName("pageContent")
    layout=QVBoxLayout(page)
    layout.setContentsMargins(6,8,6,10);layout.setSpacing(10)
    scroll.setWidget(page)
    return scroll,layout

class ModeSelector(QWidget):
    """Large keyboard-accessible buttons with the combo's data interface."""
    currentIndexChanged=Signal(int)
    def __init__(self,items):
        super().__init__()
        self.items=list(items)
        self.group=QButtonGroup(self);self.group.setExclusive(True)
        grid=QGridLayout(self);grid.setContentsMargins(0,0,0,0);grid.setSpacing(8)
        for i,(value,title,tip) in enumerate(self.items):
            b=QPushButton(title);b.setCheckable(True);b.setProperty("choice",True)
            b.setToolTip(tip);b.setAccessibleDescription(tip)
            b.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
            self.group.addButton(b,i)
            # With three modes, use the full final row rather than an empty fourth cell.
            span = 2 if len(self.items)%2 and i==len(self.items)-1 else 1
            grid.addWidget(b,i//2,i%2,1,span)
        grid.setColumnStretch(0,1);grid.setColumnStretch(1,1)
        self.group.idToggled.connect(lambda i,on:self.currentIndexChanged.emit(i) if on else None)
        self.setCurrentIndex(0)
    def count(self):return len(self.items)
    def findData(self,data):return next((i for i,x in enumerate(self.items) if x[0]==data),-1)
    def currentData(self):
        i=self.group.checkedId()
        return self.items[i][0] if i>=0 else None
    def setCurrentIndex(self,i):
        if 0<=i<len(self.items):self.group.button(i).setChecked(True)

class TouchSpinBox(QWidget):
    """Editable native numeric field with generous touch targets on either side."""
    valueChanged=Signal(int)
    def __init__(self):
        super().__init__()
        self.setMaximumWidth(230)
        self.setSizePolicy(QSizePolicy.Preferred,QSizePolicy.Fixed)
        layout=QHBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(5)
        self.field=QSpinBox()
        self.field.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.field.setAlignment(Qt.AlignCenter)
        self.field.setMinimumWidth(72)
        self.field.setKeyboardTracking(False)
        for text,action,description in (("−",self.field.stepDown,"Decrease value"),("+",self.field.stepUp,"Increase value")):
            button=QPushButton(text)
            button.setFixedSize(44,44)
            button.setAutoRepeat(True)
            button.setAutoRepeatDelay(400)
            button.setAutoRepeatInterval(100)
            button.setAccessibleName(description)
            button.setToolTip(description)
            button.clicked.connect(action)
            if text=="−":
                layout.addWidget(button)
                self.decrease=button
                layout.addWidget(self.field,1)
            else:
                layout.addWidget(button)
                self.increase=button
        self.field.valueChanged.connect(self.valueChanged)
        self.field.valueChanged.connect(self._limits)
        self.setFocusProxy(self.field)
    def _limits(self,*_):
        self.decrease.setEnabled(self.field.value()>self.field.minimum())
        self.increase.setEnabled(self.field.value()<self.field.maximum())
    def setRange(self,lo,hi):
        self.field.setRange(lo,hi);self._limits()
    def setSuffix(self,suffix):self.field.setSuffix(suffix)
    def value(self):return self.field.value()
    def setValue(self,value):self.field.setValue(value);self._limits()
