"""
Builds ONE organised master folder (and zip) with every current hoop design:

طارات_التطريز_كل_الملفات/
  00_اقرأني_الأول.txt
  01_وردة_نصين_مزخرفة_من_الناحيتين/   مقاس_60_مم/ STL + 3MF_جاهز_للطباعة ...
  02_قلب_نصين_مزخرف_من_الناحيتين/
  03_وردة_حتة_واحدة/  أ_مزخرفة_من_الناحيتين / ب_مزخرفة_من_ناحية_واحدة
  04_قلب_مجسم_حتة_واحدة/  أ_... / ب_...
  05_احتياطي_وردة_من_غير_زخرفة/

Run the generators first (make_hoops_split.py, make_heart_split.py, make_hoops_v2.py [--smooth],
make_heart_puffy.py).
"""
import os, shutil, glob, zipfile

ROOT = "طارات_التطريز_كل_الملفات"
SIZES = (60, 80, 100)
BOM = "﻿"

SETTINGS = """
إعدادات Bambu Studio (Bambu Lab A1) — لكل الملفات:
  - PLA أو PLA Matte — فوهة 0.4 — 0.20mm Standard @BBL A1
  - Wall loops = 3 — Sparse infill = 15% Grid — البليتة Textured PEI
  - Support = مقفول (كل الملفات معمولة تتطبع من غير دعامات)
  - Top surface pattern = Monotonic line — Ironing = مقفول
  - ماتعملش Scale لأي قطعة (هيبوّظ تركيب الحلقة والمسامير).
  - لو الضهر فيه زخرفة بارزة على البليتة: Thick bridges = مقفول، Bridge flow = 0.85،
    سرعة الـ Bridge = 25–30، ومروحة الـ Bridges = 100%.
  - القلب المجسّم: كليك يمين على الإطار ← Variable layer height ← Adaptive علشان النفخة تطلع ناعمة.
"""

PINS = """
المسامير والتركيب:
  - المسامير منفصلة (ملف المسامير فيه 4: 3 + واحد احتياطي)، بتتطبع نايمة على البليتة.
  - كل نص فيه 3 خروم محفورة في الناحية المستوية. المسمار 2.5 مم والخرم 2.6 مم — مزنوق.
  1. دخّل المسامير التلاتة في خروم نص.
  2. اقلب النص التاني وحطه فوقه: المسامير بتدخل في خرومه، وخرم التعليق بيقابل بعضه.
  3. اضغطهم (ونقطة سوبر جلو في الخروم لو عايز تثبيت دايم).
  4. افرد القماش على الحلقة واضغط الإطار عليها لحد ما تسمع تكة.
  لو المسامير مش راضية تدخل → اطلب خرم 2.7 مم. لو سايبة → خرم 2.55 مم.
"""

SNAP = """
التركيب:
  1. افرد القماش على الحلقة البيضا.
  2. اضغط الإطار عليها لحد ما تسمع تكة (البروز اللي في نص الحلقة بيدخل في المجرى اللي جوه الإطار).
  3. شد القماش من الأطراف وقصّ الزيادة من ورا، وعلّق من خرم التعليق.
"""


SHAPE_SIZES = (30, 40, 60, 80, 100)
SHAPES_AR = [("round", "1_فتحة_دايرية", "دايرية"), ("oval", "2_فتحة_بيضاوي", "بيضاوي"),
             ("square", "3_فتحة_مربعة", "مربعة"), ("heart", "4_فتحة_قلب", "قلب")]

def files_shape(design, shape, sfx=""):
    def f(D):
        return [(f"stl/shp_{design}_{shape}_{D}mm{sfx}_all.stl", f"0_كل_الأجزاء_في_ملف_واحد_{D}مم.stl"),
                (f"stl/shp_{design}_{shape}_{D}mm{sfx}_half.stl", f"1_نص_الإطار_اطبعه_مرتين_{D}مم.stl"),
                (f"stl/shp_ring_{shape}_{D}mm{sfx}.stl", f"2_الحلقة_{D}مم.stl"),
                (f"stl/split_pins{sfx}{'_small' if D <= 40 else ''}.stl", "3_المسامير_4_قطع.stl")]
    return f

