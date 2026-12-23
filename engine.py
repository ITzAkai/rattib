"""Rattib engine: scan, parse, plan, apply, undo. Standard library only, no GUI."""
from __future__ import annotations

import datetime
import functools
import json
import os
import re
import stat
import string
import time
import unicodedata
import urllib.parse
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace

VIDEO = set("mkv mp4 avi m4v mov wmv flv webm ts m2ts mpg mpeg ogm ogv rmvb 3gp vob divx".split())
# Extensions that can carry a language suffix, like "Show - 05.ar.srt".
TRACKS = set("srt ass ssa sub idx vtt smi sup mks mka aac ac3 flac opus mp3".split())
SUBS = set("srt ass ssa sub idx vtt smi sup mks".split())
PARTIAL = set("part crdownload !ut !qb bc! aria2 download partial tmp opdownload td ytdl fdmdownload".split())
# Renaming these breaks installed programs and shortcuts.
PROGRAM = set("exe dll sys msi lnk url ini bat cmd ps1 reg".split())

# A folder holding one of these is a project: its file names are part of how it works.
PROJECT = {".git", "package.json", "pyproject.toml", "cargo.toml", "cmakelists.txt"}

# The automatic mode never renames these: other files refer to them by name.
CODE = set("py js jsx ts tsx css scss html htm php rb go rs c h cc cpp hpp cs java kt swift sh sql lua json xml yml yaml "
           "toml cfg conf vue sln csproj gd tex bib cue m3u m3u8 torrent".split())
# In a subfolder, one of these means the whole folder is a project or a saved page.
SOURCE = CODE - set("html htm json xml torrent cue m3u m3u8 cfg conf yml yaml".split())
AUDIO = set("mp3 flac m4a aac ogg opus wav wma ac3 aiff alac ape".split())
ARCHIVE = set("zip rar 7z tar gz iso".split())

MAX_PATH = 259
HIDDEN = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM


# --------------------------------------------------------------------------- names

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
# One character to one character, so match positions stay valid in the original text.
FOLD = str.maketrans("أإآٱىة", "اااايه")
BIDI = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")

_RES = r"\d{3,4}\s?x\s?\d{3,4}|\d{3,4}[pi]|[248]K"
_CODEC = r"[xh][. ]?26[456]|HEVC|AVC|AV1|XviD|DivX|VP9|(?:8|10|12)[- ]?bits?|Hi10P?|Ma10P?|Main ?10"
_AUDIO = (r"(?:AAC|DDP|DD\+?|E-?AC-?3|AC-?3|DTS(?:-?HD)?(?:[ .-]MA)?|FLAC|MP3|TrueHD|Atmos|L?PCM)"
          r"(?:[ .]?[1257][ .][01])?(?:x\d)?|[57]\.1(?:ch)?|[1257]\.[01]ch")
_SOURCE = (r"Blu-?Ray|BD-?Rip|BR-?Rip|BD-?Remux|WEB-?DL|WEB-?Rip|HDTV|DVD-?Rip|TV-?Rip|HD-?Rip|Remux|REPACK|"
           r"UNCENSORED|Dual[ .-]?Audio|Multi(?:ple)?[ .-]?Sub(?:s|titles?)?|Eng(?:lish)?[ .-]?Subs?|Soft-?subs?|"
           r"Hard-?subs?|HDR(?:10)?\+?|\d{2,3}(?:\.\d+)?\s?fps|\d+(?:\.\d+)?\s?[MG]i?B")
_SHOUT = r"WEB|BD|DVD|RAW|HD|FHD|UHD|NF|AMZN|CR|DSNP|HMAX|DV|SDR|PROPER|MULTI|CAM|OPUS"  # only in capitals: "Web" is a word
_ARABIC = r"مترجم(?:ة|ه)?|مدبلج(?:ة|ه)?|[أا]ون لاين|بجودة عالية|جودة عالية"
NOISE = re.compile(rf"(?<!\w)(?:(?i:{_RES}|{_CODEC}|{_AUDIO}|{_SOURCE})|{_SHOUT}|{_ARABIC})(?!\w)")

BRACKET = re.compile(r"\[([^\[\]]*)\]|\(([^()]*)\)|\{([^{}]*)\}|【([^【】]*)】")
YEAR = re.compile(r"(?<!\w)(?:19|20)\d\d(?!\w)")
N = r"(\d{1,4}(?:\.5)?)(?!\.?\d)(?:v\d)?(?:\s?(?:END|FIN))?(?!\w)"

SE = re.compile(r"(?<!\w)S(\d{1,2})[\s.\-]*E(\d{1,4}(?:\.5)?)(?:v\d)?(?=\W|$|E\d|-)", re.I)
XX = re.compile(r"(?<!\w)(\d{1,2})x(\d{2,3})(?:v\d)?(?!\w)", re.I)
WORDED = re.compile(rf"(?<!\w)(?:(?:Episode|Epis[oó]dio|Ep)[\s.#:\-]*|E(?=\d)|#(?=\d)){N}", re.I)
AR_EP = re.compile(rf"(?<!\w)(?:(?:ال)?حلقه?(?:\s*رقم)?|ح)[\s.:#\-]*{N}")
JP_EP = re.compile(r"第?\s*(\d{1,4})\s*[話话集]()")
ORDINALS = {w: i for i, w in enumerate(
    "الاول الثاني الثالث الرابع الخامس السادس السابع الثامن التاسع العاشر".split(), 1)}
ORDINALS["الاولي"] = 1
_ORD = "|".join(sorted(ORDINALS, key=len, reverse=True))
AR_EP_WORD = re.compile(rf"(?<!\w)(?:ال)?حلقه\s+({_ORD})ه?(?!\w)")
SEASON = re.compile(
    rf"(?<!\w)(?:S(\d{{1,2}})|Season\s*(\d{{1,2}})|(\d{{1,2}})(?:st|nd|rd|th)\s+Season|"
    rf"(?:ال)?موسم\s*(\d{{1,2}}|{_ORD}))(?!\w)", re.I)
NC = re.compile(r"(?<!\w)(?:NC(?:OP|ED)\w*|Creditless|Textless|Clean (?:Opening|Ending))", re.I)
SPECIAL = re.compile(
    r"(?<!\w)(?:(?i:OVA|OAD)(?=\d|\W|$)|(?:SP|OP|ED|PV|CM)(?=\s?-?\s?\d|\s*(?:[|\[(]|$))|"
    r"(?i:Specials?|Trailer|Teaser|Preview|Menu|Recap|الخاصه)(?=\s*(?:\d|[|\[()\-]|$)))")
MOVIE = re.compile(r"(?<!\w)(?:(?i:Movies?|Film|Gekij[oō]u?ban)|(?:ال)?فيلم)(?!\w)")
DASH = re.compile(rf"(?:(?<=\s)|(?<=[\])|]))[-–—~]\s*{N}")
SPECIAL_DIR = re.compile(r"(?i)^(?:ovas?|oads?|extras?|bonus|nc|ncop.*|nced.*|creditless|menus?|trailers?|pvs?)$")
SEASON0_DIR = re.compile(r"(?i)^(?:specials?|sp|season 0+|s0+)$")
# Folder names that say nothing about the show inside them.
GENERIC = set("downloads download anime animes videos video movies series tv shows desktop documents new folder "
              "torrents انمي أنمي افلام أفلام مسلسلات تنزيلات التنزيلات فيديو جديد".split()) | {
    "new folder", "tv shows", "مجلد جديد", "completed", "complete"}
