#!/usr/bin/env python3
"""Maintainer's tool: pair the Persian and Arabic originals with the English passages.

    python3 scripts/originals.py            download what changed and write data/originals.jsonl.gz
    python3 scripts/originals.py --check 20 also print random pairs to read through

The two editions share no passage numbers. Printed numbers (Hidden Word 12, paragraph 41) are matched first.
Between them, paragraphs are aligned by length and by proper names. A pair the alignment is not sure of is
marked, and the reader is told so.
"""
import argparse
import gzip
import json
import math
import os
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bahai as b  # noqa: E402

LIST = b.NEW + "/fa/library/authoritative-texts/downloads"
OUT = Path(__file__).resolve().parent.parent / "data" / "originals.jsonl.gz"
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
# Only works whose English is a translation of these texts. Compilations mix in letters first written in English.
WORKS = ("hidden-words gleanings-writings-bahaullah prayers-meditations kitab-i-aqdas kitab-i-iqan epistle-son-wolf "
         "gems-divine-mysteries tabernacle-unity selections-writings-bab selections-writings-abdul-baha "
         "secret-divine-civilization memorials-faithful tablets-divine-plan will-testament-abdul-baha "
         "travelers-narrative tablet-auguste-forel tablets-hague-abdul-baha twelve-table-talks-abdul-baha").split()

PRAYERS = {"Long Obligatory Prayer": "صلات کبير", "Medium Obligatory Prayer": "صلات وسطی",
           "Short Obligatory Prayer": "صلات صغير", "Prayer for the Dead": "صلات ميّت"}

NAMES = [(re.compile(e), re.compile(f)) for e, f in (
    (r"\bMoses\b", "موسی|کلیم"), (r"\bJesus|Christ\b|Messiah|Son of Mary", "عیسی|مسیح|ابن مریم|روح اللّه"),
    (r"\bAbraham\b", "ابراهیم|خلیل"), (r"\bNoah\b", "نوح"), (r"\bJoseph\b", "یوسف"), (r"\bPharaoh", "فرعون"),
    (r"\bEgypt", "مصر"), (r"\bPersia|\bÍrán", "ایران|عجم|فرس"), (r"Israel", "اسرآ?ئ?یل"), (r"Sinai", "سینا|طور"),
    (r"‘Akká", "عکّ?ا"), (r"Baghdád|Baghdad", "بغداد"), (r"Karbilá", "کربلا"), (r"Qur’án", "قرآن|فرقان"),
    (r"Gospel|Evangel", "انجیل"), (r"Torah|Pentateuch", "تورات|توراة"), (r"Ádhirbáyján", "آذربایجان"),
    (r"Ṭihrán", "طهران"), (r"Shíráz", "شیراز"), (r"Iṣfahán", "اصفهان"), (r"Tabríz", "تبریز"), (r"Ṣádiq", "صادق"),
    (r"Constantinople", "اسلامبول|استانبول|قسطنطنیّ?ه|مدینهٔ کبیره|آستانه"), (r"Adrianople", "ادرنه|ارض سرّ"),
    (r"Ḥusayn", "حسین"), (r"Muḥammad", "محمّد"), (r"‘Alí\b", "علی"), (r"Yazd", "یزد"), (r"Khurásán", "خراسان"),
    (r"America|United States", "امریک|ایالات"), (r"Europe", "اروپ|فرنگ"), (r"\bParis\b", "پاریس"), (r"Chicago", "شیکاغو"),
    (r"Canada", "کانادا"), (r"Alaska", "آلاسکا"), (r"Japan", "ژاپان|ژاپون|یابان"), (r"Africa", "افریک|افریق"),
    (r"Covenant", "میثاق|عهد|پیمان"), (r"\bjustice|equity", "عدل|عدالت|انصاف|قسط"), (r"\bChina|Chinese", "چین"),
    (r"\bfast(ing)?\b", "صوم|روزه|صیام"), (r"[Pp]aradise", "رضوان|فردوس|جنّت|بهشت"), (r"\bnightingale|\bdove|\bbird",
     "بلبل|ورقآ?ء?|طیر|طیور|حمام|مرغ|عندلیب|دیک"), (r"\blamp|\bcandle", "سراج|چراغ|شمع|مصباح"), (r"\bchild", "طفل|اطفال|ولد|فرزند|کودک"),
    (r"\bwar\b|\bwarfare", "جنگ|حرب|محاربه|قتال"), (r"\bpeace\b", "صلح|سلام|سلم"), (r"\bking|\bsovereign|\bmonarch",
     "ملوک|سلطان|سلاطین|ملک|پادشاه|شاه"), (r"\bArk\b", "سفینه|فلک|کشتی"), (r"\bwine\b", "خمر|رحیق|صهبا|باده|سلسبیل"),
    (r"\bdivines\b", "علما"), (r"\bmother", "امّ|مادر|والده"), (r"\bfather", "اب|پدر|والد"), (r"\bship|\bsea\b|\bocean",
     "بحر|دریا|بحور|یمّ|محیط"), (r"\btree\b", "شجر|درخت|سدره"), (r"\bsword", "سیف|سیوف|شمشیر"))]