def dims_table(design, sfx=""):
    import trimesh
    lines = ["المقاس الخارجي للإطار (عرض × طول) لكل فتحة ومقاس:"]
    for shape, _, ar in SHAPES_AR:
        row = []
        for D in SHAPE_SIZES:
            t = trimesh.load(f"stl/shp_{design}_{shape}_{D}mm{sfx}_half.stl", process=False)
            e = t.bounds[1] - t.bounds[0]
            row.append(f"{D}: {e[0]:.0f}×{e[1]:.0f}")
        lines.append(f"  فتحة {ar:7s}: " + " | ".join(row) + " مم")
    return "\n".join(lines) + "\n"

def shape_variants(design, sfx=""):
    return [(folder, files_shape(design, shape, sfx), f"shp_{design}_{shape}_{{D}}mm{sfx}_plate_*.3mf") for shape, folder, _ in SHAPES_AR]

THIN_TXT = ("نسخة نحيفة: الحافة 5.2 مم بدل 7.2، وتخانة البتلات/النفخة أقل، والحلقة ارتفاعها 5.2 مم.\n"
            "الحلقة والمسامير بتوع النسخة النحيفة مختلفين عن العادية — استخدمهم مع بعض بس.\n"
            "المسامير النحيفة أقصر (2.8 مم) والخروم أقل عمق (1.6 مم).\n")

ALLINONE_TXT = ("\nملف واحد فيه كل الأجزاء: في كل فولدر STL فيه 0_كل_الأجزاء_في_ملف_واحد = النصين + الحلقة + المسامير مترتبين.\n"
                "  في Bambu Studio لما يسألك (Multi-part object) اختار No علشان يتفتحوا قطع منفصلة،\n"
                "  أو كليك يمين ← Split ← To objects. لو القطع أكبر من بليتة واحدة دوس A (Arrange) وهتتوزع على أكتر من بليتة.\n"
                "  باقي الملفات (1، 2، 3) نفس القطع كل واحدة لوحدها لو حابب.\n")

SMALL_TXT = ("\nمقاس 30 و40 (نسخة مصغّرة): الحلقة أرفع (2.2 مم)، الحافة أضيق، البتلات/حرف القلب أقرب للفتحة،\n"
             "والمسامير أصغر (1.8 مم في خرم 1.9 مم) وخرم التعليق 2.6 مم — ملف المسامير في فولدرات 30 و40 مختلف عن 60/80/100.\n")

OPENINGS_TXT = ("الفتحة اللي جوه (والحلقة) بأربع أشكال: دايرية، بيضاوي (أطول من عرضها)، مربعة (أركان مدوّرة)، قلب.\n"
                "المقاسات: 30، 40، 60، 80، 100 مم = عرض فتحة القماش.\n"
                "الحلقة لكل شكل ومقاس واحدة للوردة والقلب. المسامير نفس الملف لكل الأشكال.\n")

# design key -> (folder, readme text, image(s), list of variants)
# variant = (sub-folder or "", file builder(D) -> list of (src, dst-name-in-STL-folder), plate globs)
def files_split(prefix):
    def f(D):
        return [(f"stl/{prefix}_{D}mm_half.stl", f"1_نص_الإطار_اطبعه_مرتين_{D}مم.stl"),
                (f"stl/{prefix}_{D}mm_ring.stl", f"2_الحلقة_{D}مم.stl"),
                ("stl/split_pins.stl", "3_المسامير_4_قطع.stl")]
    return f

def files_onepiece(prefix, tag):
    def f(D):
        return [(f"stl/{prefix}_{D}mm_{tag}_frame.stl", f"1_الإطار_{D}مم.stl"),
                (f"stl/{prefix}_{D}mm_{tag}_ring.stl", f"2_الحلقة_{D}مم.stl")]
    return f

def plate_name(D, path, all_paths):
    if len(all_paths) == 1:
        return f"بليتة_جاهزة_{D}مم.3mf"
    k = all_paths.index(path) + 1
    return f"بليتة_{k}_من_{len(all_paths)}_{D}مم.3mf"