RESOLUTIONS = {360, 480, 540, 576, 720, 1080, 1440, 2160}

LANGS = set("""ar ara en eng ja jpn jp fr fre fra de ger deu es spa it ita pt por ru rus tr tur zh chi zho chs cht ko kor
id ind ms may msa fa per fas ur urd hi hin nl dut nld pl pol sv swe no nor nb da dan fi fin el gre ell he heb th tha
vi vie uk ukr ro rum ron hu hun cs cze ces bg bul und forced foreign sdh cc default commentary signs songs full
arabic english japanese french german spanish italian portuguese russian turkish chinese korean عربي العربية""".split())


def natural_key(text: str):
    parts = re.split(r"([0-9]+)", text.translate(DIGITS).casefold())
    return [(0, int(p), "") if p.isascii() and p.isdigit() else (1, 0, p) for p in parts if p]


def split_name(name: str):
    """'Show - 05.ar.srt' -> ('Show - 05', '.ar', '.srt'). Multi-part archive endings stay whole."""
    m = re.search(r"(?i)((?:\.tar|\.7z|\.zip|\.rar|\.part\d+)?\.(?!S?\d*E?\d+$)[a-z0-9!]{1,11}"
                  r"|(?:\.7z|\.zip|\.rar)?\.\d{3})$", name)
    if not m or m.start() == 0:
        return name, "", ""
    # A long "extension" is far more often part of a dotted title.
    if len(m[1].rpartition(".")[2]) > 5 and ext_of(name) not in PARTIAL:
        return name, "", ""
    stem, ext, lang = name[:m.start()], m[1], ""
    if ext[1:].lower() in TRACKS:
        while (t := re.search(r"(?:[._]|\s?[\[(])([^\W_]+(?:-[A-Za-z]{2,4})?)[\])]?$", stem)) and t.start() \
                and t[1].casefold().split("-")[0] in LANGS:
            lang = "." + t[1] + lang
            stem = stem[:t.start()]
    return stem, lang, ext


def ext_of(name: str) -> str:
    return os.path.splitext(name)[1][1:].casefold()


def is_year(n: float, limit=None) -> bool:
    return 1900 <= n <= (limit or 2099)


def _tidy(stem: str, episodes: bool) -> str:
    """Normalise separators; every removed tag leaves a '|' (never legal in a file name) as a boundary."""
    s = BIDI.sub("", unicodedata.normalize("NFC", stem)).translate(DIGITS).replace("|", " ")
    s = re.sub(r"(?i)\bwww\.[\w-]+(?:\.\w{2,4})+\s*-?", " ", s).replace("_", " ")
    core = BRACKET.sub("", s).strip()
    dotted = "." in core and not re.search(r"\s", core)
    s = NOISE.sub("|", s)
    noisy = "|" in s or bool(SE.search(s))
    s = re.sub(r"\|-\w+(?:\[[\w .]+\])?$", "|", s)  # scene style "x265-GROUP"

    def bracket(m):
        inner = next(g for g in m.groups() if g is not None).strip()
        if SE.search(inner) or SEASON.search(inner.translate(FOLD)):
            return f" {inner} "
        if re.fullmatch(r"[0-9A-Fa-f]{8}", inner) or not inner.strip("| .-+,"):
            return "|"
        year = YEAR.search(inner)
        if "|" in inner:
            return f" ({year[0]}) |" if year else "|"
        if episodes and re.fullmatch(r"\d{1,4}(?:\.5)?(?:v\d)?(?:\s?END)?", inner):
            if year or m[0][0] == "(":
                return f" ({inner}) " if year else "|"
            return "|" if int(re.match(r"\d+", inner)[0]) in RESOLUTIONS else f" - {inner} "
        if m.start() == 0 and m[0][0] in "[【{" and re.search(r"[^\W\d]", inner):
            rest = BRACKET.sub(lambda b: "" if "|" in b[0] else b[0], s[m.end():])
            if re.search(r"[^\W\d]", re.sub(r"\b[0-9A-Fa-f]{8}\b", "", rest)):
                return ""  # leading release group
            return f" {inner} "
        return f" {inner} " if m[0][0] in "[【" else m[0]

    s = BRACKET.sub(bracket, s)
    if dotted:
        s = re.sub(r"(\d)\.5(?!\d)(?!\.[^\W\d])", "\\1\x015", s)  # keep half episodes
        s = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", s)
        if noisy:
            s = s.replace(".", " ")
        s = s.replace("\x01", ".")
    else:
        s = re.sub(r"(?<=[^\W\d]{3})\.(?=[^\W\d]{3})", " ", s)
        if episodes:
            s = re.sub(r"^\s*(\d{1,4})[.)]\s+", r"\1 - ", s)
    return re.sub(r"\s+", " ", s).strip()


def _trim(s: str) -> str:
    s = re.sub(r"\(\s*\)|\[\s*\]", " ", s.replace("|", " "))
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"(?:\s-)+(?=\s-\s|$)", "", s)
    return s.strip(" -–—~,.")


def clean_name(stem: str) -> str:
    """Remove release group, quality tags, dots and underscores. Falls back to the original."""
    s = _tidy(stem, episodes=False)
    s = re.sub(r"(?<=\w) ((?:19|20)\d\d)(?= ?\|)", r" (\1)", s)
    return sanitize(_trim(s)) or stem


def sanitize(name: str) -> str:
    """Make a name legal on Windows."""
    name = re.sub(r"\s*:\s+", " - ", name).replace('"', "'")
    name = re.sub(r"[/\\|]", "-", re.sub(r"[<>:?*\x00-\x1f]", "", name))
    name = name.strip().rstrip(". ")
    if re.match(r"(?i)(?:con|prn|aux|nul|conin\$|conout\$|com[0-9¹²³]|lpt[0-9¹²³])\s*(?:\.|$)", name):
        name = "_" + name
    return name


# --------------------------------------------------------------------------- parsing

@dataclass
class Parsed:
    kind: str = "unknown"          # episode, special, movie, unknown
    title: str = ""
    season: int | None = None
    ep: float | None = None
    end: float | None = None       # last episode of a multi-episode file
    label: str = ""                # "OVA 2", "NCOP1"
    sure: bool = True


def _title(s: str) -> str:
    s = _trim(re.sub(r"[\[\]]", " ", s)).rstrip("(").strip(" -")
    s = re.sub(r"^(?:مشاهدة|تحميل|انمي|أنمي|مسلسل)\s+(?=\S)", "", s)
    this_year = datetime.date.today().year + 1
    m = re.search(r"(?<=\S) (\d{4})$", s)
    if m and is_year(int(m[1]), this_year):
        s = f"{s[:m.start()]} ({m[1]})"
    if s.islower():
        s = string.capwords(s if " " in s else s.replace("-", " "))
    return s


def _season(text: str):
    """Return (season or None, text without the season marker)."""
    m = SEASON.search(text.translate(FOLD))
    if not m:
        return None, text
    raw = next(g for g in m.groups() if g)
    return ORDINALS.get(raw) or int(raw), text[:m.start()] + " " + text[m.end():]


