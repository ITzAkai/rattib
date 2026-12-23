"""Rattib window. All file work happens in engine.py, on a worker thread."""
import functools
import html
import json
import os
import re
import sys
import time

from PySide6.QtCore import (QAbstractTableModel, QEvent, QModelIndex, QRect, QRectF, QSize, Qt, QThread, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import QColor, QFont, QFontMetrics, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QApplication, QButtonGroup, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow, QPushButton,
                               QScrollArea, QSizePolicy, QSpinBox, QStackedWidget, QStyledItemDelegate, QTableView,
                               QToolButton, QVBoxLayout, QWidget)

import engine
import theme as T

RTL, LTR = Qt.LayoutDirection.RightToLeft, Qt.LayoutDirection.LeftToRight
CENTER, VCENTER = Qt.AlignmentFlag.AlignCenter, Qt.AlignmentFlag.AlignVCenter
ABS_LEFT = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignAbsolute | VCENTER
ABS_RIGHT = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute | VCENTER

STATUS = {  # word, colour
    "ready": ("جاهز", T.READY), "same": ("بلا تغيير", T.MUTED), "off": ("غير محدد", T.MUTED),
    "attention": ("يحتاج نظرك", T.ATTENTION), "conflict": ("تعارض", T.ERROR),
    "done": ("تم", T.READY), "failed": ("تعذّر", T.ERROR)}
REASON = {  # short text for the table, full sentence for the tooltip
    "duplicate": ("اسم مكرر", "ملفان أو أكثر سيحملان الاسم نفسه. عدّل أحدها أو ألغ تحديده."),
    "exists": ("الاسم مستخدم", "يوجد ملف أو مجلد آخر بهذا الاسم."),
    "too_long": ("أطول من المسموح", "الاسم أو المسار أطول مما يقبله ويندوز. اختصر الاسم."),
    "leader": ("مع الفيديو", "هذا الملف يتبع فيديو متعارضا، فبقي الاثنان على اسميهما."),
    "guess": ("رقم غير مؤكد", "قد يكون الرقم جزءا من العنوان. حدده إذا كان رقم الحلقة صحيحا."),
    "series": ("تسلسل غير مؤكد", "قد لا تكون هذه الأرقام تسلسلا. حدده إذا أردت توحيد عدد الخانات."),
    "empty": ("بلا اسم", "لن يبقى من الاسم شيء بعد الاستبدال، فتركته كما هو."),
    "no_episode": ("بلا رقم حلقة", "لم أجد رقم حلقة، فالاسم المقترح تنظيف فقط."),
    "no_title": ("ينقصه العنوان", "الملف رقم فقط ولا يدل المجلد على العمل. اكتب اسم العمل في الخيارات."),
    "no_video": ("ترجمة بلا فيديو", "لم أجد فيديو واحدا يطابق هذه الترجمة."),
    "in_use": ("مفتوح في برنامج", "الملف مفتوح في برنامج آخر. أغلقه ثم أعد المحاولة."),
    "denied": ("لا توجد صلاحية", "رفض ويندوز تغيير الاسم. قد يكون الملف محميا أو مفتوحا."),
    "missing": ("لم يعد موجودا", "نقل الملف أو حذف بعد فحص المجلد.")}
REFUSED = {
    "not_folder": ("هذا ليس مجلدا", "اختر مجلدا موجودا على جهازك."),
    "drive_root": ("لا أعدل قرصا كاملا", "اختر مجلدا داخل القرص، مثل مجلد الصور أو التنزيلات."),
    "system": ("هذا مجلد يخص النظام أو البرامج", "تغيير الأسماء هنا قد يعطل ويندوز أو برامجك. اختر مجلدا من ملفاتك."),
    "profile": ("هذا مجلد حسابك كاملا", "اختر مجلدا داخله، مثل التنزيلات أو الفيديو.")}
MODES = [  # key, name, what it does, example before and after
    ("auto", "ترتيب تلقائي", "أسماء نظيفة وأرقام مرتبة", "Lecture_2.pdf", "Lecture 02.pdf"),
    ("sequence", "ترقيم متسلسل", "اسم واحد ورقم يزيد", "IMG_4471.jpg", "Trip 01.jpg"),
    ("replace", "بحث واستبدال", "غيّر كلمة أو أضف نصا", "Report draft.docx", "Report final.docx"),
    ("clean", "تنظيف الأسماء", "حذف وسوم الجودة والتحميل", "My.Movie.2019.1080p.x265-GRP.mkv", "My Movie (2019).mkv"),
    ("anime", "حلقات ومسلسلات", "العنوان والموسم والحلقة", "[Group] Naruto - 05 [1080p].mkv", "Naruto - S01E05.mkv")]


def count(n: int, one="عنصر واحد", two="عنصرين", few="عناصر", many="عنصرا", hundred="عنصر") -> str:
    if n in (1, 2):
        return one if n == 1 else two
    r = n % 100
    return f"{n} {few if 3 <= r <= 10 else many if r > 10 or n == 0 else hundred}"


def files(n: int) -> str:
    return count(n, "ملف واحد", "ملفان", "ملفات", "ملفا", "ملف")


def resource(name: str) -> str:
    return os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), name)


def font(families, px, weight=QFont.Weight.Normal):
    f = QFont()
    f.setFamilies(families)
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def name_font(text, weight=QFont.Weight.Normal):
    """File names are monospaced, except Arabic ones: monospaced Arabic is stretched and hard to read."""
    arabic = any("\u0600" <= c <= "\u06ff" for c in text)
    return font(T.UI_FONTS, 13, weight) if arabic else font(T.MONO_FONTS, 12, weight)


@functools.lru_cache(20000)
def number_span(text):
    """Where the episode number sits in a file name, or None."""
    ep = engine.parse(engine.split_name(text)[0]).ep
    if ep is None:
        return None
    number = rf"0*{re.escape(f'{ep:g}')}(?![\d])"
    plain = text.translate(engine.DIGITS)
    m = (re.search(rf"(?i)(?:E|EP|Episode|حلقة|[-#\[])[\s.]*{number}", plain)
         or re.search(rf"(?<!\d){number}", plain))
    return m and m.span()


def elide(fm, text, width):
    """Shorten a name but keep its episode number and extension: the release group goes first, then the tags."""
    if fm.horizontalAdvance(text) <= width:
        return text
    dots, fits = "\u2026", lambda t: fm.horizontalAdvance(t) <= width
    stem, lang, ext = engine.split_name(text)
    tail = lang + ext
    group = re.match(r"\s*\[[^\]]*\][\s_]*(?=[^\s\[.])", stem)
    skip = group.end() if group else 0
    span = number_span(text)
    if fits(dots + text[skip:]):
        return dots + text[skip:]
    lead, body = dots if skip else "", stem[skip:]
    start, end = (span[0] - skip, span[1] - skip) if span and span[0] >= skip else (0, 0)
    for n in range(len(body), max(end, 1) - 1, -1):  # cut after the number
        if fits(t := lead + body[:n].rstrip() + dots + tail):
            return t
    for n in range(start, -1, -1):  # still too long: cut the title before the number
        middle = dots if end < len(body) else ""
        if end and fits(t := body[:n].rstrip() + dots + body[start:end] + middle + tail):
            return t
    return fm.elidedText(text, Qt.TextElideMode.ElideMiddle, width)