DESIGNS = [
 ("01_وردة_نصين_مزخرفة_من_الناحيتين",
  "طارة وردة — نصين متطابقين — مزخرفة من الناحيتين (من غير دعامات)\n"
  "==============================================================\n"
  "اطبع نص الإطار مرتين (الناحية المستوية على البليتة والزخرفة لفوق) + الحلقة + ملف المسامير.\n"
  "الزخرفة: وردة كبيرة على كل بتلة + وردة صغيرة بين كل بتلتين + خط متموّج على الحافة.\n"
  + OPENINGS_TXT + SMALL_TXT + ALLINONE_TXT + "\n" + dims_table("flower") + PINS,
  ["shapes_overview_60mm.png", "shapes_overview_30mm.png", "shapes_overview_100mm.png", "split_hoop_80mm.png"],
  shape_variants("flower"), SHAPE_SIZES),
 ("02_وردة_نصين_نحيفة",
  "طارة وردة — نصين متطابقين — مزخرفة من الناحيتين — نسخة نحيفة (من غير دعامات)\n"
  "==============================================================\n"
  + THIN_TXT +
  "اطبع نص الإطار مرتين (الناحية المستوية على البليتة والزخرفة لفوق) + الحلقة + ملف المسامير.\n"
  "الزخرفة: وردة كبيرة على كل بتلة + وردة صغيرة بين كل بتلتين + خط متموّج على الحافة.\n"
  + OPENINGS_TXT + SMALL_TXT + ALLINONE_TXT + "\n" + dims_table("flower", "_thin") + PINS.replace("الخرم 2.6 مم — مزنوق.", "الخرم 2.6 مم — مزنوق (عمقه 1.6 مم).") ,
  ["thin_vs_regular_60mm.png", "shapes_overview_60mm.png"],
  shape_variants("flower", "_thin"), SHAPE_SIZES),
 ("03_قلب_نصين_مزخرف_من_الناحيتين",
  "طارة قلب مجسّم — نصين متطابقين — منفوخ ومزخرف بقلوب من الناحيتين (من غير دعامات)\n"
  "==============================================================\n"
  "اطبع نص القلب مرتين (الناحية المستوية على البليتة والنفخة لفوق) + الحلقة + ملف المسامير.\n"
  "الزخرفة كلها قلوب: سلسلة قلوب على حرف القلب + سلسلة قلوب حوالين الفتحة + قلوب كبيرة وصغيرة بينهم.\n"
  "خرم التعليق في أعلى الحافة (فوق في النص)، والمسامير يمين وشمال وتحت.\n"
  + OPENINGS_TXT + SMALL_TXT + ALLINONE_TXT + "\n" + dims_table("heart") + PINS,
  ["shapes_overview_60mm.png", "heart_split_80mm.png", "heart_motif_map_80mm.png"],
  shape_variants("heart"), SHAPE_SIZES),
 ("04_قلب_نصين_نحيف",
  "طارة قلب مجسّم — نصين متطابقين — منفوخ ومزخرف بقلوب من الناحيتين — نسخة نحيفة (من غير دعامات)\n"
  "==============================================================\n"
  + THIN_TXT +
  "اطبع نص القلب مرتين (الناحية المستوية على البليتة والنفخة لفوق) + الحلقة + ملف المسامير.\n"
  + OPENINGS_TXT + SMALL_TXT + ALLINONE_TXT + "\n" + dims_table("heart", "_thin") + PINS.replace("الخرم 2.6 مم — مزنوق.", "الخرم 2.6 مم — مزنوق (عمقه 1.6 مم).") ,
  ["thin_vs_regular_60mm.png", "shapes_overview_60mm.png"],
  shape_variants("heart", "_thin"), SHAPE_SIZES),
 ("05_وردة_حتة_واحدة",
  "طارة وردة — الإطار حتة واحدة + حلقة بتكة (من غير دعامات)\n"
  "==============================================================\n"
  "أ: مزخرفة من الناحيتين — الضهر على البليتة وعليه الزخرفة بارزة والأرضية غاطسة.\n"
  "ب: مزخرفة من ناحية واحدة — الضهر مستوي.\n\n"
  "  مقاس 60: الوردة 113 مم — مقاس 80: 139 مم — مقاس 100: 165 مم (الإطار + الحلقة على بليتة واحدة)\n" + SNAP,
  ["motif_map_80mm.png", "back_map_80mm.png", "section_compare_80mm.png"],
  [("أ_مزخرفة_من_الناحيتين", files_onepiece("hoop", "2side"), "hoop_{D}mm_2side_plate*.3mf"),
   ("ب_مزخرفة_من_ناحية_واحدة", files_onepiece("hoop", "1side"), "hoop_{D}mm_1side_plate*.3mf")], SIZES),
 ("06_قلب_مجسم_حتة_واحدة",
  "طارة قلب مجسّم (منفوخ لحد ~12 مم) — بنفس مقاس الوردة — الإطار حتة واحدة + حلقة دايرية بتكة (من غير دعامات)\n"
  "==============================================================\n"
  "الزخرفة كلها قلوب: سلسلة قلوب صغيرة ماشية على حرف القلب + قلوب كبيرة وصغيرة جوه.\n"
  "أ: مزخرف من الناحيتين (نفس الزخرفة بارزة على الضهر والأرضية غاطسة — Bridges أقل من 8 مم).\n"
  "ب: مزخرف من ناحية واحدة (الضهر مستوي).\n"
  "خرم التعليق في أعلى الحافة الدايرية.\n\n"
  "  مقاس 60 : القلب 106 × 106 مم — الإطار ~20 جم\n"
  "  مقاس 80 : القلب 131 × 132 مم — الإطار ~28 جم\n"
  "  مقاس 100: القلب 157 × 158 مم — الإطار ~38 جم\n"
  "  (كل مقاس: الإطار + الحلقة على بليتة واحدة)\n" + SNAP,
  ["heart_puffy_80mm.png", "heart_motif_map_80mm.png"],
  [("أ_مزخرف_من_الناحيتين", files_onepiece("heartp", "2side"), "heartp_{D}mm_2side_plate*.3mf"),
   ("ب_مزخرف_من_ناحية_واحدة", files_onepiece("heartp", "1side"), "heartp_{D}mm_1side_plate*.3mf")], SIZES),
 ("07_احتياطي_وردة_من_غير_زخرفة",
  "نسخة احتياطي: نفس طارة الوردة الحتة الواحدة بس من غير زخرفة (لو الـ Slicer علّق).\n"
  "==============================================================\n" + SNAP,
  [],
  [("أ_من_الناحيتين", files_onepiece("hoop", "2side_smooth"), "hoop_{D}mm_2side_smooth_plate*.3mf"),
   ("ب_من_ناحية_واحدة", files_onepiece("hoop", "1side_smooth"), "hoop_{D}mm_1side_smooth_plate*.3mf")], SIZES),
]