def _range(text: str, pos: int, first: float):
    """End of 'E01-E02', 'E01E02' or '01-02' starting at pos, or None."""
    last = None
    while m := re.match(r"(?:v\d)?(?:\s?[-~&+]\s?E|E|[-~&+])(\d{1,4})(?!\w*[A-DF-Za-df-z])", text[pos:], re.I):
        if float(m[1]) <= (last or first):
            break
        last, pos = float(m[1]), pos + m.end()
    return last


def parse(stem: str) -> Parsed:
    t = _tidy(stem, episodes=True)
    f = t.translate(FOLD)

    def episode(start, ep, pos, season=None, sure=True):
        found, before = _season(t[:start])
        if found is None:
            found = _season(t[pos:])[0]
        return Parsed("episode", _title(before), season if season is not None else found,
                      float(ep), _range(t, pos, float(ep)), sure=sure)

    def special(m):
        season, before = _season(t[:m.start()])
        label = _trim(re.sub(r"[()\[\]]", " ", t[m.start():]))
        return Parsed("special", _title(before), season, label=re.sub(r"^(\w+)\s*-\s*(?=\d)", r"\1 ", label))

    if m := NC.search(t):
        return special(m)
    if m := SE.search(t) or XX.search(t):
        return episode(m.start(), m[2], m.end(2), int(m[1]))
    worded = AR_EP.search(f) or WORDED.search(t) or JP_EP.search(t)
    m = SPECIAL.search(f)
    if m and not (worded and worded.start() < m.start()):
        return special(m)
    if worded:
        return episode(worded.start(), worded[1], worded.end(1))
    if m := AR_EP_WORD.search(f):
        return episode(m.start(), ORDINALS[m[1]], m.end())
    m = MOVIE.search(f)
    if m and (m.start() or "فيلم" in m[0]):
        return Parsed("movie", clean_name(stem))

    for m in DASH.finditer(t):
        if not is_year(float(m[1])):
            return episode(m.start(), m[1], m.end(1))
    if m := re.match(rf"{N}(?=\s*(?:$|\||-\s))", t):  # "05", "05 - Name"
        if not is_year(float(m[1])):
            return episode(0, m[1], m.end(1))
    if m := re.match(r"(0\d{1,2})\s", t):  # "05 Name"
        return episode(0, m[1], m.end(1))

    season, rest = _season(t)
    found = [m for m in re.finditer(rf"(?<![\w.]){N}", rest) if m.start() and not is_year(float(m[1]))]
    if len(found) > 1:
        found = [m for m in found if float(m[1]) not in RESOLUTIONS] or found
    for i, m in reversed(list(enumerate(found))):
        padded = m[1].startswith("0") and len(m[1]) > 1
        if padded or re.match(r"\s*(?:\||$)", rest[m.end():]):
            end = None
            if i and _range(rest, found[i - 1].end(1), float(found[i - 1][1])) == float(m[1]):
                m, end = found[i - 1], float(m[1])  # "05-06"
            return Parsed("episode", _title(rest[:m.start()]), season, float(m[1]), end,
                          sure=padded or end is not None or season is not None)
    return Parsed("unknown", clean_name(stem), season)


def parse_folder(name: str):
    """Return (title, season). A pure season folder has an empty title."""
    season, rest = _season(_tidy(name, episodes=False))
    rest = re.sub(r"\s-?\s*\d{1,4}\s?[-~]\s?\d{1,4}(?=\s*(?:\||$))", " ", rest)  # "01-12" batch
    return _title(rest), season


# --------------------------------------------------------------------------- general names

_DOMAIN = r"(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|info|io|co|me|tv|cc|to|xyz|site|online|club|ws|sk|ru)"
SITE = re.compile(rf"(?i)^\s*[\[(]\s*{_DOMAIN}\s*[\])][\s_-]*|[\s_-]*[\[(]\s*{_DOMAIN}\s*[\])]\s*$|"
                  r"^www\.[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,6}[\s_-]+")
# Names given by cameras, phones, scanners and programs. They carry a date or a serial number, so they stay as they are.
MACHINE = re.compile(
    r"(?:(?i:IMG|DSC[FN]?|PXL|VID|MVI|PANO|DJI|GOPR|AUD|PTT|FB_IMG|received|signal|scan|snapchat|mmexport|inshot)[-_]?\d"
    r"|G[HX]\d{6}|[A-Z]{1,5}[-_]?\d{4,}|(?i:WhatsApp |Screen[ _-]?shot|Screen[ _-]?record)|\d{8}[-_]\d{4,6}"
    r"|(?i:[0-9a-f]{8}-[0-9a-f]{4}-|[0-9a-f]{16,}$))")
# "INV-2023-001", "CS_101", "2023-01-05"
CODELIKE = re.compile(r"(?=.*\d)[A-Z0-9]+(?:[-_.][A-Z0-9]+)+$")
# Numbers that are not a place in a series: dates, times, versions, decimals, years, sizes, long ids.
LITERAL = re.compile(
    r"\d{1,4}([-./_])\d{1,2}\1\d{1,4}|(?:19|20)\d\d[-._]\d{1,2}(?!\d)|\d{5,}|(?<!\d)(?:19|20)\d\d(?!\d)|"
    r"(?i:(?<![^\W\d_])(?:v|ver|version|rev|release|build|نسخه|نسخة|اصدار|إصدار|الاصدار|الإصدار))[\s._]*\d+(?:\.\d+)*|"
    r"\d+(?:[.:,]\d+)+|\d+\s?[xX×]\s?\d+|\d+\s?[-–]\s?\d+(?!\w)|\d+(?=\s?%)|\d+(?=[^\W\d_])")
KEYWORD = re.compile(
    r"(?i)(?:^|[^^\W\d_]*[\W\d_])(?:lectures?|lec|lessons?|chapters?|chap|ch|parts?|pt|units?|weeks?|days?|modules?|mod|"
    r"sessions?|sections?|sec|volumes?|vol|tracks?|discs?|disks?|episodes?|ep|books?|exercises?|ex|assignments?|hw|homework|"
    r"labs?|quiz|sheets?|slides?|pages?|seasons?|class|tutorials?|"
    r"(?:ال)?(?:درس|محاضره|فصل|باب|جزء|وحده|اسبوع|حلقه|يوم|تمرين|واجب|موسم|مجلد|صفحه|كتاب|شيت|سلايد|قسم))$")
LEFTOVER = re.compile(r"(?i)^(?:copy of|نسخة من) (?P<a>\S.*)$|^(?P<b>.*\S)\s*-\s*(?:copy|نسخة)(?:\s*\((?P<n>\d+)\))?$|"
                      r"^(?P<c>.*\S)\s?\((?P<m>[1-9])\)$")
FILE_WORDS = "doc docx pdf xls xlsx ppt pptx txt zip rar mp3 mp4 mkv jpg jpeg png exe apk csv psd".split()