def ltr_tip(text: str) -> str:
    return f"<p dir='ltr' style='white-space:pre'>{html.escape(text)}</p>"


def label(text="", name="", wrap=False):
    w = QLabel(text)
    w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def set_prop(w, name, value):
    w.setProperty(name, value)
    w.style().unpolish(w)
    w.style().polish(w)


def draw_check(p: QPainter, r: QRectF, on: bool, enabled=True, focus=False, hover=False):
    """A box that fills with saffron when chosen."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    r = r.adjusted(.5, .5, -.5, -.5)
    p.setPen(QPen(QColor(T.TEXT if focus else "#5A6170" if enabled or hover else T.LINE), 1))
    p.setBrush(QColor(T.HOVER if hover and enabled else T.RAISED))
    p.drawRoundedRect(r, 4, 4)
    if on:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(T.ACCENT if enabled else T.FAINT))
        p.drawRoundedRect(r.adjusted(3.5, 3.5, -3.5, -3.5), 2, 2)
    p.restore()


# --------------------------------------------------------------------------- small widgets

class Toggle(QAbstractButton):
    """Checkbox or radio row, painted right to left. mono shows a file-name sample."""

    def __init__(self, text, radio=False, mono=False, tip=""):
        super().__init__()
        self.radio, self.mono = radio, mono
        self.setText(text)
        self.setCheckable(True)
        self.setToolTip(tip)
        self.setAccessibleName(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def _font(self):
        return font(T.MONO_FONTS, 12) if self.mono else font(T.UI_FONTS, 13)

    def sizeHint(self):
        return QSize(QFontMetrics(self._font()).horizontalAdvance(self.text()) + 28, 28)

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        p = QPainter(self)
        box = QRectF(self.width() - 17, (self.height() - 16) / 2, 16, 16)
        focus = self.hasFocus()
        if self.radio:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(T.TEXT if focus else "#5A6170"), 1))
            p.setBrush(QColor(T.HOVER if self.underMouse() else T.RAISED))
            p.drawEllipse(box.adjusted(.5, .5, -.5, -.5))
            if self.isChecked():
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(T.ACCENT if self.isEnabled() else T.FAINT))
                p.drawEllipse(box.adjusted(4, 4, -4, -4))
        else:
            draw_check(p, box, self.isChecked(), self.isEnabled(), focus, self.underMouse())
        p.setFont(self._font())
        p.setPen(QColor(T.TEXT if self.isEnabled() else T.FAINT))
        p.setLayoutDirection(LTR if self.mono else RTL)
        p.drawText(self.rect().adjusted(0, 0, -26, 0), ABS_RIGHT, self.text())


class ModeRow(QPushButton):
    def __init__(self, title, text):
        super().__init__()
        self.setObjectName("mode")
        self.setCheckable(True)
        self.setAccessibleName(f"{title}: {text}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 1, 16, 2)
        box.setSpacing(0)
        for w in (label(title, "modename"), label(text, "muted")):
            w.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            box.addWidget(w)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.isChecked():
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(T.ACCENT))
            p.drawRoundedRect(QRectF(self.width() - 7, 9, 3, self.height() - 18), 1.5, 1.5)


class Stepper(QFrame):
    changed = Signal()

    def __init__(self, low, high, value, name, special=""):
        super().__init__()
        self.setObjectName("stepper")
        self.setLayoutDirection(LTR)
        self.spin = QSpinBox()
        self.spin.setRange(low, high)
        self.spin.setValue(value)
        self.spin.setSpecialValueText(special)
        self.spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.spin.setAlignment(CENTER)
        self.spin.setAccessibleName(name)
        self.spin.setMinimumWidth(40)
        self.spin.valueChanged.connect(self.changed)
        self.spin.installEventFilter(self)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        for text, step, tip in (("\u2212", -1, "أقل"), ("+", 1, "أكثر")):
            b = QToolButton(text=text, toolTip=tip, autoRepeat=True)
            b.setAccessibleName(f"{name}: {tip}")
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.clicked.connect(lambda _=0, s=step: self.spin.stepBy(s))
            row.addWidget(b)
            if step < 0:
                row.addWidget(self.spin, 1)

    def eventFilter(self, w, e):
        if e.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            set_prop(self, "focused", e.type() == QEvent.Type.FocusIn)
            if e.type() == QEvent.Type.FocusIn:
                QTimer.singleShot(0, self.spin.selectAll)
        elif e.type() == QEvent.Type.Wheel and not self.spin.hasFocus():
            e.ignore()  # scrolling the panel must not change a number
            return True
        return False

    def value(self):
        return self.spin.value()


class PathLabel(QLabel):
    """Left-to-right text, shortened in the middle."""

    def __init__(self, name="path"):
        super().__init__()
        self.setObjectName(name)
        self.full = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def set(self, text):
        self.full = text
        self.setToolTip(ltr_tip(text) if text else "")
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setLayoutDirection(LTR)
        p.setPen(self.palette().color(self.foregroundRole()))
        p.drawText(self.rect(), ABS_RIGHT, self.fontMetrics().elidedText(
            self.full, Qt.TextElideMode.ElideMiddle, self.width()))


class Bar(QWidget):
    """Thin progress line. total 0 means the end is not known yet."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(4)
        self.setMinimumWidth(120)
        self.value, self.total = 0, 0
        self.slide = QVariantAnimation(self, startValue=0.0, endValue=1.0, duration=1300, loopCount=-1)
        self.slide.valueChanged.connect(self.update)

    def set(self, value, total):
        self.value, self.total = value, total
        self.update()

    def showEvent(self, _):
        self.slide.start()

    def hideEvent(self, _):
        self.slide.stop()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(T.LINE))
        p.drawRoundedRect(self.rect(), 2, 2)
        w = self.width()
        if self.total:
            part = w * self.value / self.total
            r = QRectF(w - part, 0, part, 4)
        else:
            r = QRectF(w - (w * 1.3) * (self.slide.currentValue() or 0), 0, w * .3, 4)
        p.setBrush(QColor(T.TEXT))
        p.drawRoundedRect(r, 2, 2)


# --------------------------------------------------------------------------- table