INDEX = BOM + """طارات التطريز — كل الملفات (Bambu Lab A1)
==========================================
كل تصميم في فولدر لوحده. التصميمات النصين (01 لـ 04) جواهم فولدر لكل شكل فتحة (دايرية / بيضاوي / مربعة / قلب)
وجوه كل شكل فولدر لكل مقاس (30 / 40 / 60 / 80 / 100 مم). باقي التصميمات: فولدر لكل مقاس (60 / 80 / 100).
وجوه كل مقاس:
   STL/                    ← القطع لوحدها، مترقّمة بالترتيب (اطبع كل واحدة على حسب اسمها)
   3MF_جاهز_للطباعة/       ← نفس القطع مترتبة على بليتة A1 — افتحه في Bambu Studio واطبع على طول

01_وردة_نصين_مزخرفة_من_الناحيتين   ← نصين متطابقين + حلقة + مسامير — 4 أشكال فتحة × 5 مقاسات
02_وردة_نصين_نحيفة                 ← نفس 01 بس أنحف وأخف (حافة 5.2 مم)
03_قلب_نصين_مزخرف_من_الناحيتين     ← قلب منفوخ من الناحيتين: نصين + حلقة + مسامير — 4 أشكال × 5 مقاسات
04_قلب_نصين_نحيف                   ← نفس 03 بس أنحف وأخف
05_وردة_حتة_واحدة                  ← إطار حتة واحدة + حلقة بتكة (أ: من الناحيتين، ب: من ناحية واحدة)
06_قلب_مجسم_حتة_واحدة              ← قلب منفوخ حتة واحدة + حلقة دايرية (أ / ب)
07_احتياطي_وردة_من_غير_زخرفة        ← نفس 05 من غير زخرفة
08_صور_وجدول_الأبعاد                ← صور كل الأشكال + جدول الطول والعرض والارتفاع

الحلقات: في 01 و03 الحلقة لكل شكل ومقاس واحدة للوردة والقلب (وكمان 02 و04 مع بعض). و05 و06 نفس الحلقة الدايرية.\nماتخلطش حلقات/مسامير النسخة النحيفة مع العادية.
""" + SETTINGS