def tidy_name(stem: str, tagged=False) -> str:
    """Careful clean-up for any file: separators, spacing and site tags. Meaningful parts are never removed."""
    s = BIDI.sub("", unicodedata.normalize("NFC", stem))
    if " " not in s and re.search(r"%[0-9A-Fa-f]{2}", s):
        try:
            s = urllib.parse.unquote(s, errors="strict")
        except UnicodeDecodeError:
            pass
    s = SITE.sub("", s) or s
    if MACHINE.match(s) or CODELIKE.match(s) or len(re.findall(r"\d(?=[A-Za-z])", s)) > 3 and " " not in s:
        return sanitize(s) or stem
    if tagged:  # "[320kbps]", "(FLAC)": a bracket with nothing but quality tags in it
        s = BRACKET.sub(lambda m: m[0] if re.sub(r"(?i)\d+\s?kbps", "", NOISE.sub("", m[0])).strip("[](){}【】 _-.,") else "", s)
    if not re.search(r"\s", s):
        last = s.rpartition(".")[2].casefold()
        if last not in FILE_WORDS and not re.fullmatch(_DOMAIN, s, re.I) and not re.match(r"(?i)(?:com|org|net|io)\.", s):
            s = re.sub(r"(?<=[^\W\d_]{2})\.(?=[^\W\d_]{2}|\d{4})", " ", s)
            s = re.sub(r"(?<=\D(?:19|20)\d\d)\.(?=[^\W\d_]{2})", " ", s)
        if len(re.findall(r"(?<=[^\W\d_])\+(?=[^\W\d_])", s)) > 1:
            s = re.sub(r"(?<=[^\W_])\+(?=[^\W_])", " ", s)
    s = re.sub(r"(?<!\d)((?:19|20)\d\d)_(\d\d)(?:_(\d\d))?(?!\d)",
               lambda m: "-".join(g for g in m.groups() if g), s)
    lead = re.match(r"_*", s)[0]  # "_Archive" is a way to keep a folder on top
    s = lead + re.sub(r"(?<!\d)_|_(?!\d)", " ", s[len(lead):]).strip()
    s = re.sub(r"\s+", " ", re.sub(r"([(\[])\s+|\s+([)\]])", lambda m: m[1] or m[2], s))
    s = re.sub(r"\s-\s*$", "", s)
    return sanitize(s) or stem


def _drop_leftovers(names: dict, taken):
    """Remove "(1)", "- Copy" and "Copy of" where that gives a free name and the number was not counting anything."""
    found = defaultdict(list)
    for old, new in names.items():
        base, number, m = new, "", LEFTOVER.match(new)
        while m and not MACHINE.match(new):
            base, number = m["a"] or m["b"] or m["c"], number + (m["n"] or m["m"] or "c")
            m = LEFTOVER.match(base)
        if number:
            found[base.casefold()].append((old, base))
    used = {n.casefold() for n in names} | {n.casefold() for n in names.values()}
    for base, group in found.items():
        if len(group) == 1 and base not in used and not taken(group[0][1]):
            names[group[0][0]] = group[0][1]


def _pad_series(names: dict) -> set:
    """Give the numbers of a series one width. Returns the names where that is only a guess (see build)."""
    doubtful = {}
    for slot in range(4):
        groups = defaultdict(list)
        for old, new in names.items():
            if MACHINE.match(new) or old in doubtful:
                continue
            blocked = {i for m in LITERAL.finditer(new) for i in range(*m.span())}
            spots = [m for m in re.finditer(r"\d{1,4}(?!\w)", new) if m.start() not in blocked
                     and not (m.start() and new[m.start() - 1].isdigit())]
            if len(spots) > slot:
                m = spots[slot]
                groups[re.sub(r"\d+", "0", new[:m.start()]).casefold().rstrip(" -_.#(")].append((old, new, m))
        for prefix, group in groups.items():
            word = bool(KEYWORD.search(prefix.translate(FOLD)))
            numbers = {int(m[0]) for *_, m in group}
            counts_up = min(numbers) <= 1 and len(numbers) >= 3
            closed = [bool(re.match(r"\s*(?:$|[-–—_.:)\],،(\[])", new[m.end():])) for _, new, m in group]
            same_end = len({new[m.end():].casefold() for _, new, m in group}) == 1
            if not (word or same_end or not prefix and counts_up):
                group = [g for g, c in zip(group, closed) if c]
                numbers = {int(m[0]) for *_, m in group}
            if len(numbers) < 2:
                continue
            width = max(len(str(max(numbers))), max(len(m[0]) for *_, m in group))
            if all(len(m[0]) == width for *_, m in group):
                continue
            span = max(numbers) - min(numbers) + 1
            code = any(CODELIKE.match(new) or re.fullmatch(r"[A-Z]{1,3}\d+", new) for _, new, _ in group)
            sure = (min(numbers) <= 1 and len(numbers) >= 3 if code else
                    word or min(numbers) <= 1 or len(numbers) >= 4 and span <= 2 * len(numbers))
            if not prefix and not all(closed) and not same_end and span > 2 * len(numbers):
                sure = False  # "1 Intro, 2 Setup, 10 End" or "2 Guns, 3 Idiots, 12 Angry Men"?
            if not word and span > 5 * len(numbers):
                continue  # scattered numbers are not a series
            mixed = len({m[0][0] in "0123456789" for *_, m in group}) > 1
            for old, new, m in group:
                digits = m[0].translate(DIGITS) if mixed else m[0]
                zero = "0" if digits.isascii() else "٠" if digits[0] in "٠١٢٣٤٥٦٧٨٩" else "۰"
                padded = new[:m.start()] + digits.rjust(width, zero) + new[m.end():]
                if sure:
                    names[old] = padded
                elif padded != new:
                    doubtful[old] = padded
    guesses = {old for old, padded in doubtful.items() if names[old] == old}
    names.update({old: doubtful[old] for old in guesses})
    return guesses


def auto_names(names: dict, taken=lambda name: False, pad=True) -> set:
    """names maps each old stem to its tidied stem, and is updated in place. Returns the stems that need a look."""
    _drop_leftovers(names, taken)
    return _pad_series(names) if pad else set()


def replace_name(stem: str, o: Options) -> str:
    """Find and replace, then letter case, then prefix and suffix. Empty when nothing is left of the name."""
    s = re.sub(re.escape(o.find), lambda _: o.replace, stem, flags=re.I) if o.find else stem
    if o.case == "lower":
        s = re.sub(r"[A-Za-zÀ-ɏ]+", lambda m: m[0].lower(), s)
    elif o.case == "title":  # "USA report" keeps USA, "HELLO WORLD" does not stay in capitals
        shout = s.isupper()
        s = re.sub(r"(?<!\d)[A-Za-zÀ-ɏ]+(?:['’][A-Za-z]+)?",
                   lambda m: m[0].capitalize() if shout or m[0].islower() else m[0][0].upper() + m[0][1:], s)
    return sanitize(o.prefix + s + o.suffix) if s.strip() else ""


# --------------------------------------------------------------------------- scan

@dataclass
class Entry:
    dir: str
    name: str
    mtime: float


@dataclass
class Scan:
    root: str
    dirs: list[str] = field(default_factory=list)            # root first
    files: list[Entry] = field(default_factory=list)
    taken: set[str] = field(default_factory=set)             # every path seen, normalised
    fixed: set[str] = field(default_factory=set)             # folders whose own name must not change
    skipped: int = 0


class Cancelled(Exception):
    pass


def lp(path: str) -> str:
    """Long-path form, so paths over 260 characters work whatever the system setting is."""
    if os.name != "nt" or path.startswith("\\\\?\\"):
        return path
    return "\\\\?\\UNC\\" + path[2:] if path.startswith("\\\\") else "\\\\?\\" + path


