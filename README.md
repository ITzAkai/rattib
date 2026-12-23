<div dir="rtl">

# رتّب

تطبيق لويندوز يرتب أسماء المجلدات والملفات التي بداخلها بضغطة زر واحدة: مستندات وصور ودروس وموسيقى وتنزيلات ومقاطع. يعمل على جهازك مباشرة، من دون متصفح ومن دون إنترنت.

![واجهة رتّب](assets/screenshot.png)

## التشغيل

نزّل `Rattib.exe` من صفحة Releases وشغّله. لا يحتاج إلى تثبيت.

1. اختر مجلدا أو أفلته على النافذة.
2. راجع الأسماء الجديدة في الجدول. انقر الاسم مرتين إذا أردت تعديله.
3. اضغط «طبّق التسمية».

زر «تراجع عن آخر عملية» يعيد الأسماء السابقة، حتى لو أغلقت التطبيق أو انقطع في منتصف العمل.

## الأوضاع

| الوضع | قبل | بعد |
|---|---|---|
| ترتيب تلقائي | `Lecture_2.pdf` | `Lecture 02.pdf` |
| ترقيم متسلسل | `IMG_4471.jpg` | `Trip 01.jpg` |
| بحث واستبدال | `Report draft.docx` | `Report final.docx` |
| تنظيف الأسماء | `My.Movie.2019.1080p.x265-GRP.mkv` | `My Movie (2019).mkv` |
| حلقات ومسلسلات | `[Group] Naruto - 05 [1080p].mkv` | `Naruto - S01E05.mkv` |

**ترتيب تلقائي** هو الوضع الأول، ويناسب أي مجلد:

- يضع مسافات مكان الشرطات السفلية والنقاط، ويحذف أسماء المواقع مثل `[www.site.com]`.
- يوحّد خانات الأرقام في السلسلة الواحدة: `الدرس 1` و`الدرس 2` و`الدرس 10` تصبح `الدرس 01` و`الدرس 02` و`الدرس 10`.
- يحذف `(1)` و`- Copy` و`- نسخة` إذا لم يكن في المجلد ملف بالاسم نفسه.
- لا يغيّر التواريخ والسنوات وأرقام الإصدارات وأسماء صور الكاميرا والرموز مثل `INV-2023-001`.
- لا يغيّر ملفات البرمجة ولا صفحات الويب المحفوظة، لأن ملفاتها تشير إلى بعضها بالاسم.
- إذا لم يتأكد أن الأرقام سلسلة، مثل `Windows 7` و`Windows 10`، يعرضها تحت «تحتاج نظرك» ولا يغيّرها إلا إذا حددتها.

**بحث واستبدال** يغيّر كلمة في كل الأسماء، أو يضيف نصا في البداية أو النهاية، أو يغيّر حالة الحروف الإنجليزية. لا يغيّر امتداد الملف.

**تنظيف الأسماء** أقوى من الترتيب التلقائي: يحذف وسوم الجودة واسم فريق الإصدار من كل ملف، ولا يغيّر الأرقام.

**حلقات ومسلسلات**:

- يقرأ الترقيم الإنجليزي والعربي، مثل `S02E03` و`EP07` و`الحلقة ٥`.
- إذا كان اسم الملف رقما فقط، يأخذ العنوان والموسم من اسم المجلد.
- ملفات الترجمة تتبع الفيديو وتحتفظ بلغتها، مثل `.ar.srt`.
- خيار «ابدأ كل موسم من 1» يصلح الترقيم المتصل بين المواسم: 13 و14 و16 تصبح 1 و2 و4. مكان الحلقة الناقصة يبقى ظاهرا. إذا أردت أرقاما متتالية بلا فراغات فاستخدم الترقيم المتسلسل.
- الحلقات الخاصة وشارات البداية والنهاية تحتفظ بتسميتها، مثل `OVA 2` و`NCOP1`، ولا تأخذ رقم حلقة عادية.
- الرقم المشكوك فيه، مثل `Mob Psycho 100.mkv`، يظهر تحت «تحتاج نظرك» ولا يتغير إلا إذا حددته.

## حماية ملفاتك