def build():
    shutil.rmtree(ROOT, ignore_errors=True)
    os.makedirs(ROOT)
    with open(os.path.join(ROOT, "00_اقرأني_الأول.txt"), "w", encoding="utf-8") as fh:
        fh.write(INDEX)
    for folder, text, images, variants, sizes in DESIGNS:
        dpath = os.path.join(ROOT, folder); os.makedirs(dpath)
        with open(os.path.join(dpath, "اقرأني.txt"), "w", encoding="utf-8") as fh:
            fh.write(BOM + text + SETTINGS)
        if images:
            ipath = os.path.join(dpath, "صور"); os.makedirs(ipath)
            for k, img in enumerate(images, 1):
                shutil.copy(img, os.path.join(ipath, f"صورة_{k}.png"))
        for sub, files, plate_glob in variants:
            vpath = os.path.join(dpath, sub) if sub else dpath
            for D in sizes:
                spath = os.path.join(vpath, f"مقاس_{D}_مم")
                os.makedirs(os.path.join(spath, "STL")); os.makedirs(os.path.join(spath, "3MF_جاهز_للطباعة"))
                for src, name in files(D):
                    shutil.copy(src, os.path.join(spath, "STL", name))
                plates = sorted(glob.glob(os.path.join("stl", plate_glob.format(D=D))))
                assert plates, (folder, sub, D)
                for p in plates:
                    shutil.copy(p, os.path.join(spath, "3MF_جاهز_للطباعة", plate_name(D, p, plates)))
    # previews + dimension table
    xp = os.path.join(ROOT, "08_صور_وجدول_الأبعاد"); os.makedirs(xp)
    shutil.copy("جدول_الأبعاد.md", os.path.join(xp, "جدول_الأبعاد.md"))
    for src, name in [(f"shapes_overview_{D}mm.png", f"شكل_كل_الطارات_مقاس_{D}_مم.png") for D in (30, 40, 60, 100)] + [
            ("thin_vs_regular_60mm.png", "العادي_والنحيف_مقاس_60_مم.png"),
            ("hearts_decoration_30_60mm.png", "زخرفة_القلوب_30_و60_مم.png")]:
        if os.path.exists(src): shutil.copy(src, os.path.join(xp, name))
    # zips: everything, and STL only
    def zipdir(out, only_stl=False):
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for base, _, names in sorted(os.walk(ROOT)):
                for n in sorted(names):
                    full = os.path.join(base, n)
                    if only_stl and n.endswith(".3mf"): continue
                    z.write(full, full)
        zz = zipfile.ZipFile(out)
        print(out, len(zz.namelist()), "files", round(os.path.getsize(out) / 1e6, 1), "MB", "ok" if zz.testzip() is None else "BAD")
    zipdir(ROOT + ".zip")
    zipdir(ROOT + "_STL_بس.zip", only_stl=True)
    for folder, *_ in DESIGNS:                         # one STL-only zip per design (easy to send / download)
        with zipfile.ZipFile(f"{folder}_STL.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for base, _, names in sorted(os.walk(os.path.join(ROOT, folder))):
                for n in sorted(names):
                    if n.endswith(".3mf"): continue
                    full = os.path.join(base, n); z.write(full, full)
        print(f"{folder}_STL.zip", round(os.path.getsize(f"{folder}_STL.zip") / 1e6, 1), "MB")
        # compact zip: only the single all-parts STL of every shape / size (+ the readme)
        if os.path.isdir(os.path.join(ROOT, folder)) and any("0_كل_الأجزاء" in n for _, _, ns in os.walk(os.path.join(ROOT, folder)) for n in ns):
            zn = f"{folder}_ملف_واحد_لكل_طارة.zip"
            with zipfile.ZipFile(zn, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
                for base, _, names in sorted(os.walk(os.path.join(ROOT, folder))):
                    for n in sorted(names):
                        if n.startswith("0_كل_الأجزاء") or n == "اقرأني.txt":
                            full = os.path.join(base, n)
                            z.write(full, full.replace(os.sep + "STL" + os.sep, os.sep))
            print(zn, round(os.path.getsize(zn) / 1e6, 1), "MB")

if __name__ == "__main__":
    build()