def key(path: str) -> str:
    return os.path.normcase(path)


def refuse_root(path: str) -> str | None:
    """Reason code when the folder must not be touched, else None."""
    real = os.path.realpath(path)
    if not os.path.isdir(real):
        return "not_folder"
    if os.path.dirname(real) == real or os.path.splitdrive(real)[1] in ("", "\\"):
        return "drive_root"
    env = os.environ.get
    k = key(real)
    for var in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData", "APPDATA",
                "LOCALAPPDATA"):
        if base := env(var):
            base = key(os.path.realpath(base))
            # Temp lives inside LOCALAPPDATA and is the user's own scratch space.
            temp = key(os.path.realpath(env("TEMP", ""))) if var == "LOCALAPPDATA" and env("TEMP") else None
            if (k == base or k.startswith(base + "\\")) and not (temp and k.startswith(temp + "\\")):
                return "system"
            if base.startswith(k + "\\"):
                return "profile"
    home = key(os.path.realpath(os.path.expanduser("~")))
    if k == home or home.startswith(k + "\\"):
        return "profile"
    return None


def scan(root: str, recursive=True, cancelled=lambda: False, progress=lambda n: None) -> Scan:
    root = os.path.realpath(root)
    out = Scan(root)
    out.taken.add(key(root))
    try:
        out.taken.update(key(os.path.join(os.path.dirname(root), n)) for n in os.listdir(lp(os.path.dirname(root))))
    except OSError:
        out.fixed.add(root)

    def fix(folder):
        while True:
            out.fixed.add(folder)
            if folder == root:
                return
            folder = os.path.dirname(folder)

    stack = [root]
    while stack:
        folder = stack.pop()
        if cancelled():
            raise Cancelled
        try:
            with os.scandir(lp(folder)) as it:
                entries = sorted(it, key=lambda e: natural_key(e.name))
        except OSError:
            if folder == root:
                raise
            out.skipped += 1
            fix(folder)
            continue
        names = {e.name.casefold() for e in entries}
        out.taken.update(key(os.path.join(folder, e.name)) for e in entries)
        if names & PROJECT or any(n.endswith((".dll", ".exe")) for n in names) and folder != root:
            out.skipped += 1
            fix(folder)
            continue
        partial = {n.rpartition(".")[0] for n in names if ext_of(n) in PARTIAL}
        if partial or any(ext_of(n) in PROGRAM - {"ini", "url"} for n in names):
            fix(folder)
        out.dirs.append(folder)
        below = []
        for e in entries:
            try:
                info = e.stat(follow_symlinks=False)
                if (e.is_symlink() or e.is_junction() or e.name.startswith(".")
                        or getattr(info, "st_file_attributes", 0) & HIDDEN):
                    out.skipped += e.name.casefold() != "desktop.ini"
                elif e.is_dir(follow_symlinks=False):
                    if recursive:
                        below.append(os.path.join(folder, e.name))
                elif (ext_of(e.name) in PARTIAL | PROGRAM or e.name.casefold() in partial):
                    out.skipped += 1
                else:
                    out.files.append(Entry(folder, e.name, info.st_mtime))
            except OSError:
                out.skipped += 1
        stack.extend(reversed(below))
        progress(len(out.files))
    return out


# --------------------------------------------------------------------------- plan

@dataclass
class Options:
    mode: str = "auto"             # auto, sequence, replace, clean, anime
    recursive: bool = True
    rename_folders: bool = True
    season_folders: bool = False
    title: str = ""                # anime: title override. sequence: base name
    style: str = "full"            # full "T - S01E05", plain "T - 05", short "S01E05"
    season: int = 0                # 0 = detect
    renumber: bool = False
    start: int = 1
    digits: int = 2
    by_date: bool = False
    pad: bool = True               # auto: one width for the numbers of a series
    episodes: bool = True          # auto: name clearly recognised episodes
    find: str = ""                 # replace mode
    replace: str = ""
    prefix: str = ""
    suffix: str = ""
    case: str = ""                 # "", lower, title


@dataclass(eq=False)
class Item:
    src: str
    dst: str
    is_dir: bool = False
    checked: bool = True
    doubt: str = ""                # guess, series, no_episode, no_title, no_video, empty
    problem: str = ""              # duplicate, exists, too_long, leader
    leader: Item | None = None     # the video this subtitle follows
    suffix: str = ""               # ".ar.srt"
    result: str = ""               # after apply: done, or a failure code

    @property
    def changed(self):
        return self.src != self.dst

    @property
    def status(self):
        if self.result:
            return "done" if self.result == "done" else "failed"
        if not self.changed:
            return "attention" if self.doubt in ("no_title", "empty") else "same"
        if self.problem:
            return "conflict"
        if not self.checked:
            return "attention" if self.doubt else "off"
        return "ready"


@dataclass
class Plan:
    root: str
    items: list[Item]
    taken: set[str]
    skipped: int = 0

    def active(self):
        return [i for i in self.items if i.checked and i.changed and not i.problem
                and not (i.leader and i.leader.changed and (not i.leader.checked or i.leader.problem))]


def _number(n: float, width: int) -> str:
    return str(int(n)).zfill(width) + (".5" if n != int(n) else "")


def _folder_context(folder: str):
    """Title, season and special label implied by the folders above a file."""
    season, label = None, ""
    while True:
        name = os.path.basename(folder)
        if not name:
            return "", season, label
        if SEASON0_DIR.match(name):
            season = 0 if season is None else season
        elif SPECIAL_DIR.match(name):
            label = label or name
        else:
            title, found = parse_folder(name)
            season = found if season is None else season
            if title:
                return ("" if title.casefold() in GENERIC else title), season, label
        folder = os.path.dirname(folder)


def _pure_season(name: str):
    if SEASON0_DIR.match(name):
        return 0
    title, season = parse_folder(name)
    return season if not title else None


def _attach(item: Item, leader: Item, suffix: str):
    item.leader, item.suffix, item.checked = leader, suffix, leader.checked
    item.doubt = leader.doubt
    item.dst = os.path.join(os.path.dirname(leader.dst), split_name(os.path.basename(leader.dst))[0] + suffix)


