"""Drive the real window through every state and save a PNG of each.

python tests/shots.py SAMPLES_FOLDER PNG_FOLDER
SAMPLES_FOLDER must be new or made by this script: its contents are replaced.
"""
import os
import shutil
import sys
from pathlib import Path

samples, shots = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
os.environ["RATTIB_DATA"] = str(samples / "_journal")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDropEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from PySide6.QtWidgets import QApplication  # noqa: E402

import ui  # noqa: E402

MARK = samples / ".rattib-samples"
if samples.exists() and any(samples.iterdir()) and not MARK.exists():
    sys.exit(f"{samples} was not made by this script")
shutil.rmtree(samples, ignore_errors=True)
shots.mkdir(parents=True, exist_ok=True)
samples.mkdir(parents=True)
MARK.touch()


def make(folder, *names):
    for n in names:
        p = samples / folder / n
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"sample")
    (samples / folder).mkdir(exist_ok=True)
    return str(samples / folder)


anime = make("anime", *(f"[SubsPlease] Frieren - {n:02d} (1080p) [{0xA1B2C300 + n:08X}].mkv" for n in range(1, 13)),
             *(f"[SubsPlease] Frieren - {n:02d} (1080p) [{0xA1B2C300 + n:08X}].ar.srt" for n in range(1, 4)),
             "[SubsPlease] Frieren - NCOP1 (1080p).mkv", "Mob Psycho 100.mkv",
             *(f"Vinland.Saga.S2/Vinland.Saga.S02E{n:02d}.A.Very.Long.Episode.Title.For.Testing.Elision.1080p.WEB-DL.DDP5.1.H.264-GROUP.mkv"
               for n in range(25, 31)),
             *(f"ون بيس/ون بيس الحلقة {n} مترجمة.mp4" for n in (1070, 1071, 1072)))
conflict = make("conflict", "[A] Dandadan - 01 [1080p].mkv", "[B] Dandadan - 01v2 [720p].mkv", "[A] Dandadan - 02.mkv",
                "[A] Dandadan - 03.mkv", "Dandadan - S01E04.mkv", "[A] Dandadan - 04.mkv")
failing = make("failing", *(f"[A] Monster - {n:02d} [480p].mkv" for n in range(1, 9)))
tidy = make("tidy", *(f"Monster - S01E{n:02d}.mkv" for n in range(1, 9)))
photos = make("photos", *(f"IMG_{n} (1).jpg" for n in (7, 8, 9, 10, 11, 100)))
movies = make("movies", "Some.Movie.2019.1080p.BluRay.x265-GRP.mkv", "[Group]_Another_Film_[720p][A1B2C3D4].mkv",
              "Mr. Robot notes.txt")
empty = make("empty")
mixed = make("My_Files", *(f"Lecture_{n}.pdf" for n in (1, 2, 3, 10)), "Lecture_2.docx", "John.Smith.CV.pdf", "Bill (1).pdf",
             "report_2023_01_05.xlsx", "Budget 2023.xlsx", "Windows 7.txt", "Windows 10.txt", "IMG_20230101_120000.jpg",
             *(f"الدرس {n} - شرح.pdf" for n in (1, 2, 11)), *(f"Week {n}/{k}. Topic.mp4" for n in (1, 12) for k in (1, 2, 10)),
             "Videos/Show.S01E02.1080p.WEB-DL.mkv", "Videos/Show.S01E02.1080p.WEB-DL.ar.srt")

app = ui.make_app(sys.argv[:1])
w = ui.Window()
w.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
w.move(-6000, 0)  # drawn by the real Windows platform plugin, without getting in the user's way
w.show()


def pause(ms):  # QTest.qWait keeps the GIL, which would freeze the worker thread
    end = ui.time.monotonic() + ms / 1000
    ui.wait(app, lambda: ui.time.monotonic() > end)


def snap(name):
    pause(80)
    w.grab().save(str(shots / f"{name}.png"))
    print(name)


def opened(path):
    w.open(path)
    ui.wait(app, lambda: w.job is None)


def check_numbers():
    """However narrow the column, the episode number and the extension stay readable."""
    fm = ui.QFontMetrics(ui.name_font("a"))
    for name, number in (("[SubsPlease] Frieren - 07 (1080p) [A1B2C307].ar.srt", "07"), ("Mob Psycho 100 - 03 [BD].mkv", "03"),
                         ("Vinland.Saga.S02E25.A.Very.Long.Title.1080p.WEB-DL.mkv", "E25"), ("A Show S02E02 [1080p].mkv", "E02"),
                         ("[Group] A Very Long Title That Never Ends At All - 12.5 [1080p].mkv", "12.5")):
        for width in range(130, 500, 10):
            short = ui.elide(fm, name, width)
            assert number in short and short.endswith(name[-4:]) and fm.horizontalAdvance(short) <= width, (short, width)


