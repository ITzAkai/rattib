import ctypes
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import engine
from engine import Options, apply, build, clean_name, natural_key, parse, sanitize, scan, split_name, undo


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(os.path.realpath(tmp.name)) / "Show"
        self.log = str(self.root.parent / "journal")
        self.root.mkdir()

    def make(self, *names):
        for n in names:
            p = self.root / n
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(n, encoding="utf-8")  # the content remembers the original name

    def tree(self, root=None):
        root = Path(root or self.root)
        return {str(p.relative_to(root)).replace("\\", "/"): p.read_text(encoding="utf-8")
                for p in root.rglob("*") if p.is_file()}

    def plan(self, **o):
        o.setdefault("rename_folders", False)
        o.setdefault("mode", "anime")
        o = Options(**o)
        return build(scan(str(self.root), o.recursive), o)

    def names(self, plan):
        """{old: new} for everything that would be renamed."""
        return {os.path.relpath(i.src, self.root).replace("\\", "/"):
                os.path.relpath(i.dst, self.root).replace("\\", "/") for i in plan.active()}

    def status(self, plan, name):
        return next((i.status, i.problem or i.doubt) for i in plan.items if os.path.basename(i.src) == name)

    def roundtrip(self, plan):
        """Apply, check no content was lost, undo, check everything is back. Returns the applied tree."""
        before = self.tree()
        want = self.names(plan)
        r = apply(plan, self.log)
        self.assertEqual(r.failures, [])
        after = self.tree(r.root)
        self.assertEqual(sorted(after.values()), sorted(before.values()))
        for old, new in want.items():
            if old in before and r.root == str(self.root) and not any(i.is_dir for i in plan.active()):
                self.assertEqual(after[new], before[old])
        u = undo(self.log)
        self.assertEqual((u.failures, u.missing, u.done), ([], 0, r.done))
        self.assertEqual(self.tree(), before)
        return after