def _build_anime(sc: Scan, o: Options) -> dict[int, Item]:
    items: dict[int, Item] = {}
    context = {d: _folder_context(d) for d in sc.dirs}
    rows, titles = [], defaultdict(Counter)
    raw = defaultdict(list)  # episodes as written in the file names, to find the video of a subtitle
    by_stem, parsed_subs = {}, []
    for i, e in enumerate(sc.files):
        ext = ext_of(e.name)
        if ext not in VIDEO:
            continue
        stem, _, dot_ext = split_name(e.name)
        p = parse(stem)
        if p.kind == "episode":
            for season in {p.season, None}:
                raw[e.dir, season, p.ep].append(i)
        folder_title, folder_season, folder_label = context[e.dir]
        if p.kind == "episode" and p.season is None and folder_label:
            p = Parsed("special", p.title, label=f"{folder_label} {_number(p.ep, 2)}")
        if p.kind != "movie" and p.kind != "unknown":
            p.title = sanitize(o.title.strip()) or sanitize(p.title) or sanitize(folder_title)
            titles[p.title.casefold()][p.title] += 1
        if p.kind == "episode":
            if o.season and p.season != 0 and folder_season != 0:
                p.season = o.season
            elif p.season is None:
                p.season = 1 if folder_season is None else folder_season
        rows.append((i, e, stem, dot_ext, p))
        by_stem.setdefault((e.dir, stem.casefold()), i)
        by_stem.setdefault((e.dir, e.name.casefold()), i)

    groups = defaultdict(list)
    for *_, p in rows:
        if p.kind == "episode":
            p.title = titles[p.title.casefold()].most_common(1)[0][0]
            groups[p.title.casefold(), p.season].append(p)
    for group in groups.values():
        backed = len({p.ep for p in group}) > 1
        shift = o.start - int(min(p.ep for p in group)) if o.renumber and group[0].season else 0
        for p in group:
            p.sure = p.sure or backed
            p.ep += shift
            p.end = p.end and p.end + shift
    width = {k: max(o.digits, len(str(int(max(p.end or p.ep for p in g))))) for k, g in groups.items()}
    per_dir = defaultdict(set)
    for _, e, *_, p in rows:
        if p.kind in ("episode", "special"):
            per_dir[e.dir].add(p.title.casefold())
    season_dirs = {}
    for d in sc.dirs:
        if (n := _pure_season(os.path.basename(d))) is not None:
            season_dirs.setdefault((os.path.dirname(d), n), d)

    for i, e, stem, dot_ext, p in rows:
        src = os.path.join(e.dir, e.name)
        item = items[i] = Item(src, src)
        folder = e.dir
        if p.kind in ("movie", "unknown"):
            item.dst = os.path.join(folder, clean_name(stem) + dot_ext)
            if p.kind == "unknown":
                item.doubt, item.checked = "no_episode", False
            continue
        if not p.title and o.style != "short":
            item.doubt, item.checked = "no_title", False
            continue
        if p.kind == "special":
            season = 0
            name = p.label if o.style == "short" else f"{p.title} - {p.label}"
        else:
            season = p.season
            w = width[p.title.casefold(), season]
            num, last = _number(p.ep, w), _number(p.end, w) if p.end else ""
            if o.style == "plain":
                name = p.title + (f" S{season}" if season != 1 else "") + f" - {num}" + (f"-{last}" if last else "")
            else:
                name = f"S{season:02d}E{num}" + (f"-E{last}" if last else "")
                if o.style == "full":
                    name = f"{p.title} - {name}"
            if not p.sure:
                item.doubt, item.checked = "guess", False
        if o.season_folders:
            home = folder
            while home != sc.root and (_pure_season(os.path.basename(home)) is not None
                                       or SPECIAL_DIR.match(os.path.basename(home))):
                home = os.path.dirname(home)
            if _pure_season(os.path.basename(home)) is None:  # the chosen folder may itself be a season
                if len(per_dir[e.dir]) > 1:
                    home = os.path.join(home, p.title)
                folder = season_dirs.get((home, season)) or os.path.join(home, f"Season {season:02d}")
        item.dst = os.path.join(folder, sanitize(name) + dot_ext)

    # Subtitles, artwork and .nfo files follow their video.
    for i, e in enumerate(sc.files):
        if i in items:
            continue
        src = os.path.join(e.dir, e.name)
        stem, lang, dot_ext = split_name(e.name)
        extra = re.search(r"(?i)[-_.](?:thumb|poster|fanart|banner|cover)$", stem)
        lead = by_stem.get((e.dir, stem.casefold()))
        tail = lang + dot_ext
        if lead is None and extra:
            lead, tail = by_stem.get((e.dir, stem[:extra.start()].casefold())), extra[0] + dot_ext
        if lead is not None:
            items[i] = Item(src, src)
            _attach(items[i], items[lead], tail)
        elif ext_of(e.name) in SUBS:
            parsed_subs.append((i, e, src, stem, tail))
    for i, e, src, stem, tail in parsed_subs:
        item = items[i] = Item(src, src)
        q = parse(stem)
        match = raw.get((e.dir, q.season, q.ep)) or raw.get((e.dir, None, q.ep)) or [] if q.kind == "episode" else []
        if len(match) == 1:
            _attach(item, items[match[0]], tail)
        else:
            item.doubt, item.checked = "no_video", False
            item.dst = os.path.join(e.dir, clean_name(stem) + tail)
    return items


def _clear_episode(stem: str) -> bool:
    """Only what cannot be mistaken for a lecture or a home video: S01E05, "Episode 5", or a tagged release."""
    if MACHINE.match(stem):
        return False
    p = parse(stem)
    if p.kind == "episode" and (SE.search(stem) or re.search(r"(?i)(?<![^\W_])(?:episode|ep)[\s._]*\d|حلقة", stem)):
        return True
    return p.kind in ("episode", "special") and p.sure and _tagged(stem)


def _tagged(stem: str) -> bool:
    return bool(NOISE.search(stem.replace("_", " ")))


def _projects(sc: Scan):
    """Test for folders whose contents refer to each other by name: source code and saved web pages."""
    source = {e.dir for e in sc.files if ext_of(e.name) in SOURCE}

    @functools.cache
    def project(folder):
        return folder != sc.root and folder.startswith(sc.root) and (
            folder in source or folder.casefold().endswith("_files") or project(os.path.dirname(folder)))
    return project


def _build_auto(sc: Scan, o: Options) -> dict[int, Item]:
    items: dict[int, Item] = {}
    if o.episodes:
        shows = {e.dir for e in sc.files if ext_of(e.name) in VIDEO and _clear_episode(split_name(e.name)[0])}
        picked = [i for i, e in enumerate(sc.files) if e.dir in shows
                  and (ext_of(e.name) not in VIDEO or _clear_episode(split_name(e.name)[0]))]
        made = _build_anime(replace(sc, files=[sc.files[i] for i in picked]), Options(mode="anime"))
        items = {picked[n]: i for n, i in made.items() if not i.doubt}

    project = _projects(sc)
    listed = {e.dir for e in sc.files if ext_of(e.name) in ("cue", "m3u", "m3u8")}  # playlists name their tracks
    by_dir = defaultdict(lambda: defaultdict(list))
    for i, e in enumerate(sc.files):
        if i in items:
            continue
        ext = ext_of(e.name)
        if ext in CODE or project(e.dir) or ext in AUDIO and e.dir in listed:
            items[i] = Item(os.path.join(e.dir, e.name), os.path.join(e.dir, e.name))
        else:
            stem, lang, dot_ext = split_name(e.name)
            by_dir[e.dir][stem].append((i, lang + dot_ext, ext))
    for folder, stems in by_dir.items():
        names = {}
        for stem, rows in stems.items():
            kinds = {ext for *_, ext in rows}
            film = kinds & VIDEO and _tagged(stem) and not MACHINE.match(stem)
            names[stem] = clean_name(stem) if film else tidy_name(stem, bool(kinds & (AUDIO | ARCHIVE | VIDEO)))
        guesses = auto_names(names, pad=o.pad)
        for stem, rows in stems.items():
            lead = None
            for i, tail, _ in sorted(rows, key=lambda r: r[2] not in VIDEO):
                item = items[i] = Item(os.path.join(folder, stem + tail), os.path.join(folder, names[stem] + tail))
                item.src = os.path.join(folder, sc.files[i].name)  # "x [ar].srt" is stored as "x.ar.srt"
                if stem in guesses:
                    item.doubt, item.checked = "series", False
                if lead:
                    _attach(item, lead, tail)
                lead = lead or item
    return items