HELD_OUT = NAMES[::3]  # not used by the alignment, so that they can test it
USED = [x for i, x in enumerate(NAMES) if i % 3]


def numbered(text):
    m = re.match(r"(\d{1,3}(?:\.\d{1,3})?)[-.\s]", text.translate(DIGITS) + " ")
    return m.group(1) if m else None


def lone(text):
    """The number when a paragraph is nothing but a number."""
    m = re.fullmatch(r"[\W_]*(\d{1,3})[\W_]*", text.translate(DIGITS))
    return m.group(1) if m else None


ROMAN = dict(I=1, V=5, X=10, L=50, C=100, D=500)


def arabic(s):
    v = [ROMAN[c] for c in s]
    return sum(-a if a < n else a for a, n in zip(v, v[1:] + [0]))


def english(db, slug):
    """[key, id, text] of each translated paragraph; key is a printed number when there is one."""
    out, last, part, n_ = [], None, 0, None
    for r in db.execute("select * from passages where slug=? order by seq", (slug,)):
        sec, text = r["section"] or "", r["text"]
        if sec.startswith(("Notes", "Key to", "Preface", "Introduction", "A Description", "Glossary")):
            continue
        if slug == "kitab-i-aqdas" and not sec.startswith(("The Kitáb-i-Aqdas", "Some Supp", "Questions")):
            continue
        if r["author"] == b.EDITORIAL or re.match(r"\((Prayers and Meditations by|Tablets of) Bahá’u’lláh\b.{0,40}\)$", text):
            continue
        key = None
        top = sec.split(" › ")[0]
        if top != last or slug == "tablets-divine-plan" and r["unit"] > n_ + 1:  # two Tablets share a title
            last, part = top, part + 1
        n_ = r["unit"]
        m = re.search(r"No\. (\w+)$", sec)
        if slug in ("gleanings-writings-bahaullah", "prayers-meditations"):
            key = str(arabic(m.group(1))) if m else None
        elif slug == "selections-writings-abdul-baha":
            key = m.group(1) if m else None
        elif slug == "twelve-table-talks-abdul-baha":
            key = (m.group(1) if m else "?") + "." + (numbered(text) or "")
            if out and out[-1][0] == "10.13" and key == "10.":
                key = "10.13"  # the names of the Letters of the Living, one paragraph in the original
        elif slug == "will-testament-abdul-baha":
            n = numbered(text)
            key = n.split(".")[0] if n else out[-1][0] if out else None
        elif slug == "kitab-i-aqdas" and part == 3:
            key = "3:" + m.group(1)
        elif slug == "kitab-i-aqdas" and part == 2:
            inside = (out[-1][0] or "").replace("title ", "") if out else ""
            key = "title " + PRAYERS[text] if text in PRAYERS else inside if inside in PRAYERS.values() else None
        elif slug in ("hidden-words", "kitab-i-aqdas", "tabernacle-unity"):
            n = numbered(text)
            key = "%d:%s" % (part, n.split(".")[-1]) if n else None
            if slug == "tabernacle-unity" and "No. 5" in sec and n:
                key = "5:" + n.split(".")[-1]
        elif slug in ("memorials-faithful", "tablets-divine-plan"):
            key = str(part)
        out.append([key, r["id"], text])
    return out