class Model(QAbstractTableModel):
    HEAD = ["", "الاسم الحالي", "الاسم الجديد", "الحالة"]
    toggled = Signal(list, bool)
    edited = Signal(object, str)

    def __init__(self):
        super().__init__()
        self.plan, self.rows, self.filter, self.locked = None, [], "all", False

    def load(self, plan, filter_=None):
        """A row is (folder, folder_item or None, file_count) or an Item."""
        self.beginResetModel()
        self.plan, self.filter = plan, filter_ or self.filter
        self.rows = []
        if plan:
            groups = {}
            for i in plan.items:
                groups.setdefault(i.src if i.is_dir else os.path.dirname(i.src), [None, []])
                if i.is_dir:
                    groups[i.src][0] = i
                else:
                    groups[os.path.dirname(i.src)][1].append(i)
            for d in sorted(groups, key=lambda d: [engine.natural_key(x) for x in d.split(os.sep)]):
                head, items = groups[d]
                order = {id(i): n for n, i in enumerate(items)}
                items.sort(key=lambda i: (order.get(id(i.leader), order[id(i)]), i.leader is not None))
                shown = [i for i in items if self.match(i)]
                if shown or head and head.changed and self.match(head):
                    self.rows.append((d, head, len(items)))
                    self.rows += shown
        self.endResetModel()

    def match(self, i):
        s = i.status
        return (self.filter == "all" or self.filter == "changed" and s in ("ready", "off", "done")
                or self.filter == "attention" and s in ("attention", "conflict", "failed"))

    def item(self, row):
        r = self.rows[row]
        return r[1] if isinstance(r, tuple) else r

    def can_toggle(self, item):
        return bool(item and item.changed and not self.locked)

    def refresh(self):
        if self.rows:
            self.dataChanged.emit(self.index(0, 0), self.index(len(self.rows) - 1, 3))
        self.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, 3)

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 4

    def headerData(self, n, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation == Qt.Orientation.Horizontal:
            if role == Qt.ItemDataRole.DisplayRole:
                return self.HEAD[n]
            if role == Qt.ItemDataRole.TextAlignmentRole:
                return ABS_LEFT if n in (1, 2) else ABS_RIGHT
        return None

    def flags(self, index):
        f = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        item = self.item(index.row())
        if index.column() == 2 and item and not self.locked:
            f |= Qt.ItemFlag.ItemIsEditable
        if index.column() == 0 and self.can_toggle(item):
            f |= Qt.ItemFlag.ItemIsUserCheckable
        return f

    def texts(self, row):
        """(current, folder prefix, new) as shown."""
        r = self.rows[row]
        item = self.item(row)
        if isinstance(r, tuple):
            root = self.plan.root
            shown = os.path.basename(root) if r[0] == root else os.path.relpath(r[0], root)
            return shown, "", os.path.basename(item.dst) if item and item.changed else ""
        old_dir = os.path.dirname(item.src)
        new_dir = os.path.dirname(item.dst)
        prefix = ""
        if new_dir != old_dir:
            base = old_dir if new_dir.startswith(old_dir + os.sep) else self.plan.root
            prefix = os.path.relpath(new_dir, base) + os.sep
        return os.path.basename(item.src), prefix, os.path.basename(item.dst)

    def status_text(self, row):
        """(word, reason, colour)"""
        r, item = self.rows[row], self.item(row)
        if isinstance(r, tuple) and not (item and item.changed):
            return files(r[2]), "", T.MUTED
        word, colour = STATUS[item.status]
        code = {"attention": item.doubt, "conflict": item.problem, "failed": item.result}.get(item.status, "")
        return word, REASON.get(code, (code,))[0], colour

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        row, col = index.row(), index.column()
        item = self.item(row)
        if role == Qt.ItemDataRole.CheckStateRole and col == 0 and self.can_toggle(item):
            return Qt.CheckState.Checked if item.checked else Qt.CheckState.Unchecked
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.AccessibleTextRole):
            old, prefix, new = self.texts(row)
            word, reason, _ = self.status_text(row)
            return ("", old, prefix + new, f"{word}: {reason}" if reason else word)[col]
        if role == Qt.ItemDataRole.EditRole and col == 2 and item:
            return os.path.basename(item.dst)
        if role == Qt.ItemDataRole.ToolTipRole:
            if col in (1, 2) and (text := self.data(index)):
                return ltr_tip(text)
            if col == 3 and item:
                code = {"attention": item.doubt, "conflict": item.problem, "failed": item.result}.get(item.status, "")
                return REASON.get(code, ("", code))[1]
        return None

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole):
        item = self.item(index.row())
        if role == Qt.ItemDataRole.EditRole and item and value.strip() and value != os.path.basename(item.dst):
            self.edited.emit(item, value)
            return True
        return False