def _build_other(sc: Scan, o: Options) -> dict[int, Item]:
    items: dict[int, Item] = {}
    by_dir = defaultdict(list)
    for i, e in enumerate(sc.files):
        by_dir[e.dir].append((i, e, *split_name(e.name)))
    for folder, rows in by_dir.items():
        groups = defaultdict(list)
        for row in rows:
            groups[row[2].casefold()].append(row)
        ordered = sorted(groups.values(), key=lambda g: (
            min(r[1].mtime for r in g) if o.by_date else 0, natural_key(clean_name(g[0][2])), natural_key(g[0][2])))
        base = sanitize(o.title.strip()) or tidy_name(os.path.basename(folder))
        width = max(o.digits, len(str(o.start + len(ordered) - 1)))
        for n, group in enumerate(ordered, o.start):
            group.sort(key=lambda r: ext_of(r[1].name) not in VIDEO)
            stem = group[0][2]
            new = (f"{base} {n:0{width}d}" if o.mode == "sequence" else
                   replace_name(stem, o) if o.mode == "replace" else clean_name(stem))
            lead = None
            for i, e, own, lang, ext in group:
                src = os.path.join(folder, e.name)
                item = items[i] = Item(src, os.path.join(folder, sanitize(new) + lang + ext) if new else src)
                if not new:
                    item.doubt, item.checked = "empty", False
                elif lead:
                    _attach(item, lead, lang + ext)
                lead = lead or item
    return items


def _folder_items(sc: Scan, o: Options):
    """Rows for the folders themselves."""
    shows, project = set(), _projects(sc)
    for e in sc.files:
        folder = e.dir
        if ext_of(e.name) in VIDEO and (o.mode == "anime" or _tagged(split_name(e.name)[0])):
            while folder not in shows and len(folder) >= len(sc.root):
                shows.add(folder)
                folder = os.path.dirname(folder)
    siblings = defaultdict(dict)
    for d in sc.dirs:
        parent, name = os.path.split(d)
        if d in sc.fixed or o.mode == "anime" and d not in shows:
            continue
        if o.mode == "anime":
            season = _pure_season(name)
            new = f"Season {season:02d}" if season else name if season == 0 or SPECIAL_DIR.match(name) else clean_name(name)
        elif o.mode == "clean":
            new = name if SPECIAL_DIR.match(name) else clean_name(name)
        elif o.mode == "replace":
            new = replace_name(name, o)
        else:
            if project(d):
                continue
            new = clean_name(name) if d in shows and _tagged(name) else tidy_name(name)
        siblings[parent][name] = new
    for parent, names in siblings.items():
        guesses = auto_names(names, lambda n: key(os.path.join(parent, n)) in sc.taken, o.pad) if o.mode == "auto" else ()
        for name, new in names.items():
            doubt = "series" if name in guesses else "" if new else "empty"
            yield Item(os.path.join(parent, name), os.path.join(parent, new or name), is_dir=True, doubt=doubt,
                       checked=not doubt)


def build(sc: Scan, o: Options) -> Plan:
    made = {"auto": _build_auto, "anime": _build_anime}.get(o.mode, _build_other)(sc, o)
    items = [made[i] for i in sorted(made)]
    if o.rename_folders:
        order = {d: n for n, d in enumerate(sc.dirs)}
        items += sorted(_folder_items(sc, o), key=lambda i: order[i.src])
    taken = set(sc.taken)
    scanned = {key(d) for d in sc.dirs}
    for folder in {os.path.dirname(i.dst) for i in items} - set(sc.dirs):
        if key(folder) in taken and key(folder) not in scanned and folder != os.path.dirname(sc.root):
            try:  # an existing folder that was not scanned
                taken.update(key(os.path.join(folder, n)) for n in os.listdir(lp(folder)))
            except OSError:
                pass
    plan = Plan(sc.root, items, taken, sc.skipped)
    validate(plan)
    return plan


def validate(plan: Plan):
    """Mark every item that cannot be renamed safely. Repeats, because a blocked item keeps its old name in use."""
    for i in plan.items:
        i.problem = ""
    moved = {i.src: i.dst for i in plan.active() if i.is_dir}

    @functools.cache
    def final_folder(path):
        """Where a folder ends up once the folders above it are renamed too."""
        if path != plan.root and not path.startswith(plan.root + os.sep):
            return path
        return os.path.join(final_folder(os.path.dirname(path)), os.path.basename(moved.get(path, path)))

    for i in plan.active():
        folder, name = os.path.split(i.dst)
        name = len(name.encode("utf-16-le", "surrogatepass")) // 2
        length = len(final_folder(folder)) + 1 + name
        if name > 255 or length > MAX_PATH - 12 * i.is_dir and length > len(i.src):
            i.problem = "too_long"
    while True:
        active = plan.active()
        leaving = {(i.is_dir, key(i.src)) for i in active}
        wanted = Counter(key(i.dst) for i in active)
        new_dirs = {key(os.path.dirname(i.dst)) for i in active} - plan.taken
        clean = True
        for i in active:
            k = key(i.dst)
            if wanted[k] > 1:
                i.problem = "duplicate"
            elif k in new_dirs or k in plan.taken and (i.is_dir, k) not in leaving:
                i.problem = "exists"
            clean = clean and not i.problem
        if clean:
            break
    for i in plan.items:
        if i.leader and i.leader.problem and i.changed and i.checked:
            i.problem = i.problem or "leader"


def edit(plan: Plan, item: Item, new_name: str) -> bool:
    """Apply a name typed by the user. The extension cannot be changed."""
    old = os.path.basename(item.src)
    ext = "" if item.is_dir else split_name(old)[2]
    new = sanitize(new_name)
    if ext and new.casefold().endswith(ext.casefold()):
        new = new[:-len(ext)]
    new = sanitize(new)
    if not new:
        return False
    item.dst = os.path.join(os.path.dirname(item.dst), new + ext)
    item.checked, item.doubt = True, ""
    if item.leader:  # from now on it has its own name
        item.leader = None
    for i in plan.items:
        if i.leader is item:
            _attach(i, item, i.suffix)
    validate(plan)
    return True


def check(plan: Plan, items: list[Item], on: bool):
    chosen = set(map(id, items))
    for i in plan.items:
        if i.changed and (id(i) in chosen or i.leader and id(i.leader) in chosen):
            i.checked = on
    if on:  # a subtitle cannot go without its video
        for i in items:
            if i.leader and i.leader.changed:
                i.leader.checked = True
    validate(plan)


# --------------------------------------------------------------------------- apply and undo

@dataclass
class Result:
    done: int = 0
    failures: list[tuple[str, str]] = field(default_factory=list)   # (path, reason code)
    missing: int = 0
    root: str = ""