def original(slug, doc):
    body = b.body_of(doc)
    blocks, out = b.parse_blocks(body), []
    part, chapter, skip = 0, None, slug in ("kitab-i-aqdas", "tabernacle-unity")
    for x in blocks:
        text, key = x["text"], None
        if text.startswith("این سند از کتابخانه") or text.startswith("آخرین ویراستاری"):
            break
        if text.startswith("[یادداشت") or x["head"] and re.match("یادداشت|تلخيص و تدوين", text):
            break
        if x["head"] == 1 and not out or re.match("اثر حضرت|اذکار و ادعیۀ حضرت|جمع\u200cآوری توسّط|حضرت عبدالبهاء$|عزّ اسمه الأعلی$", text):
            continue
        if slug == "tablets-divine-plan" and re.match("(لوح|که) بافتخار|لوح مبارکی است که", text):
            continue
        if slug == "kitab-i-aqdas" and text.startswith("توضيح مربوط"):
            skip = True  # the editors' note under this heading, one paragraph long
            continue
        if slug == "kitab-i-aqdas" and skip and part == 2:
            skip = False
            continue
        if slug == "kitab-i-aqdas" and x["head"]:
            starts = {"کتاب اقدس": 1, "ملحقاتی بر": 2, "رسالۀ ”سؤال": 3}
            hit = [v for k, v in starts.items() if text.startswith(k)]
            if hit:
                part, skip, chapter = hit[0], False, None
                continue
        if slug == "tabernacle-unity" and x["head"]:
            hit = [v for k, v in (("لوح مانکچی", 1), ("پاسخ به", 2), ("لوح هفت", 3), ("دو لوح", 4)) if text.startswith(k)]
            if hit:
                part, skip = hit[0], False
                continue
        if slug == "hidden-words" and re.match("کلمات مکنونهٔ (عربی|فارسی)", text):
            part, chapter = part + 1, None
            continue
        if slug == "will-testament-abdul-baha" and text.startswith("[بخش"):
            part += 1
            continue
        if skip:
            continue
        n = lone(text)
        if n:
            if slug == "tabernacle-unity" and part == 4 and n == "5" and (chapter or 0) and int(chapter) >= 13:
                part = 5
            chapter = n
            continue
        if slug in ("gleanings-writings-bahaullah", "prayers-meditations", "selections-writings-abdul-baha",
                    "memorials-faithful", "tablets-divine-plan"):
            key = chapter
        elif slug == "twelve-table-talks-abdul-baha":
            key = (chapter or "?") + "." + (numbered(text) or "")
        elif slug == "will-testament-abdul-baha":
            key = str(part) if part else None
        elif slug in ("kitab-i-aqdas", "tabernacle-unity", "hidden-words"):
            key = "%d:%s" % (part, chapter) if chapter else None
            if slug == "kitab-i-aqdas" and part == 2:
                inside = (out[-1][0] or "").replace("title ", "") if out else ""
                key = "title " + text if text in PRAYERS.values() else inside if inside in PRAYERS.values() else None
            if slug == "hidden-words" and sum(r[0] == key for r in out) == 2:
                key = None  # the call, then the text; what follows introduces the next one or closes the book
        if slug == "will-testament-abdul-baha" and not part:
            continue
        out.append([key, x["id"], text])
    return out


def chunks(rows):
    """[(key, rows)] in order; a run without a key joins nothing."""
    out = []
    for r in rows:
        if not out or out[-1][0] != r[0]:
            out.append((r[0], []))
        out[-1][1].append(r)
    return out