class Delegate(QStyledItemDelegate):
    def __init__(self, table):
        super().__init__(table)
        self.table = table
        self.small = font(T.UI_FONTS, 12)

    def check_rect(self, r: QRect):
        return QRectF(r.right() - 27, r.top() + (r.height() - 16) / 2, 16, 16)

    def paint(self, p, option, index):
        m, row, col, r = index.model(), index.row(), index.column(), option.rect
        item, head = m.item(row), isinstance(m.rows[row], tuple)
        selected = self.table.selectionModel().isRowSelected(row, QModelIndex())
        hover = self.table.hover_row == row
        p.save()
        p.fillRect(r, QColor("#2B2F39" if selected else "#1F232A" if hover else T.PANEL if head else T.BG))
        p.setPen(QColor("#22262D"))
        p.drawLine(r.bottomLeft(), r.bottomRight())
        p.setLayoutDirection(LTR)
        if self.table.hasFocus() and self.table.currentIndex().row() == row:
            p.setPen(QColor(T.MUTED))
            p.drawLine(r.topLeft(), r.topRight())
            p.drawLine(r.bottomLeft(), r.bottomRight())
        live = item and item.changed and item.status not in ("off", "attention")
        if col == 0:
            if m.can_toggle(item):
                draw_check(p, self.check_rect(r), item.checked, hover=hover)
        elif col in (1, 2):
            old, prefix, new = m.texts(row)
            area = r.adjusted(12 if head else 24, 0, -12, 0)
            p.setFont(name_font(old if col == 1 else prefix + new,
                                QFont.Weight.DemiBold if head else QFont.Weight.Normal))
            fm = QFontMetrics(p.font())
            if col == 1:
                p.setPen(QColor(T.TEXT if head else T.MUTED))
                text = old
            else:
                p.setPen(QColor(T.TEXT if live else T.MUTED if item and item.changed else T.FAINT))
                text = new
                if prefix:
                    pre = fm.elidedText(prefix, Qt.TextElideMode.ElideMiddle, area.width() // 2)
                    colour = p.pen().color()
                    p.setPen(QColor(T.MUTED))
                    p.drawText(area, ABS_LEFT, pre)
                    p.setPen(colour)
                    area.setLeft(area.left() + fm.horizontalAdvance(pre))
            p.drawText(area, ABS_LEFT, elide(fm, text, area.width()))
        else:
            word, reason, colour = m.status_text(row)
            area = r.adjusted(8, 0, -12, 0)
            p.setLayoutDirection(RTL)
            p.setFont(self.small)
            p.setPen(QColor(colour))
            p.drawText(area, ABS_RIGHT, word)
            fm = QFontMetrics(self.small)
            area.setRight(area.right() - fm.horizontalAdvance(word) - 8)
            if reason and fm.horizontalAdvance(reason) <= area.width() + 4:  # otherwise it is in the tooltip
                p.setPen(QColor(T.MUTED))
                p.drawText(area, ABS_RIGHT, reason)
        p.restore()

    def createEditor(self, parent, option, index):
        e = QLineEdit(parent)
        e.setObjectName("celledit")
        e.setLayoutDirection(LTR)
        e.setAlignment(ABS_LEFT)
        return e

    def setEditorData(self, e, index):
        text = index.data(Qt.ItemDataRole.EditRole)
        e.setText(text)
        item = index.model().item(index.row())
        stem = text if item.is_dir else engine.split_name(text)[0]
        QTimer.singleShot(0, lambda: e.setSelection(0, len(stem)))

    def updateEditorGeometry(self, e, option, index):
        e.setGeometry(option.rect.adjusted(8, 3, -8, -4))


class Header(QHeaderView):
    """Header with a box in the first section that ticks everything on show."""

    def __init__(self, table):
        super().__init__(Qt.Orientation.Horizontal, table)
        self.setSectionsClickable(True)
        self.setHighlightSections(False)

    def state(self):
        m = self.model()
        items = [i for n in range(m.rowCount()) if m.can_toggle(i := m.item(n))]
        return items, bool(items) and all(i.checked for i in items)

    def paintSection(self, p, r, n):
        super().paintSection(p, r, n)
        if n == 0:
            items, on = self.state()
            if items:
                draw_check(p, QRectF(r.right() - 27, r.top() + (r.height() - 16) / 2, 16, 16), on)


class Table(QTableView):
    def __init__(self, model):
        super().__init__()
        self.hover_row = -1
        self.setModel(model)
        self.setHorizontalHeader(Header(self))
        self.setItemDelegate(Delegate(self))
        self.setMouseTracking(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.verticalHeader().hide()
        self.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.verticalHeader().setDefaultSectionSize(34)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTabKeyNavigation(False)
        self.setAccessibleName("معاينة الأسماء")
        h = self.horizontalHeader()
        h.setFixedHeight(34)
        h.setMinimumSectionSize(40)
        for n, mode in enumerate(("Fixed", "Fixed", "Stretch", "Fixed")):
            h.setSectionResizeMode(n, getattr(QHeaderView.ResizeMode, mode))
        self.setColumnWidth(0, 40)
        self.setColumnWidth(3, 172)
        h.sectionClicked.connect(self.toggle_all)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.fit()

    def fit(self):
        """Share the width by content: the new name must be readable, the old one takes what is left."""
        m = self.model()

        def widest(texts, pad):  # the longest few are enough, and measuring thousands is slow
            top = sorted(texts, key=len, reverse=True)[:12]
            return pad + max((QFontMetrics(name_font(t)).horizontalAdvance(t) for t in top), default=0)

        rows = [m.texts(n) for n in range(m.rowCount())]
        small = QFontMetrics(font(T.UI_FONTS, 12))
        status = {m.status_text(n)[:2] for n in range(m.rowCount())}
        word = max((small.horizontalAdvance(a) for a, _ in status), default=0) + 24
        full = max((small.horizontalAdvance(a) + small.horizontalAdvance(b) + 8 * bool(b) for a, b in status),
                   default=0) + 24
        old, new = widest((r[0] for r in rows), 40), widest((r[1] + r[2] for r in rows), 40)
        room = self.viewport().width() - 40
        # When names would get too narrow, the reason moves to the tooltip and leaves its width to them.
        state = max(64, full if room - full - new >= min(old, 320) else word)
        self.setColumnWidth(3, state)
        room -= state
        spare = room - old - new
        self.setColumnWidth(1, int(old + spare / 2 if spare > 0 else max(room - new, room * .42)))

    def toggle_all(self, n):
        items, on = self.horizontalHeader().state()
        if n == 0 and items:
            self.model().toggled.emit(items, not on)

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        self.set_hover(self.indexAt(e.position().toPoint()).row())

    def leaveEvent(self, e):
        super().leaveEvent(e)
        self.set_hover(-1)

    def set_hover(self, row):
        if row != self.hover_row:
            self.hover_row = row
            self.viewport().update()

    def mousePressEvent(self, e):
        index = self.indexAt(e.position().toPoint())
        if index.isValid() and index.column() == 0 and e.button() == Qt.MouseButton.LeftButton:
            item = self.model().item(index.row())
            if self.model().can_toggle(item):
                self.model().toggled.emit([item], not item.checked)
            return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if self.indexAt(e.position().toPoint()).column() == 0:
            return self.mousePressEvent(e)
        super().mouseDoubleClickEvent(e)

    def keyPressEvent(self, e):
        m = self.model()
        if e.key() == Qt.Key.Key_Space:
            items = [i for x in self.selectionModel().selectedRows() if m.can_toggle(i := m.item(x.row()))]
            if items:
                m.toggled.emit(items, not all(i.checked for i in items))
            return
        if e.key() == Qt.Key.Key_F2 and self.currentIndex().isValid():
            self.edit(m.index(self.currentIndex().row(), 2))
            return
        super().keyPressEvent(e)


# --------------------------------------------------------------------------- worker

class Job(QThread):
    done, failed, progress = Signal(object), Signal(str), Signal(int, int)

    def __init__(self, fn, parent):
        super().__init__(parent)
        self.fn, self.stop, self.last = fn, False, 0.0

    def tick(self, value, total=0):
        if time.monotonic() - self.last > .04 or value == total:
            self.last = time.monotonic()
            self.progress.emit(value, total)

    def run(self):
        try:
            self.done.emit(self.fn(self))
        except engine.Cancelled:
            pass
        except Exception as e:  # shown to the user, never swallowed
            self.failed.emit(getattr(e, "strerror", None) or str(e) or type(e).__name__)


# --------------------------------------------------------------------------- window

class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("رتّب")
        self.setLayoutDirection(RTL)
        self.setMinimumSize(960, 620)
        self.resize(1180, 760)
        self.setAcceptDrops(True)
        self.root, self.plan, self.job, self.banner_after = "", None, None, None
        self.checks, self.edits = {}, {}
        self.retry = self.applied = self.busy = self.close_later = self.show_tidy = False
        self.old_jobs = []

        self.model = Model()
        self.model.toggled.connect(self.toggle)
        self.model.edited.connect(self.edit)
        body = QWidget(objectName="page")
        self.setCentralWidget(body)
        outer = QVBoxLayout(body)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        middle = QHBoxLayout()
        middle.setSpacing(0)
        self.side = self.make_side()
        self.stack = QStackedWidget()
        self.stack.addWidget(self.make_drop())
        self.stack.addWidget(self.make_message())
        self.stack.addWidget(self.make_table())
        middle.addWidget(self.side)
        middle.addWidget(self.stack, 1)
        outer.addWidget(self.make_header())
        outer.addLayout(middle, 1)
        outer.addWidget(self.make_footer())
        self.veil = label("أفلت المجلد هنا", "dropveil")
        self.veil.setParent(body)
        self.veil.setAlignment(CENTER)
        self.veil.hide()

        self.timer = QTimer(self, singleShot=True, interval=220)
        self.timer.timeout.connect(self.scan)
        self.mode_changed()
        self.update_footer()
        op = engine.last_operation()
        if op and not op["complete"]:
            self.note.setText("آخر عملية توقفت قبل أن تكتمل. يمكنك التراجع عنها.")
        self.choose_button.setFocus()

    # ---- construction

    def make_header(self):
        f = QFrame(objectName="header")
        f.setFixedHeight(64)
        row = QHBoxLayout(f)
        row.setContentsMargins(24, 0, 24, 0)
        row.setSpacing(12)
        icon = QIcon(resource("assets/icon.ico"))
        if not icon.isNull():
            mark = QLabel()
            mark.setPixmap(icon.pixmap(QSize(32, 32), self.devicePixelRatio()))
            row.addWidget(mark)
        row.addWidget(label("رتّب", "appname"))
        row.addSpacing(12)
        self.path = PathLabel()
        row.addWidget(self.path, 1)
        self.choose_button = QPushButton("اختر مجلدا")
        self.choose_button.clicked.connect(self.choose)
        row.addWidget(self.choose_button)
        return f

    def make_side(self):
        area = QScrollArea(objectName="side", widgetResizable=True)
        area.setFixedWidth(290)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        body = QWidget(objectName="sidebody")
        area.setWidget(body)
        col = QVBoxLayout(body)
        col.setContentsMargins(16, 12, 16, 12)
        col.setSpacing(2)

        self.modes = QButtonGroup(self)
        for n, (_, title, text, *_x) in enumerate(MODES):
            b = ModeRow(title, text)
            self.modes.addButton(b, n)
            col.addWidget(b)
        self.modes.button(0).setChecked(True)
        self.modes.idToggled.connect(lambda _, on: on and self.mode_changed())

        def rule():
            line = QFrame(objectName="rule")
            line.setFixedHeight(1)
            col.addSpacing(6)
            col.addWidget(line)
            col.addSpacing(6)

        def field(text, widget, gap=4):
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(gap)
            v.addWidget(label(text, "section"))
            v.addWidget(widget)
            return w

        def edit(hint, name):
            e = QLineEdit(placeholderText=hint)
            e.setAccessibleName(name)
            e.setAcceptDrops(False)  # a dropped folder belongs to the window
            e.setMaxLength(150)
            e.textChanged.connect(self.changed)
            return e

        def toggles(*texts, **kw):
            group = QButtonGroup(self)
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(0)
            for n, text in enumerate(texts):
                b = Toggle(text, radio=True, **kw)
                group.addButton(b, n)
                v.addWidget(b)
            group.button(0).setChecked(True)
            group.idToggled.connect(lambda _, on: on and self.changed())
            return w, group

        def stepper(*a, **kw):
            s = Stepper(*a, **kw)
            s.changed.connect(self.changed)
            return s

        rule()
        self.option_pages = {}

        def options_page(name, gap=10):
            page = self.option_pages[name] = QWidget()
            v = QVBoxLayout(page)
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(gap)
            col.addWidget(page)
            return v

        v = options_page("auto", 2)
        self.pad = Toggle("وحّد عدد خانات الأرقام", tip="1 و2 و10 تصبح 01 و02 و10، فتترتب كما تتوقع.")
        self.episodes = Toggle("سمّ حلقات المسلسلات المعروفة", tip="مثل Show - S01E05. الفيديو العادي لا يتأثر.")
        for b in (self.pad, self.episodes):
            b.setChecked(True)
            b.toggled.connect(self.changed)
            v.addWidget(b)
        note = label("التواريخ والسنوات وأرقام الإصدارات وأسماء صور الكاميرا تبقى كما هي.", "muted", wrap=True)
        v.addSpacing(4)
        v.addWidget(note)

        v = options_page("replace")
        self.find = edit("كلمة أو جزء من الاسم", "ابحث عن")
        self.replacement = edit("اتركه فارغا للحذف", "استبدله بـ")
        self.prefix, self.suffix = edit("", "أضف في البداية"), edit("", "أضف في النهاية")
        v.addWidget(field("ابحث عن", self.find))
        v.addWidget(field("استبدله بـ", self.replacement))
        two = QHBoxLayout()
        two.setSpacing(12)
        two.addWidget(field("أضف في البداية", self.prefix))
        two.addWidget(field("أضف في النهاية", self.suffix))
        v.addLayout(two)
        cases, self.case = toggles("كما هي", "small letters", "Title Case")
        v.addWidget(field("الحروف الإنجليزية", cases, 2))

        v = options_page("anime", 7)
        styles, self.styles = toggles("Title - S01E05", "Title - 05", "S01E05", mono=True)
        v.addWidget(field("شكل الاسم", styles, 2))
        self.title = edit("من اسم الملف أو المجلد", "اسم العمل")
        v.addWidget(field("اسم العمل", self.title))
        two = QHBoxLayout()
        two.setSpacing(12)
        self.season = stepper(0, 99, 0, "الموسم", special="تلقائي")
        self.digits = stepper(1, 4, 2, "خانات الرقم")
        two.addWidget(field("الموسم", self.season))
        two.addWidget(field("خانات الرقم", self.digits))
        v.addLayout(two)
        again = QHBoxLayout()
        again.setSpacing(8)
        self.renumber = Toggle("ابدأ كل موسم من", tip="للحلقات المرقمة على التوالي بين المواسم، مثل 13 و14 و15. "
                                                      "مكان الحلقة الناقصة يبقى فارغا.")
        self.renumber.toggled.connect(self.changed)
        self.start = stepper(0, 9999, 1, "رقم أول حلقة")
        self.renumber.toggled.connect(self.start.setEnabled)
        self.start.setEnabled(False)
        self.start.setFixedWidth(108)
        again.addWidget(self.renumber, 1)
        again.addWidget(self.start)
        v.addLayout(again)

        v = options_page("sequence")
        self.base = edit("اسم المجلد", "الاسم الأساسي")
        v.addWidget(field("الاسم الأساسي", self.base))
        order, self.order = toggles("حسب الاسم", "حسب تاريخ التعديل")
        v.addWidget(field("ترتيب الملفات", order, 2))
        two = QHBoxLayout()
        two.setSpacing(12)
        self.seq_start = stepper(0, 99999, 1, "أول رقم")
        self.seq_digits = stepper(1, 6, 2, "خانات الرقم")
        two.addWidget(field("أول رقم", self.seq_start))
        two.addWidget(field("خانات الرقم", self.seq_digits))
        v.addLayout(two)

        v = options_page("clean")
        v.addWidget(label("أقوى من الترتيب التلقائي: يحذف من كل ملف ما بين القوسين في أول الاسم ووسوم الجودة والصوت، ولا يغيّر الأرقام.", "muted", wrap=True))

        rule()
        self.recursive = Toggle("المجلدات الفرعية أيضا")
        self.folders = Toggle("أعد تسمية المجلدات نفسها")
        self.seasons = Toggle("انقل الحلقات إلى مجلد لكل موسم", tip="مثل Season 01. الحلقات الخاصة في Season 00.")
        self.recursive.setChecked(True)
        self.folders.setChecked(True)
        for b in (self.recursive, self.folders, self.seasons):
            b.toggled.connect(self.changed)
            col.addWidget(b)
        col.addStretch(1)
        return area

    def make_drop(self):
        page = QWidget(objectName="page")
        col = QVBoxLayout(page)
        col.setContentsMargins(48, 24, 48, 24)
        col.setSpacing(8)
        col.addStretch(1)
        col.addWidget(label("أفلت مجلدا هنا", "h1"), 0, CENTER)
        text = label("يرتب أسماء الملفات والمجلدات من أي نوع: مستندات وصور ودروس ومقاطع. ترى الأسماء الجديدة قبل تطبيقها.",
                     "body", wrap=True)
        text.setAlignment(CENTER)
        col.addWidget(text)
        col.addSpacing(8)
        b = QPushButton("اختر مجلدا", objectName="primary")
        b.clicked.connect(self.choose)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        col.addWidget(b, 0, CENTER)
        col.addSpacing(24)
        card = QFrame(objectName="card")
        card.setMaximumWidth(760)
        grid = QGridLayout(card)
        grid.setContentsMargins(24, 12, 24, 12)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(0)
        grid.setColumnStretch(1, 5)
        grid.setColumnStretch(2, 4)
        for n, text in enumerate(("", "قبل", "بعد")):
            w = label(text, "muted")
            w.setAlignment(ABS_LEFT)
            w.setFixedHeight(26)
            grid.addWidget(w, 0, n)
        for n, (_, title, _t, before, after) in enumerate(MODES):
            line = QFrame(objectName="rule")
            line.setFixedHeight(1)
            grid.addWidget(line, n * 2 + 1, 0, 1, 3)
            for c, (text, name) in enumerate(((title, "modename"), (before, "monomuted"), (after, "mono"))):
                w = label(text, name)
                w.setFixedHeight(36)
                if c:
                    w.setLayoutDirection(LTR)
                    w.setAlignment(ABS_LEFT)
                grid.addWidget(w, n * 2 + 2, c)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(card, 100)
        row.addStretch(1)
        col.addLayout(row)
        col.addStretch(1)
        return page

    def make_message(self):
        page = QWidget(objectName="page")
        col = QVBoxLayout(page)
        col.setContentsMargins(48, 24, 48, 24)
        col.setSpacing(8)
        col.addStretch(2)
        self.msg_title = label("", "h1")
        self.msg_text = label("", "body", wrap=True)
        self.msg_text.setAlignment(CENTER)
        self.msg_bar = Bar()
        self.msg_bar.setFixedWidth(240)
        self.msg_button = QPushButton()
        self.msg_action = None
        self.msg_button.clicked.connect(lambda: self.msg_action())
        col.addWidget(self.msg_title, 0, CENTER)
        col.addWidget(self.msg_text)
        col.addSpacing(12)
        col.addWidget(self.msg_bar, 0, CENTER)
        col.addWidget(self.msg_button, 0, CENTER)
        col.addStretch(3)
        return page

    def make_table(self):
        page = QWidget(objectName="page")
        col = QVBoxLayout(page)
        col.setContentsMargins(24, 16, 24, 16)
        col.setSpacing(12)
        self.banner = QFrame(objectName="banner")
        v = QVBoxLayout(self.banner)
        v.setContentsMargins(16, 10, 16, 12)
        v.setSpacing(2)
        self.banner_title = label("", "bannertitle")
        self.banner_text = label("", "body", wrap=True)
        v.addWidget(self.banner_title)
        v.addWidget(self.banner_text)
        col.addWidget(self.banner)
        row = QHBoxLayout()
        row.setSpacing(4)
        self.filters = QButtonGroup(self)
        for n in range(3):
            b = QPushButton(objectName="segment", checkable=True)
            self.filters.addButton(b, n)
            row.addWidget(b)
        self.filters.button(0).setChecked(True)
        self.filters.idToggled.connect(lambda _, on: on and self.reload())
        row.addStretch(1)
        self.hint = label("انقر الاسم الجديد مرتين لتعديله", "muted")
        row.addWidget(self.hint)
        col.addLayout(row)
        self.table = Table(self.model)
        self.none = label("لا توجد ملفات في هذا العرض.", "body")
        self.none.setAlignment(CENTER)
        col.addWidget(self.table, 1)
        col.addWidget(self.none, 1)
        return page

    def make_footer(self):
        f = QFrame(objectName="footer")
        f.setFixedHeight(64)
        row = QHBoxLayout(f)
        row.setContentsMargins(24, 0, 24, 0)
        row.setSpacing(12)
        self.summary = label()
        self.summary.setTextFormat(Qt.TextFormat.RichText)
        self.bar = Bar()
        self.bar.setFixedWidth(200)
        self.note = label("", "muted")
        self.undo_button = QPushButton("تراجع عن آخر عملية")
        self.undo_button.clicked.connect(self.undo)
        self.apply_button = QPushButton(objectName="primary")
        self.apply_button.clicked.connect(self.apply)
        self.apply_button.setCursor(Qt.CursorShape.PointingHandCursor)
        row.addWidget(self.summary)
        row.addWidget(self.bar)
        row.addStretch(1)
        row.addWidget(self.note)
        row.addWidget(self.undo_button)
        row.addWidget(self.apply_button)
        return f

    # ---- choosing and scanning

    def mode(self):
        return MODES[self.modes.checkedId()][0]

    def set_mode(self, name):
        self.modes.button([m[0] for m in MODES].index(name)).setChecked(True)

    def options(self):
        mode = self.mode()
        seq = mode == "sequence"
        return engine.Options(
            mode=mode, recursive=self.recursive.isChecked(), rename_folders=self.folders.isChecked(),
            season_folders=self.seasons.isChecked() and mode == "anime",
            title=self.base.text() if seq else self.title.text(), style=("full", "plain", "short")[self.styles.checkedId()],
            season=self.season.value(), renumber=self.renumber.isChecked(),
            start=(self.seq_start if seq else self.start).value(),
            digits=(self.seq_digits if seq else self.digits).value(), by_date=self.order.checkedId() == 1,
            pad=self.pad.isChecked(), episodes=self.episodes.isChecked(), find=self.find.text(),
            replace=self.replacement.text(), prefix=self.prefix.text(), suffix=self.suffix.text(),
            case=("", "lower", "title")[self.case.checkedId()])

    def mode_changed(self):
        for name, page in self.option_pages.items():
            page.setVisible(name == self.mode())
        self.seasons.setVisible(self.mode() == "anime")
        self.edits.clear()
        self.table.scrollToTop()
        self.changed()

    def changed(self, *_):
        if self.root and not self.busy:
            if not self.applied:
                self.banner_after = None  # the message about the last operation has been read
            self.timer.start()

    def choose(self):
        start = os.path.dirname(self.root) if self.root else os.path.expanduser("~")
        path = QFileDialog.getExistingDirectory(self, "اختر مجلدا", start)
        os.chdir(os.path.expanduser("~"))  # the dialog can leave us inside the folder, which would lock it
        if path:
            self.open(path)

    def open(self, path):
        if self.busy:
            return
        path = os.path.abspath(path)
        why = engine.refuse_root(path)
        self.cancel_scan()
        self.checks.clear()
        self.edits.clear()
        self.plan, self.applied, self.banner_after, self.show_tidy = None, False, None, False
        self.model.load(None)
        self.filters.button(0).setChecked(True)
        self.path.set(path)
        if why:
            self.root = ""
            self.message(*REFUSED[why], "اختر مجلدا آخر", self.choose)
            self.update_footer()
            return
        self.root = os.path.realpath(path)
        self.message("أقرأ المجلد", "", busy=True)
        self.scan()

    def cancel_scan(self):
        self.timer.stop()
        if self.job and not self.busy:
            self.job.stop = True
            self.job = None

    def run(self, fn, done, failed, progress):
        self.job = job = Job(fn, self)
        job.done.connect(done)
        job.failed.connect(failed)
        job.progress.connect(progress)
        job.finished.connect(job.deleteLater)
        job.finished.connect(lambda: self.old_jobs.remove(job))
        self.old_jobs.append(job)
        job.start()

    def scan(self):
        self.cancel_scan()
        if self.applied:  # an option changed after a rename: start a fresh preview
            self.applied, self.banner_after = False, None
        root, o = self.root, self.options()
        on = {s for s, c in self.checks.items() if c}
        off = {s for s, c in self.checks.items() if not c}
        edits = dict(self.edits)

        def work(job):
            sc = engine.scan(root, o.recursive, lambda: job.stop, job.tick)
            plan = engine.build(sc, o)
            for i in plan.items:
                if i.src in edits:
                    engine.edit(plan, i, edits[i.src])
            for chosen, value in ((on, True), (off, False)):
                if chosen:
                    engine.check(plan, [i for i in plan.items if i.src in chosen], value)
            return plan
        self.run(work, self.scanned, self.scan_failed, self.scan_progress)
        self.update_footer()

    def scan_progress(self, n, _):
        if self.sender() is self.job and self.msg_bar.isVisible():
            self.msg_text.setText(f"عدد الملفات حتى الآن: {n}")

    def scan_failed(self, text):
        if self.sender() is not self.job:
            return
        self.job, self.plan = None, None
        self.message("تعذرت قراءة المجلد", text, "حاول مرة أخرى", self.scan)
        self.update_footer()

    def scanned(self, plan):
        if self.sender() is not self.job:
            return  # a cancelled scan that finished anyway
        self.job, self.plan = None, plan
        if not any(not i.is_dir for i in plan.items) and not plan.active():
            text = "لا توجد فيه ملفات فيديو أو ترجمة. جرّب الترتيب التلقائي أو اختر مجلدا غيره." \
                if self.mode() == "anime" else "لا توجد فيه ملفات يمكن تسميتها."
            if plan.skipped:
                text += f" تجاوزت {files(plan.skipped)} لأنها مخفية أو تخص برامج أو لم يكتمل تنزيلها."
            self.message("لا يوجد ما يمكن ترتيبه", text, "اختر مجلدا آخر", self.choose)
        elif all(i.status == "same" for i in plan.items) and not self.show_tidy and not self.banner_after \
                and self.mode() != "replace":
            n = sum(not i.is_dir for i in plan.items)
            self.message("كل الأسماء مرتبة", f"فحصت {files(n)} ولا يحتاج أي منها إلى تغيير.", "اعرض الملفات", self.show_files)
        else:
            self.stack.setCurrentIndex(2)
        self.reload()
        self.update_footer()

    def show_files(self):
        self.show_tidy = True
        self.stack.setCurrentIndex(2)

    def message(self, title, text, button="", action=None, busy=False):
        self.msg_title.setText(title)
        self.msg_text.setText(text)
        self.msg_bar.setVisible(busy)
        self.msg_button.setVisible(bool(button))
        self.msg_button.setText(button)
        self.msg_action = action
        self.stack.setCurrentIndex(1)

    # ---- table

    def reload(self):
        self.model.locked = self.applied
        self.model.load(self.plan, ("all", "changed", "attention")[self.filters.checkedId()])
        self.table.setVisible(bool(self.model.rows))
        self.none.setVisible(not self.model.rows)
        self.table.fit()
        self.update_banner()

    def toggle(self, items, on):
        if self.busy or self.applied:
            return
        before = [i.checked for i in self.plan.items]
        self.banner_after = None
        engine.check(self.plan, items, on)
        self.checks.update({i.src: i.checked for i, was in zip(self.plan.items, before) if i.checked != was})
        self.model.refresh()
        self.table.fit()
        self.update_banner()
        self.update_footer()

    def edit(self, item, name):
        if self.busy or self.applied:
            return
        self.banner_after = None
        if engine.edit(self.plan, item, name):
            self.edits[item.src] = os.path.basename(item.dst)
            self.checks.pop(item.src, None)
        self.model.refresh()
        self.table.fit()
        self.update_banner()
        self.update_footer()

    def listed(self):
        """Everything worth counting: a folder counts only when its own name changes."""
        return [i for i in self.plan.items if not i.is_dir or i.changed] if self.plan else []

    def update_banner(self):
        """Banner and filter counts follow the plan."""
        items = self.listed()
        status = [i.status for i in items]
        numbers = (len(items), sum(s in ("ready", "off", "done") for s in status),
                   sum(s in ("attention", "conflict", "failed") for s in status))
        for n, text in enumerate(("الكل", "المتغيرة", "تحتاج نظرك")):
            self.filters.button(n).setText(f"{text}  {numbers[n]}")
        self.hint.setVisible(not self.applied)
        conflicts = status.count("conflict")
        if self.banner_after:
            tone, title, text = self.banner_after
        elif conflicts:
            tone, title = "error", "أسماء متعارضة: " + str(conflicts)
            text = "لن أغيّرها حتى لا يحل ملف محل آخر. عدّل الاسم الجديد، أو ألغ تحديد النسخة التي لا تريدها."
        else:
            self.banner.hide()
            return
        set_prop(self.banner_title, "tone", tone)
        self.banner_title.setText(title)
        self.banner_text.setText(text)
        self.banner_text.setVisible(bool(text))
        self.banner.show()

    def update_footer(self):
        items = self.listed()
        n = len(self.plan.active()) if self.plan and not self.applied else 0
        parts = []
        if self.plan:
            status = [i.status for i in items]
            for keys, word in ((("ready",), "جاهز"), (("done",), "تم"), (("failed",), "تعذّر"),
                               (("conflict",), "تعارض"), (("attention",), "يحتاج نظرك"), (("off",), "غير محدد"),
                               (("same",), "بلا تغيير")):
                k = n if keys == ("ready",) else sum(s in keys for s in status)
                if k:
                    parts.append(f"<span style='color:{STATUS[keys[0]][1]}'>{k} {word}</span>")
        self.summary.setText("&nbsp;&nbsp;&nbsp;".join(parts))
        self.summary.setVisible(not self.busy)
        self.bar.setVisible(self.busy)
        waiting = self.job is not None and not self.busy
        reason = ""
        if self.busy or n:
            pass
        elif waiting:
            reason = "أجهز المعاينة"
        elif not self.root:
            reason = "اختر مجلدا لتبدأ"
        elif not self.applied:
            left = {i.status for i in items}
            reason = ("حل التعارض أولا" if "conflict" in left else "حدد ملفا واحدا على الأقل"
                      if left & {"off", "attention"} else
                      ("لا يوجد اسم مطابق" if self.find.text() else "اكتب ما تبحث عنه أو ما تضيفه")
                      if self.mode() == "replace" else "لا يوجد اسم يحتاج إلى تغيير")
        self.note.setText(reason)
        self.retry = self.applied and any(i.status == "failed" for i in items) and not self.busy and not waiting
        self.apply_button.setText("افحص المجلد من جديد" if self.retry else
                                  f"طبّق التسمية على {n}" if n else "طبّق التسمية")
        self.apply_button.setEnabled((bool(n) or self.retry) and not self.busy and not waiting)
        self.apply_button.setToolTip(reason)
        op = engine.last_operation() if not self.busy else None
        self.undo_button.setEnabled(bool(op) and not waiting)
        self.undo_button.setToolTip(
            f"<p dir='rtl'>{count(op['count'])}، {time.strftime('%Y-%m-%d %H:%M', time.localtime(op['time']))}<br>"
            f"<span dir='ltr'>{html.escape(op['root'])}</span></p>" if op else "لا توجد عملية سابقة")
        for w in (self.side.widget(), self.choose_button):
            w.setEnabled(not self.busy)

    # ---- apply and undo

    def start_work(self, fn, done, text):
        self.cancel_scan()
        self.busy = True
        self.bar.set(0, 0)
        self.run(fn, done, self.work_failed, self.work_progress)
        self.update_footer()
        self.note.setText(text)
        self.work_text = text

    def work_progress(self, value, total):
        self.bar.set(value, total)
        self.note.setText(f"{self.work_text}: {value} من {total}")

    def end_work(self):
        self.busy, self.job = False, None
        if self.close_later:
            self.close()

    def work_failed(self, text):
        self.end_work()
        self.banner_after = ("error", "لم يتغير أي اسم", f"تعذر حفظ سجل التراجع، فتوقفت قبل البدء. {text}")
        self.stack.setCurrentIndex(2)
        self.reload()
        self.update_footer()

    def apply(self):
        if self.retry:
            return self.open(self.root)
        plan = self.plan
        if self.busy or not plan or not plan.active():
            return
        self.table.setFocus()
        self.start_work(lambda job: engine.apply(plan, progress=job.tick), self.applied_done, "أغيّر الأسماء")

    @staticmethod
    def failure_lines(failures):
        lines = [f"\u2066{os.path.basename(p)}\u2069: {REASON.get(c, ('', c))[1]}" for p, c in failures[:3]]
        if len(failures) > 3:
            lines.append(f"والباقي في عرض «تحتاج نظرك»، وعددها كلها {len(failures)}.")
        return "\n".join(lines)

    def applied_done(self, r):
        self.applied = True
        self.root = r.root
        self.path.set(r.root)
        self.checks.clear()
        self.edits.clear()
        if r.failures:
            self.banner_after = ("error", f"تغيّر {r.done} وتعذّر {len(r.failures)}",
                                 self.failure_lines(r.failures) + "\nيمكنك التراجع عما تغيّر، أو إصلاح السبب ثم فحص المجلد من جديد.")
        else:
            self.banner_after = ("ready", f"تمت تسمية {count(r.done)}",
                                 "يمكنك التراجع في أي وقت، حتى بعد إغلاق التطبيق.")
        self.end_work()
        self.stack.setCurrentIndex(2)
        self.reload()
        self.update_footer()

    def undo(self):
        if not self.busy:
            self.start_work(lambda job: engine.undo(progress=job.tick), self.undone, "أعيد الأسماء السابقة")

    def undone(self, r):
        self.end_work()
        if r is None:
            return self.update_footer()
        if r.failures:
            banner = ("error", f"رجع {r.done} وتعذّر {len(r.failures)}",
                      self.failure_lines(r.failures) + "\nأصلح السبب ثم اضغط التراجع مرة أخرى.")
        else:
            text = f"استعدت {count(r.done)}." if r.done else ""
            if r.missing:
                text += f" لم أجد {count(r.missing)}، ربما نقل أو حذف."
            banner = ("ready", "رجعت الأسماء السابقة", text.strip())
        self.open(r.root)
        self.banner_after = banner

    # ---- window events

    def dragEnterEvent(self, e):
        if not self.busy and any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()
            self.veil.setGeometry(self.centralWidget().rect())
            self.veil.raise_()
            self.veil.show()

    def dragLeaveEvent(self, _):
        self.veil.hide()

    def dropEvent(self, e):
        self.veil.hide()
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            e.acceptProposedAction()
            folder = next((p for p in paths if os.path.isdir(p)), os.path.dirname(paths[0]))
            self.open(folder)

    def closeEvent(self, e):
        if self.busy:  # finish the rename first, then close
            self.close_later = True
            self.note.setText("سأغلق بعد أن تنتهي العملية")
            e.ignore()
            return
        self.cancel_scan()
        for job in list(self.old_jobs):
            job.wait()


def make_app(argv):
    app = QApplication(argv)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark)
    app.setLayoutDirection(RTL)
    app.setApplicationName("Rattib")
    app.setFont(font(T.UI_FONTS, 13))
    app.setStyleSheet(T.QSS)
    app.setWindowIcon(QIcon(resource("assets/icon.ico")))
    return app


def wait(app, ready, seconds=60):
    end = time.monotonic() + seconds
    while not ready():
        if time.monotonic() > end:
            raise TimeoutError
        app.processEvents()
        time.sleep(.005)


def selftest(app, folder, report, mode="auto"):
    """Open, apply and undo through the window, and write what happened to a JSON file."""
    def tree(root):
        return sorted(os.path.relpath(os.path.join(d, n), root) for d, a, b in os.walk(root) for n in a + b)

    w = Window()
    w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    w.move(-6000, 0)
    w.show()
    w.set_mode(mode)
    out = {"mode": mode, "before": tree(folder)}
    try:
        w.open(folder)
        wait(app, lambda: w.plan and not w.job)
        out["planned"] = len(w.plan.active())
        w.apply_button.click()
        wait(app, lambda: w.applied and not w.busy)
        out["banner"], out["after"] = w.banner_title.text(), tree(w.root)
        w.grab().save(report + ".png")
        w.undo_button.click()
        wait(app, lambda: not w.busy and w.plan and not w.job and not w.applied)
        out["restored"] = tree(w.root)
        out["ok"] = out["restored"] == out["before"] != out["after"]
    except Exception as e:
        out.update(ok=False, error=repr(e))
    with open(report, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    w.close()
    return 0 if out["ok"] else 1


def main(argv):
    app = make_app(argv[:1])
    if argv[1:2] == ["--selftest"]:
        return selftest(app, os.path.realpath(argv[2]), os.path.abspath(argv[3]), *argv[4:5])
    w = Window()
    w.show()
    if len(argv) > 1 and os.path.isdir(argv[1]):  # a folder dropped on the exe
        w.open(argv[1])
    return app.exec()