class Parsing(unittest.TestCase):
    def check(self, name, kind, title="", season=None, ep=None, end=None, label=None):
        p = parse(split_name(name)[0])
        self.assertEqual((p.kind, p.title, p.season, p.ep, p.end), (kind, title, season, ep, end), name)
        if label is not None:
            self.assertEqual(p.label, label)

    def test_fansub(self):
        self.check("[Group] Title - 05 (1080p) [A1B2C3D4].mkv", "episode", "Title", None, 5)
        self.check("Title S2 - 03v2.mkv", "episode", "Title", 2, 3)
        self.check("[Group][Title Name][05][1080p].mkv", "episode", "Title Name", None, 5)
        self.check("[TaigaSubs]_Toradora!_(2008)_-_01v2_-_Tiger_and_Dragon_[1280x720_H.264_FLAC][1234ABCD].mkv",
                   "episode", "Toradora! (2008)", None, 1)

    def test_scene(self):
        self.check("Title.S02E03.1080p.x265.mkv", "episode", "Title", 2, 3)
        self.check("Show.2019.S01E02.WEB-DL.mkv", "episode", "Show (2019)", 1, 2)
        self.check("Show 2x05.mkv", "episode", "Show", 2, 5)

    def test_worded(self):
        self.check("Title Episode 12.mkv", "episode", "Title", None, 12)
        self.check("Title EP07.mkv", "episode", "Title", None, 7)
        self.check("One Piece E1071.mkv", "episode", "One Piece", None, 1071)

    def test_arabic(self):
        self.check("ناروتو الحلقة ٥.mkv", "episode", "ناروتو", None, 5)
        self.check("ون بيس الموسم الثاني الحلقة ١٢ مترجمة.mkv", "episode", "ون بيس", 2, 12)
        self.check("هجوم العمالقة الحلقة الأولى.mp4", "episode", "هجوم العمالقة", None, 1)

    def test_bare(self):
        self.check("05.mkv", "episode", "", None, 5)
        self.check("05 - The Name.mkv", "episode", "", None, 5)

    def test_multi_and_half(self):
        self.check("Title S01E01-E02.mkv", "episode", "Title", 1, 1, 2)
        self.check("Title.S01E01E02.1080p.mkv", "episode", "Title", 1, 1, 2)
        self.check("Title - 01-02 [720p].mkv", "episode", "Title", None, 1, 2)
        self.check("Title - 12.5 [1080p].mkv", "episode", "Title", None, 12.5)
        self.check("Title.E12.5.1080p.mkv", "episode", "Title", None, 12.5)
        self.check("Title.S01E05.5.Centimeters.1080p.mkv", "episode", "Title", 1, 5)

    def test_not_episodes(self):
        self.check("[G] Title - OVA2 [BD 1080p].mkv", "special", "Title", label="OVA2")
        self.check("[G] Title OVA - 01.mkv", "special", "Title", label="OVA 01")
        self.check("Title SP1.mkv", "special", "Title", label="SP1")
        self.check("[G] Title - NCOP1 [BD].mkv", "special", "Title", label="NCOP1")
        self.check("Title NCED EP12.mkv", "special", "Title", label="NCED EP12")
        self.check("Naruto Movie 2 - Bonds (2005).mkv", "movie", "Naruto Movie 2 - Bonds (2005)")

    def test_tags_are_not_episodes(self):
        for tag in ("1080p", "1920x1080", "2160p", "x265", "H.264", "10bit", "DDP5.1", "AAC2.0", "FLAC 5.1", "7.1",
                    "2017", "23.976fps", "350MB", "[1080]", "[A1B2C3D4]", "[20201234]"):
            self.assertEqual(parse(f"Some Story {tag}").kind, "unknown", tag)
            self.assertEqual(parse(f"Show - 05 {tag}").ep, 5, tag)
        self.check("Blade.Runner.2049.2017.1080p.BluRay.x264-GRP.mkv", "unknown", "Blade Runner 2049 (2017)")
        self.check("Show 05 1080.mkv", "episode", "Show", None, 5)

    def test_numbers_in_titles(self):
        self.check("Mob Psycho 100 - 03.mkv", "episode", "Mob Psycho 100", None, 3)
        self.check("[G] Mob Psycho 100 S2 - 03 [1080p].mkv", "episode", "Mob Psycho 100", 2, 3)
        self.check("86 - 01.mkv", "episode", "86", None, 1)
        self.check("91 Days 05.mkv", "episode", "91 Days", None, 5)
        self.check("Special A - 05.mkv", "episode", "Special A", None, 5)
        self.assertFalse(parse("Mob Psycho 100").sure)

    def test_split_name(self):
        self.assertEqual(split_name("Show - 05.ar.srt"), ("Show - 05", ".ar", ".srt"))
        self.assertEqual(split_name("Show.en.forced.ass"), ("Show", ".en.forced", ".ass"))
        self.assertEqual(split_name("Show - 05 [ar].srt"), ("Show - 05", ".ar", ".srt"))
        self.assertEqual(split_name("a.7z.001"), ("a", "", ".7z.001"))
        self.assertEqual(split_name("a.part2.rar"), ("a", "", ".part2.rar"))
        self.assertEqual(split_name("Show.S01E05"), ("Show.S01E05", "", ""))
        self.assertEqual(split_name("Show - 12.5"), ("Show - 12.5", "", ""))

    def test_clean(self):
        for old, new in {
            "[Group] My.Show.Name [1080p][A1B2C3D4]": "My Show Name",
            "Some_Movie_2019_1080p_BluRay_x264-GRP": "Some Movie (2019)",
            "Evangelion 1.0 You Are (Not) Alone [1080p]": "Evangelion 1.0 You Are (Not) Alone",
            "App-1.2.3": "App-1.2.3", "Mr. Robot": "Mr. Robot", "Charlotte's Web": "Charlotte's Web",
            "[1080p]": "[1080p]",
        }.items():
            self.assertEqual(clean_name(old), new)
            self.assertEqual(clean_name(new), new)

    def test_sanitize(self):
        self.assertEqual(sanitize('Re: Zero <a>/b? "c"* '), "Re - Zero a-b 'c'")
        self.assertEqual(sanitize("Name... "), "Name")
        for bad in ("CON", "nul", "com1", "LPT9", "aux.tar"):
            self.assertEqual(sanitize(bad), "_" + bad)
        self.assertEqual(sanitize("Console"), "Console")
        self.assertEqual(sanitize("a\x07b\n"), "ab")

    def test_natural_sort(self):
        self.assertEqual(sorted(["e10", "e2", "e٣", "E1"], key=natural_key), ["E1", "e2", "e٣", "e10"])