def settled():
    ui.wait(app, lambda: not w.busy and w.job is None and not w.timer.isActive())


check_numbers()
w.resize(960, 620)
snap("00_no_folder_minimum")
w.resize(1180, 760)
snap("01_no_folder")
mime = QMimeData()
mime.setUrls([QUrl.fromLocalFile(anime)])
app.sendEvent(w, QDragEnterEvent(QPoint(400, 300), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton,
                                 Qt.KeyboardModifier.NoModifier))
snap("01b_dragging")
app.sendEvent(w, QDropEvent(QPointF(400, 300), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier))
settled()
assert w.root == anime, w.root
opened(empty)
snap("02_empty")
opened(mixed)
snap("02b_auto")
w.table.scrollToBottom()
snap("02c_auto_end")
w.resize(960, 620)
snap("02d_auto_minimum")
w.resize(1180, 760)
w.set_mode("replace")
settled()
snap("02e_replace_blank")
w.find.setText("lecture")
w.replacement.setText("محاضرة")
w.suffix.setText(" - 2023")
w.case.button(2).setChecked(True)
settled()
snap("02f_replace")
w.resize(960, 620)
snap("02g_replace_minimum")
w.resize(1180, 760)
w.find.clear(), w.replacement.clear(), w.suffix.clear(), w.case.button(0).setChecked(True)
w.set_mode("anime")
real_scan = ui.engine.scan


def slow_scan(root, recursive, cancelled, progress):
    out = real_scan(root, recursive, cancelled, progress)
    for n in range(0, 480, 4):
        progress(n)
        ui.time.sleep(.01)
    return out


ui.engine.scan = slow_scan
w.open(anime)
pause(700)
snap("03_scanning")
ui.engine.scan = real_scan
opened(anime)
snap("04_preview")
w.table.scrollToBottom()
snap("04b_preview_end")
w.table.scrollToTop()
w.table.setFocus()
w.table.selectRow(3)
w.table.edit(w.model.index(3, 2))
snap("05_editing")
w.table.setFocus()
w.filters.button(2).click()
snap("06_filter_attention")
w.filters.button(1).click()
w.seasons.click()
w.renumber.click()
settled()
snap("07_season_folders_renumbered")
w.seasons.click()
w.renumber.click()
settled()
w.filters.button(0).click()
real_move = ui.engine._move


def slow_move(a, b):
    ui.time.sleep(.04)
    real_move(a, b)


ui.engine._move = slow_move
w.apply_button.click()
pause(600)
snap("08_applying")
ui.engine._move = real_move
settled()
snap("09_applied")
w.undo_button.click()
settled()
snap("10_undone")
opened(conflict)
snap("11_conflicts")
drop = next(i for i in w.plan.items if "01v2" in i.src)
w.toggle([drop], False)
snap("11b_one_conflict_resolved")
w.digits.spin.setValue(3)
settled()
assert not next(i for i in w.plan.items if "01v2" in i.src).checked  # the choice survives a new preview
w.digits.spin.setValue(2)
settled()
opened(tidy)
snap("12_all_tidy")
w.open(anime)  # a scan that is replaced at once must not show its result
w.open(tidy)
settled()
pause(200)
assert w.plan.root == tidy and not w.old_jobs, (w.plan.root, w.old_jobs)
w.msg_button.click()
snap("13_all_tidy_files")
opened(failing)
with open(os.path.join(failing, "[A] Monster - 03 [480p].mkv"), "rb"), \
        open(os.path.join(failing, "[A] Monster - 06 [480p].mkv"), "rb"):
    w.apply_button.click()
    settled()
snap("14_failed_partway")
w.apply_button.click()  # now reads "scan again"
settled()
snap("14b_after_rescan")
w.undo_button.click()
settled()
w.set_mode("sequence")
w.base.setText("رحلة الصيف")
opened(photos)
snap("15_sequence")
w.set_mode("clean")
opened(movies)
snap("16_clean")
opened("C:\\Windows")
snap("17_refused")
w.set_mode("anime")
opened(anime)
w.resize(960, 620)
snap("18_minimum_size")
w.table.scrollToBottom()
snap("18b_minimum_size_end")
w.table.scrollToTop()
w.resize(1180, 760)
QApplication.setActiveWindow(w)  # focus inside the app only; the user's own window stays in front
w.modes.button(4).setFocus()
QTest.mouseMove(w.table.viewport(), QPoint(200, 120))
snap("19_focus_mode_hover_row")
w.table.setFocus()
w.table.selectRow(4)
w.table.setCurrentIndex(w.model.index(4, 1))
snap("20_focus_table")
w.apply_button.setFocus()
w.season.spin.setFocus()
snap("21_focus_stepper")
w.apply_button.setFocus()
snap("22_focus_primary")
w.close()