def data_dir() -> str:
    base = os.environ.get("RATTIB_DATA") or os.path.join(
        os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Rattib")
    return os.path.join(base, "journal")


def _reason(e: OSError) -> str:
    code = getattr(e, "winerror", None)
    if code in (32, 33):
        return "in_use"
    if isinstance(e, FileExistsError):
        return "exists"
    if isinstance(e, FileNotFoundError):
        return "missing"
    if isinstance(e, PermissionError):
        return "denied"
    return e.strerror or str(e)


def _present(path: str, other: str) -> bool:
    """Does path exist under exactly this name? Case matters only when it is all that differs from other."""
    if key(path) != key(other):
        return os.path.lexists(lp(path))
    try:
        return os.path.basename(path) in os.listdir(lp(os.path.dirname(path)))
    except OSError:
        return False


def _move(a: str, b: str):
    if key(a) != key(b) and os.path.lexists(lp(b)):
        raise FileExistsError(17, "exists", b)
    os.rename(lp(a), lp(b))  # on Windows this never replaces an existing file


def _steps(active: list[Item]):
    """(item, from, to, is_temporary) in a safe order: files, then folders deepest first."""
    token = f"{time.time_ns():x}"
    batches = defaultdict(list)
    for i in active:
        batches[-i.src.count(os.sep) if i.is_dir else -10**6].append(i)
    count = 0
    for _, batch in sorted(batches.items()):
        wanted = {key(i.dst) for i in batch}
        second = []
        for i in batch:
            if key(i.src) in wanted and key(i.src) != key(i.dst):
                count += 1
                temp = os.path.join(os.path.dirname(i.src), f".rattib-{token}-{count}.tmp")
                yield i, i.src, temp, True
                second.append((i, temp, i.dst, False))
            else:
                second.append((i, i.src, i.dst, False))
        yield from second


def apply(plan: Plan, journal_dir: str | None = None, progress=lambda done, total: None) -> Result:
    """Rename exactly what the preview shows. Raises OSError, with nothing renamed, if the journal cannot be written."""
    active = plan.active()
    out = Result(root=plan.root)
    if not active:
        return out
    steps = list(_steps(active))
    folders = []
    for i in active:
        parent = os.path.dirname(i.dst)
        chain = []
        while parent not in folders and not os.path.lexists(lp(parent)):
            chain.append(parent)
            parent = os.path.dirname(parent)
        folders += reversed(chain)

    journal_dir = journal_dir or data_dir()
    os.makedirs(journal_dir, exist_ok=True)
    path = os.path.join(journal_dir, f"{time.time_ns()}.jsonl")
    with open(path, "x", encoding="utf-8") as log:
        def write(sync=False, **line):
            log.write(json.dumps(line) + "\n")
            log.flush()  # survives a crash of the app; sync also survives a power cut
            if sync:
                os.fsync(log.fileno())

        lines = [dict(root=plan.root, time=time.time(), count=len(active))]
        lines += [dict(mkdir=d) for d in folders]
        lines += [{"from": a, "to": b, "temp": t} for _, a, b, t in steps]
        log.write("".join(json.dumps(x) + "\n" for x in lines))
        log.flush()
        os.fsync(log.fileno())  # the whole plan is on disk before the first rename

        for d in folders:
            try:
                os.mkdir(lp(d))
            except OSError:
                pass  # the renames into it will report the reason
        extra = len(steps)
        for n, (item, a, b, temp) in enumerate(steps):
            if item.result:
                write(fail=n)
                continue
            try:
                _move(a, b)
                write(ok=n, sync=temp or a != item.src)
                if not temp:
                    item.result = "done"
                    out.done += 1
                    if item.src == plan.root:
                        out.root = item.dst
            except OSError as e:
                item.result = _reason(e)
                out.failures.append((item.src, item.result))
                write(fail=n)
                if a != item.src:  # waiting under a temporary name: give the old name back
                    write(**{"from": a, "to": item.src, "temp": True})
                    try:
                        _move(a, item.src)
                        write(ok=extra, sync=True)
                    except OSError:
                        write(fail=extra)  # undo restores it
                    extra += 1
            if not temp:
                progress(out.done + len(out.failures), len(active))
        write(end=True, done=out.done)
    if not out.done and not any(os.path.lexists(lp(b)) for _, _, b, t in steps if t):
        _undo_folders(folders)
        os.unlink(path)
    return out


def _undo_folders(folders):
    for d in reversed(folders):
        try:
            os.rmdir(lp(d))  # only ever removes a folder that is empty
        except OSError:
            pass


def _read(path: str):
    lines = []
    with open(path, encoding="utf-8") as f:
        for raw in f:
            try:
                lines.append(json.loads(raw))
            except ValueError:
                pass  # a line cut short by a crash
    return lines


def last_operation(journal_dir: str | None = None):
    """Summary of the newest operation that can be undone, or None."""
    folder = journal_dir or data_dir()
    try:
        names = sorted((n for n in os.listdir(folder) if n.endswith(".jsonl")), reverse=True)
    except OSError:
        return None
    for n in names:
        try:
            lines = _read(os.path.join(folder, n))
        except OSError:
            continue
        if lines and "root" in lines[0]:
            end = next((x for x in lines if "end" in x), None)
            return dict(lines[0], path=os.path.join(folder, n), complete=bool(end),
                        count=end["done"] if end else lines[0]["count"])
    return None


def _happened(lines, steps) -> list[int]:
    """Which steps really ran. Marks are trusted; a step with no mark (crash, power cut) is judged from the disk.
    Steps through a temporary name are always marked and synced, so at most the last one of those is unmarked."""
    ok = {x["ok"] for x in lines if "ok" in x}
    failed = {x["fail"] for x in lines if "fail" in x}
    out, temps = [], set()
    for n, x in enumerate(steps):
        old, new = x["from"], x["to"]
        ran = n in ok
        if not ran and n not in failed:
            if x["temp"]:
                ran = _present(new, old)
            else:
                waiting = os.path.basename(old).startswith(".rattib-")
                ran = _present(new, old) and not _present(old, new) and (not waiting or old in temps)
        if ran:
            out.append(n)
            temps.add(new)
    return out


def undo(journal_dir: str | None = None, progress=lambda done, total: None) -> Result | None:
    """Reverse the newest operation. If it is interrupted or something is locked, it can simply be run again."""
    op = last_operation(journal_dir)
    if not op:
        return None
    lines = _read(op["path"])
    steps = [x for x in lines if "from" in x]
    undone = {x["undone"] for x in lines if "undone" in x}
    todo = [n for n in reversed(_happened(lines, steps)) if n not in undone]
    out = Result(root=op["root"])
    with open(op["path"], "a", encoding="utf-8") as log:
        log.write("\n")  # in case the last line was cut short
        for count, n in enumerate(todo, 1):
            old, new, temp = steps[n]["from"], steps[n]["to"], steps[n]["temp"]
            try:
                if _present(new, old):
                    _move(new, old)
                    out.done += not temp
                elif not _present(old, new):
                    out.missing += not temp
                log.write(json.dumps(dict(undone=n)) + "\n")
                log.flush()
                if temp or os.path.basename(old).startswith(".rattib-"):
                    os.fsync(log.fileno())
            except OSError as e:
                out.failures.append((new, _reason(e)))
                if os.path.isdir(lp(new)):
                    break  # the older steps are inside this folder: keep them for the next try
            progress(count, len(todo))
    _undo_folders([x["mkdir"] for x in lines if "mkdir" in x])
    if not out.failures:
        os.unlink(op["path"])
    return out