class General(Case):
    """The automatic and the find-and-replace modes on ordinary folders."""

    def auto(self, *names, **o):
        self.make(*names)
        p = self.plan(**dict(dict(mode="auto", rename_folders=True), **o))
        return self.names(p), p

    def same(self, *names):
        got, p = self.auto(*names)
        self.assertEqual(got, {})
        self.assertEqual({i.status for i in p.items}, {"same"})

    def test_course(self):
        got, p = self.auto("Lecture_1.pdf", "Lecture_2.pdf", "lecture 10.pdf", "Lecture_2.docx", "Week 1/1. Intro.mp4",
                           "Week 1/2. Setup.mp4", "Week 1/10. End.mp4", "Week 12/a.pdf")
        self.assertEqual(got, {
            "Lecture_1.pdf": "Lecture 01.pdf", "Lecture_2.pdf": "Lecture 02.pdf", "Lecture_2.docx": "Lecture 02.docx",
            "Week 1/1. Intro.mp4": "Week 1/01. Intro.mp4", "Week 1/2. Setup.mp4": "Week 1/02. Setup.mp4",
            "Week 1": "Week 01"})
        self.assertIn("Week 01/02. Setup.mp4", self.roundtrip(p))

    def test_arabic_series(self):
        got, _ = self.auto("الدرس ١.pdf", "الدرس ٢.pdf", "الدرس ١٠.pdf", "الفصل 1.docx", "الفصل ١٢.docx")
        self.assertEqual(got, {"الدرس ١.pdf": "الدرس ٠١.pdf", "الدرس ٢.pdf": "الدرس ٠٢.pdf",
                               "الفصل 1.docx": "الفصل 01.docx", "الفصل ١٢.docx": "الفصل 12.docx"})

    def test_bare_numbers_and_two_levels(self):
        got, _ = self.auto("1.pdf", "2.pdf", "10.pdf", "c/Chapter 1 Lesson 2.pdf", "c/Chapter 2 Lesson 11.pdf")
        self.assertEqual(got, {"1.pdf": "01.pdf", "2.pdf": "02.pdf",
                               "c/Chapter 1 Lesson 2.pdf": "c/Chapter 1 Lesson 02.pdf"})

    def test_padding_can_be_off(self):
        self.assertEqual(self.auto("a_1.pdf", "a_10.pdf", pad=False)[0], {"a_1.pdf": "a 1.pdf", "a_10.pdf": "a 10.pdf"})

    def test_keeps_meaning(self):
        self.same("_Archive/a.txt", "_notes.txt", "example.com.pdf", "IMG_4471.jpg", "IMG_20230101_120000.jpg", "DSC_0009.JPG", "DSC_0010.JPG", "Screenshot_2023-01-05-12.png",
                  "WhatsApp Image 2023-01-05 at 1.02.03 PM.jpeg", "20230105_123456.mp4", "INV-2023-001.pdf", "CS_101.pdf",
                  "app v1.2.10.zip", "app v1.2.9.zip", "Plan v2.docx", "Plan v10.docx", "Budget 2023.xlsx",
                  "2023-01-05 Notes.txt", "Mr. Smith.docx", "Node.js guide.pdf", "state-of-the-art.pdf", "[Draft] Plan.docx",
                  "Top 5 tips.pdf", "Top 10 songs.pdf", "pages 1-9.pdf", "pages 10-19.pdf", "5mm.stl", "10mm.stl",
                  "3f2504e0-4f89-11d3-9a0c-0305e82c3301.dat", "DVD list.xlsx", "MP3 guide.pdf")

    def test_separators_and_junk(self):
        got, _ = self.auto("John.Smith.CV.pdf", "meeting__notes_final .docx", "[www.site.com] Big_Book.pdf",
                           "Calculus (z-lib.org).pdf", "My%20Summer%20Plan.txt", "report_2023_01_05.pdf", "Song_Name [320kbps].mp3")
        self.assertEqual(set(got.values()), {"John Smith CV.pdf", "meeting notes final.docx", "Big Book.pdf", "Calculus.pdf",
                                             "My Summer Plan.txt", "report 2023-01-05.pdf", "Song Name.mp3"})

    def test_copy_leftovers(self):
        got, p = self.auto("Bill (1).pdf", "Plan - Copy.docx", "Copy of Map.png", "خطة - نسخة.docx", "Old.pdf", "Old (1).pdf",
                           "Trip (1).jpg", "Trip (2).png", "Folder (1)/a.txt")
        self.assertEqual(got, {"Bill (1).pdf": "Bill.pdf", "Plan - Copy.docx": "Plan.docx", "Copy of Map.png": "Map.png",
                               "خطة - نسخة.docx": "خطة.docx", "Folder (1)": "Folder"})
        self.roundtrip(p)

    def test_unsure_series_needs_attention(self):
        got, p = self.auto("Windows 7.txt", "Windows 10.txt")
        self.assertEqual(got, {})
        self.assertEqual(self.status(p, "Windows 7.txt"), ("attention", "series"))

    def test_titles_that_start_with_a_number(self):
        got, _ = self.auto("1 Night.mp4", "2 Guns.mp4", "3 Idiots.mp4", "12 Angry Men.mp4")
        self.assertEqual(got, {})
        got, _ = self.auto(*(f"c/{n} Topic {chr(64 + n)}.pdf" for n in range(1, 11)))
        self.assertEqual(got["c/2 Topic B.pdf"], "c/02 Topic B.pdf")

    def test_videos(self):
        got, _ = self.auto("tv/Show.S01E02.1080p.mkv", "tv/Show.S01E02.1080p.ar.srt", "tv/[G] Other - 03 [1080p].mkv",
                           "Some.Movie.2019.1080p.x265-GRP.mkv", "course/Python - 1.mp4", "course/Python - 10.mp4",
                           "home/VID_20230101_120000.mp4", "home/Birthday_2023.mp4")
        self.assertEqual(got, {
            "tv/Show.S01E02.1080p.mkv": "tv/Show - S01E02.mkv", "tv/Show.S01E02.1080p.ar.srt": "tv/Show - S01E02.ar.srt",
            "tv/[G] Other - 03 [1080p].mkv": "tv/Other - S01E03.mkv",
            "Some.Movie.2019.1080p.x265-GRP.mkv": "Some Movie (2019).mkv",
            "course/Python - 1.mp4": "course/Python - 01.mp4", "home/Birthday_2023.mp4": "home/Birthday 2023.mp4"})
        self.assertNotIn("tv/Show - S01E02.mkv", self.auto(episodes=False)[0].values())

    def test_linked_files_stay(self):
        self.same("my_script.py", "saved_page.html", "saved_page_files/some_image.png", "site_x/style.css", "site_x/my_logo.png",
                  "site_x/img/big_photo.png", "Album/my_song.mp3", "Album/list.cue")

    def test_auto_is_stable(self):
        self.auto("Lecture_1.pdf", "Lecture_10.pdf", "Bill (1).pdf", "x_y/a.b.c.txt", "Show.S01E02.720p.mkv", "My.Movie.2010.720p.mkv",
                  "الدرس ١.pdf", "الدرس ١٠.pdf", "[www.a.com] b_c.zip")
        r = apply(self.plan(mode="auto", rename_folders=True), self.log)
        self.assertTrue(r.done)
        self.assertEqual(self.names(self.plan(mode="auto", rename_folders=True)), {})

    def replaced(self, stem, **o):
        return engine.replace_name(stem, Options(mode="replace", **o))

    def test_replace(self):
        self.assertEqual(self.replaced("Report DRAFT a.b", find="draft", replace="final"), "Report final a.b")
        self.assertEqual(self.replaced("a+b (1)", find="+", replace=r"\1"), "a-1b (1)")
        self.assertEqual(self.replaced("x", prefix="2024 ", suffix=" - old"), "2024 x - old")
        self.assertEqual(self.replaced("HELLO WORLD", case="title"), "Hello World")
        self.assertEqual(self.replaced("the USA report 1080p, don't", case="title"), "The USA Report 1080p, Don't")
        self.assertEqual(self.replaced("My File درس", case="lower"), "my file درس")
        self.assertEqual(self.replaced("draft", find="draft"), "")

    def test_replace_plan(self):
        self.make("a txt.txt", "txt.txt", "MIX.JPG", "sub txt/b.ar.srt")
        p = self.plan(mode="replace", find="txt", replace="", suffix="!", case="lower", rename_folders=True)
        self.assertEqual(self.names(p), {"a txt.txt": "a !.txt", "MIX.JPG": "mix!.JPG", "sub txt/b.ar.srt": "sub txt/b!.ar.srt",
                                         "sub txt": "sub !", ".": "../show!"})
        self.assertEqual(self.status(p, "txt.txt"), ("attention", "empty"))
        self.assertEqual(self.names(self.plan(mode="replace")), {})