def anchor(en, fa):
    """Pairs of stretches to align: cut wherever both sides print the same number once, in the same order."""
    a, c = chunks(en), chunks(fa)
    once = lambda s: {k: i for i, (k, _) in enumerate(s) if k and sum(x[0] == k for x in s) == 1}
    i1, i2 = once(a), once(c)
    shared = [(i1[k], i2[k]) for k in i1 if k in i2]
    best = []  # longest run that keeps the order on both sides
    for p in sorted(shared):
        if not best or p[1] > best[-1][1]:
            best.append(p)
    out, i, j = [], 0, 0
    flat = lambda s: [r for _, g in s for r in g]
    for x, y in best:
        if x > i or y > j:
            out.append((flat(a[i:x]), flat(c[j:y]), False))
        out.append((a[x][1], c[y][1], True))
        i, j = x + 1, y + 1
    out.append((flat(a[i:]), flat(c[j:]), False))
    return [s for s in out if s[0] or s[1]], len(shared) - len(best)


STEPS = {(1, 1): .93, (1, 2): .022, (2, 1): .022, (1, 3): .006, (3, 1): .006, (2, 2): .004, (1, 0): .003, (0, 1): .003,
         (1, 4): .002, (4, 1): .002}


_known = {}


def facts(r, side):
    """(letters, which of the names occur) of one paragraph."""
    k = (side, r[1], len(r[2]))
    if k not in _known:
        _known[k] = (len(re.sub(r"[\W\d_]+", "", r[2])), sum(1 << i for i, x in enumerate(USED) if x[side].search(r[2])))
    return _known[k]


def size(rows, side=0):
    return sum(facts(r, side)[0] for r in rows)


def likeness(en, fa, ratio):
    """log-likelihood that these paragraphs say the same thing, from their length and the names in them."""
    le, lf = size(en), size(fa, 1) * ratio
    d = (le - lf) / math.sqrt(6.5 * (le + lf) / 2 * 1.9 + 60)
    x = y = 0
    for r in en:
        x |= facts(r, 0)[1]
    for r in fa:
        y |= facts(r, 1)[1]
    count = lambda v: bin(v).count("1")
    return -d * d / 2 + 1.1 * count(x & y) - .7 * count(x & ~y) - .25 * count(y & ~x)


def logsum(v):
    m = max(v)
    return m + math.log(sum(math.exp(x - m) for x in v)) if m > -math.inf else m


def align(en, fa, ratio):
    """Most likely pairing of two stretches: [(en rows, fa rows, probability)]."""
    n, m = len(en), len(fa)
    slope = m / max(n, 1)
    near = lambda i, j: abs(j - i * slope) <= max(25, .12 * m)
    step = {}
    for i in range(n + 1):
        for j in range(m + 1):
            if near(i, j):
                for (p, q), prior in STEPS.items():
                    if i + p <= n and j + q <= m and near(i + p, j + q):
                        step[i, j, p, q] = math.log(prior) + (
                            likeness(en[i:i + p], fa[j:j + q], ratio) if p and q else -7)
    INF = -math.inf
    fwd, back, best, come = {(0, 0): 0.0}, {(n, m): 0.0}, {(0, 0): 0.0}, {}
    into = {}
    for (i, j, p, q), s in step.items():
        into.setdefault((i + p, j + q), []).append((i, j, p, q, s))
    cells = sorted({(i, j) for i, j, _, _ in step} | {(n, m), (0, 0)})
    for c in cells:
        v = [(x, s) for x in into.get(c, []) for s in [x[4]] if x[:2] in fwd]
        if v:
            fwd[c] = logsum([fwd[x[:2]] + s for x, s in v])
            k = max(v, key=lambda t: best[t[0][:2]] + t[1])
            best[c], come[c] = best[k[0][:2]] + k[1], k[0]
    for c in reversed(cells):
        v = [back[c[0] + p, c[1] + q] + step[c[0], c[1], p, q] for p, q in STEPS
             if (c[0], c[1], p, q) in step and (c[0] + p, c[1] + q) in back]
        if v:
            back[c] = logsum(v)
    if (n, m) not in best:
        return [(en, fa, 0.0)]
    out, c = [], (n, m)
    while c != (0, 0):
        i, j, p, q, s = come[c]
        out.append((en[i:i + p], fa[j:j + q], math.exp(min(0, fwd[i, j] + s + back[c] - fwd[n, m]))))
        c = (i, j)
    return out[::-1]