- لا يحذف ملفا ولا يكتب فوق ملف. الأسماء المتعارضة تظهر في الجدول وتبقى كما هي.
- يتجاوز الملفات المخفية والتنزيلات غير المكتملة والاختصارات ومجلدات البرامج والمشاريع البرمجية.
- يرفض العمل على قرص كامل أو مجلد ويندوز أو مجلدات البرامج أو مجلد حسابك كاملا.
- سجل التراجع محفوظ في `%LOCALAPPDATA%\Rattib`.

</div>

---

# Rattib (English)

A Windows desktop app that tidies the names of folders and the files inside them with one button: documents, photos,
courses, music, downloads and videos. The interface is Arabic. It works offline.

Run `Rattib.exe`, pick or drop a folder, check the preview, press the button. Double-click a new name to change it. The
undo button restores the previous names, including after a restart or a crash.

**Modes**

| Mode | Before | After |
|---|---|---|
| Automatic (default) | `Lecture_2.pdf` | `Lecture 02.pdf` |
| Running numbers | `IMG_4471.jpg` | `Trip 01.jpg` |
| Find and replace | `Report draft.docx` | `Report final.docx` |
| Clean names | `My.Movie.2019.1080p.x265-GRP.mkv` | `My Movie (2019).mkv` |
| Episodes and series | `[Group] Naruto - 05 [1080p].mkv` | `Naruto - S01E05.mkv` |

The automatic mode fixes separators and spacing, removes site tags and copy leftovers, and gives the numbers of a series
one width so they sort correctly. It keeps dates, years, versions, camera names and codes such as `INV-2023-001`, and it
does not touch source code or saved web pages. If it is not sure that numbers form a series, it lists them for you and
leaves them unticked. Find and replace can also add text at either end and change the case of Latin letters. File
extensions never change.

**Safety.** Nothing is overwritten or deleted. Conflicts are shown and left alone. Hidden files, unfinished downloads,
links, program folders and code projects are skipped. Whole drives, Windows, Program Files and the profile root are
refused. Every step is written to `%LOCALAPPDATA%\Rattib` before the first rename.

**Limits.** Episode titles are dropped from the new name. Titles are read from file and folder names, not looked up
online. Closing gaps in episode numbers is done by the running-numbers mode, because the episodes mode keeps a missing
episode's place.

## Build

Windows 10 or 11, Python 3.14.

```powershell
.\build.ps1
```

The exe is written to `dist\Rattib.exe`. Tests alone: `python -m unittest discover -s tests`. Screens of every state:
`python tests/shots.py SAMPLES_FOLDER PNG_FOLDER`.

## References

The Jellyfin, anitopy and tvnamer pages were read directly. The others were read as search-result summaries.

| Source | Used for |
|---|---|
| [Jellyfin: TV shows](https://jellyfin.org/docs/general/server/media/shows/) | `Season 01` folders, `S01E01-E02`, `.ar.srt` suffixes, reserved characters, and keeping a descriptive name for specials instead of an invented `S00E` number |
| [Plex: naming TV show files](https://support.plex.tv/articles/naming-and-organizing-your-tv-show-files/) | `s02e18-e19` for multi-episode files, `Season 00` for specials |
| [anitopy](https://github.com/igorcmoura/anitopy) and its [number parser](https://raw.githubusercontent.com/igorcmoura/anitopy/master/anitopy/parser_number.py) | Order of episode patterns, `01v2`, only `.5` as a fraction, years rejected as episodes, and a test file name |
| [tvnamer](https://github.com/dbr/tvnamer) | Scene and fansub patterns, multi-episode separator, Windows-safe names |
| [FileBot: history](https://www.filebot.net/help/history.html) | Undo that is stored on disk and works in a later session |
| [Advanced Renamer: name collision rules](https://www.advancedrenamer.com/user_guide/name_collision_rules) and [undo batch](https://advancedrenamer.com/user_guide/undo_batch) | Skipping collisions by default instead of adding a number, undo per batch |
| [Microsoft: naming files](https://learn.microsoft.com/en-us/windows/win32/fileio/naming-a-file) | Reserved names, trailing dots and spaces, path length |