class Planning(Case):
    def test_anime_and_sidecars(self):
        self.make("[G] Title - 05 (1080p) [A1B2C3D4].mkv", "[G] Title - 05 (1080p) [A1B2C3D4].ar.srt",
                  "[G] Title - 05 (1080p) [A1B2C3D4].nfo", "[G] Title - 05 (1080p) [A1B2C3D4]-thumb.jpg",
                  "Title 05.en.forced.ass", "notes.txt")
        p = self.plan()
        self.assertEqual(set(self.names(p).values()), {
            "Title - S01E05.mkv", "Title - S01E05.ar.srt", "Title - S01E05.nfo", "Title - S01E05-thumb.jpg",
            "Title - S01E05.en.forced.ass"})
        self.roundtrip(p)

    def test_idempotent(self):
        self.make("Title S2 - 03v2.mkv", "[G] Title - 12.5.mkv", "Title S01E01-E02.mkv", "[G] Title - OVA2 [BD].mkv",
                  "Title - NCOP1 [720p].mkv", "[X] Some Movie Movie 3 (2010) [1080p].mkv", "Title 07.mkv", "09.mkv")
        for style in ("full", "plain", "short"):
            with self.subTest(style):
                p = self.plan(style=style)
                apply(p, self.log)
                again = self.plan(style=style)
                self.assertEqual(self.names(again), {})
                undo(self.log)

    def test_title_from_folder(self):
        self.make("[G] Other Show (1080p)/Season 2/05.mkv", "Season 3/Episode 4.mkv", "OVA/01.mkv", "Specials/02.mkv")
        self.assertEqual(self.names(self.plan()), {
            "[G] Other Show (1080p)/Season 2/05.mkv": "[G] Other Show (1080p)/Season 2/Other Show - S02E05.mkv",
            "Season 3/Episode 4.mkv": "Season 3/Show - S03E04.mkv",
            "OVA/01.mkv": "OVA/Show - OVA 01.mkv",
            "Specials/02.mkv": "Specials/Show - S00E02.mkv"})

    def test_no_title(self):
        self.make("Downloads/05.mkv")
        p = self.plan()
        self.assertEqual(self.status(p, "05.mkv"), ("attention", "no_title"))
        self.assertEqual(list(self.names(self.plan(title="Naruto")).values()), ["Downloads/Naruto - S01E05.mkv"])

    def test_guess_needs_siblings(self):
        self.make("a/Mob Psycho 100.mkv", "b/Show 1.mkv", "b/Show 2.mkv")
        p = self.plan()
        self.assertEqual(self.status(p, "Mob Psycho 100.mkv"), ("attention", "guess"))
        self.assertEqual(self.status(p, "Show 1.mkv")[0], "ready")

    def test_long_show_width(self):
        self.make("One Piece - 7.mkv", "One Piece - 1071.mkv")
        self.assertEqual(set(self.names(self.plan()).values()), {"One Piece - S01E0007.mkv", "One Piece - S01E1071.mkv"})

    def test_renumber_per_season(self):
        self.make("T S1 - 01.mkv", "T S1 - 02.mkv", "T S2 - 13.mkv", "T S2 - 13.ar.srt", "T S2 - 14.5.mkv",
                  "T S2 - 16.mkv", "T - OVA 3.mkv")
        p = self.plan(renumber=True)
        self.assertEqual(set(self.names(p).values()), {
            "T - S01E01.mkv", "T - S01E02.mkv", "T - S02E01.mkv", "T - S02E01.ar.srt", "T - S02E02.5.mkv",
            "T - S02E04.mkv"})
        self.assertIn("T - S02E13.mkv", self.names(self.plan()).values())
        self.roundtrip(p)

    def test_season_folders(self):
        self.make("T S1 - 01.mkv", "T S2 - 01.mkv", "T S2 - 01.ar.srt", "T - OVA.mkv", "S2/T S2 - 02.mkv")
        p = self.plan(season_folders=True)
        self.assertEqual(self.names(p)["T S1 - 01.mkv"], "Season 01/T - S01E01.mkv")
        self.assertEqual(self.names(p)["T S2 - 01.ar.srt"], "S2/T - S02E01.ar.srt")  # existing folder is used
        self.assertEqual(self.names(p)["T - OVA.mkv"], "Season 00/T - OVA.mkv")
        self.assertEqual(self.names(p)["S2/T S2 - 02.mkv"], "S2/T - S02E02.mkv")
        self.roundtrip(p)
        self.assertFalse((self.root / "Season 01").exists())  # undo removes folders it made

    def test_season_folders_two_shows(self):
        self.make("A - 01.mkv", "B - 01.mkv")
        self.assertEqual(set(self.names(self.plan(season_folders=True)).values()),
                         {"A/Season 01/A - S01E01.mkv", "B/Season 01/B - S01E01.mkv"})

    def test_sequence(self):
        self.make("x10.jpg", "x2.jpg", "x1.jpg", "x1.txt")
        p = self.plan(mode="sequence", title="Trip", digits=3)
        self.assertEqual(self.names(p), {"x1.jpg": "Trip 001.jpg", "x1.txt": "Trip 001.txt", "x2.jpg": "Trip 002.jpg",
                                         "x10.jpg": "Trip 003.jpg"})
        for n, t in (("x10.jpg", 1000), ("x2.jpg", 3000), ("x1.jpg", 2000), ("x1.txt", 2000)):
            os.utime(self.root / n, (t, t))
        self.assertEqual(self.names(self.plan(mode="sequence", by_date=True, start=5))["x10.jpg"], "Show 05.jpg")
        self.roundtrip(p)

    def test_folders_deepest_first(self):
        self.make("[G] A.B [1080p]/[G] C_D [720p]/[G] T - 01 [720p].mkv", "[G] A.B [1080p]/x_y.txt")
        p = self.plan(mode="clean", rename_folders=True)
        self.assertEqual(set(self.roundtrip(p)), {"A B/C D/T - 01.mkv", "A B/x y.txt"})

    def test_root_folder_renamed(self):
        self.root = self.root.rename(self.root.with_name("[G] My Show [1080p]"))
        self.make("[G] My Show - 01 [1080p].mkv")
        p = self.plan(rename_folders=True)
        self.assertEqual(set(self.roundtrip(p)), {"My Show - S01E01.mkv"})

    def test_anime_leaves_other_folders_alone(self):
        self.make("my_notes/a_b.txt", "[G] T_X/[G] T - 01.mkv", "web_app/package.json", "web_app/a_b.txt")
        self.assertEqual(self.names(self.plan(rename_folders=True)), {
            "[G] T_X": "T X", "[G] T_X/[G] T - 01.mkv": "[G] T_X/T - S01E01.mkv"})
        self.assertNotIn("web_app/a_b.txt", self.names(self.plan(mode="clean", rename_folders=True)))

    def test_random_folders(self):
        """Any mix of names and options: the preview is exactly what happens, nothing is lost, undo restores all."""
        rnd = random.Random(5)
        folders = ["", "S1/", "Season 2/", "[G] A_B [1080p]/", "[G] A_B [1080p]/S2/", "A B/", "OVA/", "Specials/", "x.y/z_w/"]
        stems = ["[G] A - {}", "a - {}", "A.S02E{}.1080p", "{}", "A - S01E{}", "A {}", "B_{}_[720p]", "الحلقة {}", "A OVA {}", "Lecture_{}",
                 "Notes ({})", "Copy of x {}",
                 "A - {}v2", "a_{}"]
        for n in range(90):
            self.root = self.root.parent / f"r{n}" / rnd.choice(["Show", "[G] My_Show [BD]"])
            self.root.mkdir(parents=True)
            self.make(*{rnd.choice(folders) + rnd.choice(stems).format(rnd.choice(["01", "2", "3", "12.5", "14"]))
                        + rnd.choice([".mkv", ".mkv", ".mp4", ".ar.srt", ".srt", ".txt", ".MKV"]) for _ in range(25)})
            o = dict(mode=rnd.choice(["auto", "auto", "anime", "sequence", "clean", "replace"]),
                     find=rnd.choice(["", "a", "01"]), replace=rnd.choice(["", "Z "]), prefix=rnd.choice(["", "p "]),
                     case=rnd.choice(["", "lower", "title"]), style=rnd.choice(["full", "plain", "short"]),
                     recursive=rnd.random() < .8)
            o |= {k: rnd.random() < .5 for k in ("rename_folders", "season_folders", "renumber", "by_date")}
            with self.subTest(n=n, **o):
                before = self.tree()
                p = self.plan(**o)
                moved = {i.src: i.dst for i in p.active() if i.is_dir}

                def final(folder):
                    if len(folder) < len(str(self.root)):
                        return folder
                    return os.path.join(final(os.path.dirname(folder)), os.path.basename(moved.get(folder, folder)))
                want = {os.path.relpath(os.path.join(final(os.path.dirname(i.dst)), os.path.basename(i.dst)),
                                        final(str(self.root))): Path(i.src).read_text(encoding="utf-8")
                        for i in p.active() if not i.is_dir}
                r = apply(p, self.log)
                self.assertEqual(r.failures, [])
                after = self.tree(r.root)
                self.assertEqual(sorted(after.values()), sorted(before.values()))
                for name, content in want.items():
                    self.assertEqual(after[name.replace("\\", "/")], content)
                if r.done:
                    self.assertEqual(undo(self.log).failures, [])
                self.assertEqual(self.tree(), before)

    def test_edit(self):
        self.make("T - 01.mkv", "T - 01.ar.srt", "T - 02.mkv")
        p = self.plan()
        item = next(i for i in p.items if i.src.endswith("T - 01.mkv"))
        self.assertTrue(engine.edit(p, item, "Pilot: one?.avi"))
        self.assertEqual(self.names(p)["T - 01.mkv"], "Pilot - one.avi.mkv")
        self.assertEqual(self.names(p)["T - 01.ar.srt"], "Pilot - one.avi.ar.srt")
        self.assertFalse(engine.edit(p, item, " ??. "))
        engine.edit(p, item, "T - S01E02.mkv")
        self.assertEqual(self.status(p, "T - 01.mkv"), ("conflict", "duplicate"))
        engine.check(p, [item], False)
        self.assertEqual(set(self.names(p)), {"T - 02.mkv"})