def pair(slug, en, fa):
    """[(en rows, fa rows, sure, number of the printed section that both sides share)]"""
    stretches, crossed = anchor(en, fa)
    ratio = sum(size(x) for x, y, k in stretches if x and y) / max(1, sum(size(y, 1) for x, y, k in stretches if x and y))
    beads = []
    for n, (x, y, keyed) in enumerate(stretches):
        part = n if keyed else None
        if not x or not y:
            beads.append((x, y, False, None))
        elif keyed and (len(x) == 1 or len(y) == 1):
            beads.append((x, y, True, part))
        else:
            r = size(x) / max(1, size(y, 1))  # a stretch of known extent gives its own ratio
            found = align(x, y, r if size(y, 1) > 1500 else ratio)
            sure = [bool(e and f) and p >= .97 for e, f, p in found]
            for i, (e, f, p) in enumerate(found):  # a short line beside a doubtful match is doubtful too
                beside = all(sure[max(0, i - 1):i] + sure[i + 1:i + 2])
                beads.append((e, f, sure[i] and (beside or size(e) > 60), part))
    return beads, ratio, crossed


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--check", type=int, default=0)
    a.add_argument("--work", action="append")
    a.add_argument("--cache", default=str(b.HOME / "originals"))
    a = a.parse_args()
    db, cache = b.connect(), Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    listing = b.fetch(LIST)
    found = {p.split("/")[-1].split(".xhtml")[0]: p for p in re.findall(r'href="(/fa/library/[^"]+\.xhtml[^"]*)"', listing)}
    lines, hit, tested, chance, chosen = [], 0, 0, 0, []
    for slug in a.work or WORKS:
        if slug not in found:
            sys.exit("not in the Persian list any more: " + slug)
        version = found[slug].partition("?")[2]
        f = cache / ("%s.%s.xhtml" % (slug, version))
        if not f.exists():
            f.write_text(b.fetch(b.NEW + found[slug]), encoding="utf-8")
        doc = f.read_text(encoding="utf-8")
        en, fa = english(db, slug), original(slug, doc)
        beads, ratio, crossed = pair(slug, en, fa)
        title = b.plain(re.search(r"(?s)<h1\b[^>]*>(.*?)</h1>", b.body_of(doc)).group(1))
        lines.append(dict(work=slug, title=title, version=version))
        good = sum(len(e) for e, f_, s, _ in beads if s)
        for e, f_, s, n in beads:
            if f_:
                lines.append(dict(en=[r[1] for r in e], sure=s, part=n, text=[[r[1], r[2]] for r in f_]))
            if e and f_ and s:
                te, tf = " ".join(r[2] for r in e), " ".join(r[2] for r in f_)
                other = " ".join(r[2] for r in beads[random.randrange(len(beads))][1])
                for x, y in HELD_OUT:
                    if x.search(te):
                        tested, hit, chance = tested + 1, hit + bool(y.search(tf)), chance + bool(y.search(other))
                chosen.append((slug, e, f_))
        print("%-32s en %4d  original %4d  sure %4d (%3d%%)  no partner: en %d, original %d; numbers out of order %d" % (
            slug, len(en), len(fa), good, 100 * good / max(1, len(en)), sum(len(e) for e, f_, s, _ in beads if not f_),
            sum(len(f_) for e, f_, s, _ in beads if not e), crossed), flush=True)
    print("Words held back from the matching: found in the partner in %d of %d cases (%.1f%%); "
          "in a random passage of the same book %.1f%%" % (hit, tested, 100 * hit / max(1, tested), 100 * chance / max(1, tested)))
    if not a.work:
        raw = "\n".join(json.dumps(x, ensure_ascii=False) for x in lines)
        with open(OUT, "wb") as fh, gzip.GzipFile(fileobj=fh, mode="wb", mtime=0, filename="") as z:
            z.write(raw.encode("utf-8"))
        print("Saved %s (%d KB)" % (OUT, os.path.getsize(OUT) // 1024))
    for slug, e, f_ in random.sample(chosen, min(a.check, len(chosen))):
        print("\n[%s %s]\n%s\n%s" % (slug, e[0][1], " ".join(r[2] for r in e)[:330], " ".join(r[2] for r in f_)[:260]))


if __name__ == "__main__":
    main()