class Safety(Case):
    def rename(self, plan, pairs):
        for i in plan.items:
            name = os.path.basename(i.src)
            if name in pairs:
                i.dst, i.checked, i.doubt, i.leader = os.path.join(os.path.dirname(i.src), pairs[name]), True, "", None
            else:
                i.dst = i.src
        engine.validate(plan)
        return plan

    def test_two_sources_one_target(self):
        self.make("[A] title - 05.mkv", "[B] Title - 05v2.mkv", "[B] Title - 05v2.ar.srt", "Title - 06.mkv")
        p = self.plan()
        self.assertEqual(self.status(p, "[A] title - 05.mkv"), ("conflict", "duplicate"))
        self.assertEqual(self.status(p, "[B] Title - 05v2.mkv"), ("conflict", "duplicate"))
        self.assertEqual(self.status(p, "[B] Title - 05v2.ar.srt"), ("conflict", "leader"))
        self.assertEqual(set(self.roundtrip(p)), {"[A] title - 05.mkv", "[B] Title - 05v2.mkv",
                                                  "[B] Title - 05v2.ar.srt", "Title - S01E06.mkv"})

    def test_case_insensitive_duplicate(self):
        self.make("a.txt", "b.txt")
        p = self.rename(self.plan(mode="clean"), {"a.txt": "New.txt", "b.txt": "NEW.TXT"})
        self.assertEqual(p.active(), [])

    def test_existing_target(self):
        self.make("[G] T - 05.mkv", "t - s01e05.MKV")
        p = self.rename(self.plan(), {"[G] T - 05.mkv": "T - S01E05.mkv"})
        self.assertEqual(self.status(p, "[G] T - 05.mkv"), ("conflict", "exists"))

    def test_blocked_item_blocks_the_next(self):
        self.make("1.txt", "2.txt", "3.txt")
        p = self.rename(self.plan(mode="clean"), {"1.txt": "2.txt", "2.txt": "3.txt"})
        self.assertEqual(p.active(), [])

    def test_never_overwrites_file_created_after_preview(self):
        self.make("[G] T - 05.mkv", "[G] T - 06.mkv")
        p = self.plan()
        self.make("T - S01E05.mkv")
        before = self.tree()
        r = apply(p, self.log)
        self.assertEqual([c for _, c in r.failures], ["exists"])
        self.assertEqual(r.done, 1)
        self.assertEqual(sorted(self.tree().values()), sorted(before.values()))
        undo(self.log)
        self.assertEqual(self.tree(), before)

    def test_case_only(self):
        self.make("show.TXT", "sub_x/a.txt")
        p = self.rename(self.plan(mode="clean", rename_folders=True), {"show.TXT": "SHOW.txt", "sub_x": "SUB_X"})
        self.assertEqual(len(p.active()), 2)
        self.assertEqual(set(self.roundtrip(p)), {"SHOW.txt", "SUB_X/a.txt"})

    def test_swap_and_chain(self):
        self.make("a.txt", "b.txt", "1.txt", "2.txt", "3.txt")
        p = self.rename(self.plan(mode="clean"), {"a.txt": "b.txt", "b.txt": "a.txt", "1.txt": "2.txt",
                                                  "2.txt": "3.txt", "3.txt": "4.txt"})
        after = self.roundtrip(p)
        self.assertEqual(after, {"b.txt": "a.txt", "a.txt": "b.txt", "2.txt": "1.txt", "3.txt": "2.txt",
                                 "4.txt": "3.txt"})

    def test_too_long(self):
        self.make("a.txt", "b.txt")
        p = self.rename(self.plan(mode="clean"), {"a.txt": "x" * 252 + ".txt", "b.txt": "y" * 230 + ".txt"})
        self.assertEqual({i.problem for i in p.items}, {"too_long"})

    def test_deep_source_path(self):
        deep = self.root / ("d" * 120) / ("e" * 120)
        os.makedirs(engine.lp(str(deep)))
        with open(engine.lp(str(deep / "[G] Tag - 05 [1080p].mkv")), "w") as f:
            f.write("x")
        p = self.plan(style="plain")
        self.assertEqual(apply(p, self.log).done, 1)
        self.assertEqual(os.listdir(engine.lp(str(deep))), ["Tag - 05.mkv"])
        self.assertEqual(undo(self.log).done, 1)

    def test_skips(self):
        self.make("[G] T - 01.mkv", "[G] T - 02.mkv.part", "[G] T - 03.mkv", "[G] T - 03.mkv.aria2", ".secret_x.txt",
                  "[G] hidden - 04.mkv", "Game_X/run.exe", "Game_X/data_file.txt", "Dl_ing/a_b.mkv.crdownload",
                  "Dl_ing/c_d.txt")
        ctypes.windll.kernel32.SetFileAttributesW(str(self.root / "[G] hidden - 04.mkv"), 2)
        out = self.root.parent / "outside_x"
        out.mkdir()
        (out / "z_z.txt").write_text("z")
        import _winapi
        _winapi.CreateJunction(str(out), str(self.root / "link_x"))
        p = self.plan(mode="clean", rename_folders=True)
        self.assertEqual(self.names(p), {"[G] T - 01.mkv": "T - 01.mkv", "Dl_ing/c_d.txt": "Dl_ing/c d.txt"})

    def test_refused_roots(self):
        env = os.environ
        for path, why in {env["SystemDrive"] + "\\": "drive_root", env["SystemRoot"]: "system",
                          env["SystemRoot"] + "\\System32": "system", env["ProgramFiles"]: "system",
                          env["USERPROFILE"]: "profile", os.path.dirname(env["USERPROFILE"]): "profile",
                          env["APPDATA"]: "system", str(self.root / "nope"): "not_folder"}.items():
            self.assertEqual(engine.refuse_root(path), why, path)
        self.assertIsNone(engine.refuse_root(str(self.root)))

    def test_failure_partway(self):
        self.make("[G] T - 01.mkv", "[G] T - 02.mkv", "[G] T - 03.mkv")
        before = self.tree()
        p = self.plan()
        with open(self.root / "[G] T - 02.mkv", "rb"):  # Python opens without delete sharing, so the rename is refused
            r = apply(p, self.log)
        self.assertEqual((r.done, [c for _, c in r.failures]), (2, ["in_use"]))
        self.assertEqual(self.status(p, "[G] T - 02.mkv")[0], "failed")
        self.assertEqual(undo(self.log).done, 2)
        self.assertEqual(self.tree(), before)

    def test_failure_inside_swap(self):
        """Every possible failing step of a swap plus a chain must lose nothing and stay reversible."""
        self.make("a.txt", "b.txt", "1.txt", "2.txt", "3.txt")
        before = self.tree()
        real, pairs = os.rename, {"a.txt": "b.txt", "b.txt": "a.txt", "1.txt": "2.txt", "2.txt": "3.txt"}
        pairs["3.txt"] = "4.txt"
        for bad in range(9):
            with self.subTest(bad=bad):
                calls = iter(range(100))

                def flaky(a, b):
                    if next(calls) == bad:
                        raise PermissionError(13, "no")
                    real(a, b)
                p = self.rename(self.plan(mode="clean"), pairs)
                with mock.patch("os.rename", flaky):
                    r = apply(p, self.log)
                self.assertTrue(r.failures)
                self.assertEqual(sorted(self.tree().values()), sorted(before.values()))
                if engine.last_operation(self.log):
                    self.assertEqual(undo(self.log).failures, [])
                self.assertEqual(self.tree(), before)

    def test_crash_at_every_step(self):
        """The process dies before or right after any rename; a later start can still undo everything."""
        self.make("a.txt", "b.txt", "1.txt", "2.txt", "c_c/d.txt")
        before = self.tree()
        real = os.rename
        for late in (False, True):
            for bad in range(8):
                with self.subTest(bad=bad, late=late):
                    calls = iter(range(100))

                    def dying(a, b):
                        n = next(calls)
                        if n == bad and not late:
                            raise KeyboardInterrupt
                        real(a, b)
                        if n == bad:
                            raise KeyboardInterrupt
                    p = self.rename(self.plan(mode="clean", rename_folders=True), {
                        "a.txt": "b.txt", "b.txt": "a.txt", "1.txt": "2.txt", "2.txt": "3.txt", "c_c": "c c"})
                    with mock.patch("os.rename", dying):
                        try:
                            apply(p, self.log)
                        except KeyboardInterrupt:
                            self.assertFalse(engine.last_operation(self.log)["complete"])
                    self.assertEqual(undo(self.log).failures, [])
                    self.assertEqual(self.tree(), before)
                    self.assertIsNone(engine.last_operation(self.log))

    def test_undo_crash_and_repeat(self):
        self.make("a.txt", "b.txt", "c_c.txt")
        before = self.tree()
        real = os.rename
        for bad in range(5):
            p = self.rename(self.plan(mode="clean"), {"a.txt": "b.txt", "b.txt": "a.txt", "c_c.txt": "c.txt"})
            apply(p, self.log)
            calls = iter(range(100))

            def dying(a, b):
                if next(calls) == bad:
                    raise KeyboardInterrupt
                real(a, b)
            with mock.patch("os.rename", dying):
                try:
                    undo(self.log)
                except KeyboardInterrupt:
                    undo(self.log)
            self.assertEqual(self.tree(), before)

    def test_undo_with_locked_folder_can_be_retried(self):
        self.make("[G] A [720p]/[G] T - 01.mkv", "[G] T - 02.mkv")
        before = self.tree()
        apply(self.plan(rename_folders=True), self.log)
        with open(self.root / "A" / "T - S01E01.mkv", "rb"):
            self.assertEqual(len(undo(self.log).failures), 1)
        self.assertEqual(undo(self.log).failures, [])
        self.assertEqual(self.tree(), before)

    def test_undo_with_deleted_file(self):
        self.make("[G] T - 01.mkv", "[G] T - 02.mkv")
        apply(self.plan(), self.log)
        (self.root / "T - S01E01.mkv").unlink()
        u = undo(self.log)
        self.assertEqual((u.done, u.missing, u.failures), (1, 1, []))

    def test_undo_never_overwrites(self):
        self.make("[G] T - 01.mkv")
        apply(self.plan(), self.log)
        self.make("[G] T - 01.mkv")
        self.assertEqual([c for _, c in undo(self.log).failures], ["exists"])
        self.assertEqual(len(self.tree()), 2)

    def test_no_journal_no_rename(self):
        self.make("[G] T - 01.mkv")
        Path(self.log).write_text("a file where the folder should be")
        with self.assertRaises(OSError):
            apply(self.plan(), self.log)
        self.assertEqual(set(self.tree()), {"[G] T - 01.mkv"})

    def test_undo_several_operations(self):
        self.make("[G] T - 01.mkv")
        apply(self.plan(), self.log)
        apply(self.plan(mode="sequence", title="X"), self.log)
        self.assertEqual(set(self.tree()), {"X 01.mkv"})
        undo(self.log)
        self.assertEqual(set(self.tree()), {"T - S01E01.mkv"})
        undo(self.log)
        self.assertEqual(set(self.tree()), {"[G] T - 01.mkv"})
        self.assertIsNone(undo(self.log))


if __name__ == "__main__":
    unittest.main()
