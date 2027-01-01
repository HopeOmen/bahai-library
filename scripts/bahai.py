#!/usr/bin/env python3
"""Local search over the Bahá'í Reference Library. Standard library only (Python 3.9+).

The texts ship with the plugin in data/texts.jsonl.gz. On first use they are
indexed in a private folder (default ~/.bahai-library, override with
BAHAI_LIBRARY_HOME), with no network access. 'sync' fetches newer versions from
www.bahai.org and reference.bahai.org.
"""
import argparse
import datetime
import difflib
import gzip
import html
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

HOME = Path(os.environ.get("BAHAI_LIBRARY_HOME") or Path.home() / ".bahai-library")
BUNDLE = Path(__file__).resolve().parent.parent / "data" / "texts.jsonl.gz"
CALENDAR = BUNDLE.parent / "calendar.json"
NEW = "https://www.bahai.org"
OLD = "https://reference.bahai.org"
TEXTS = NEW + "/library/authoritative-texts/"
MESSAGES = TEXTS + "the-universal-house-of-justice/messages/"
DELAY = 0.5  # seconds between requests: be a polite guest
NOTICE = "Copyright © Bahá’í International Community. Non-commercial use; keep the source link."

BAHA, BAB, AB, SE, UHJ = (
    "Bahá’u’lláh", "The Báb", "‘Abdu’l-Bahá", "Shoghi Effendi", "Universal House of Justice")
SE_BEHALF, UHJ_BEHALF = "On behalf of " + SE, "On behalf of the " + UHJ
SE_EITHER, UHJ_EITHER = "By or on behalf of " + SE, "By or on behalf of the " + UHJ
EDITORIAL = "Editorial matter or notes (not the author's text)"
AB_RECORDED = "Talks of ‘Abdu’l-Bahá as recorded, mixed with narration by others (check context)"
ENCLOSURE = "Enclosure to a message (not by the House of Justice unless the context says so)"
SEE_HEADING = "See heading (supporting document, not a message of the House of Justice)"
KINDS = {
    "bahaullah": ("sacred-writings", BAHA), "the-bab": ("sacred-writings", BAB),
    "abdul-baha": ("sacred-writings", AB), "prayers": ("prayers", None),
    "shoghi-effendi": ("guardian", SE), "the-universal-house-of-justice": ("house-of-justice", UHJ),
    "compilations": ("compilation", None),
}
# Works on reference.bahai.org that the new library does not offer for download.
ARCHIVE = {
    "pb": ("b/PB", "sacred-writings", BAHA), "abl": ("ab/ABL", "sacred-writings", AB_RECORDED),
    "tab": ("ab/TAB", "sacred-writings", AB), "fwu": ("c/FWU", "sacred-writings", AB),
    "bwf": ("c/BWF", "sacred-writings", AB), "aro": ("se/ARO", "guardian", SE_EITHER),
    "dnd": ("se/DND", "guardian", SE_EITHER), "dg": ("se/DG", "guardian", SE_EITHER),
    "he": ("se/HE", "guardian", SE_EITHER), "lanz": ("se/LANZ", "guardian", SE_EITHER),
    "ldg1": ("se/LDG1", "guardian", SE_EITHER), "ldg2": ("se/LDG2", "guardian", SE_EITHER),
    "mc": ("se/MC", "guardian", SE_EITHER), "mbw": ("se/MBW", "guardian", SE),
    "ud": ("se/UD", "guardian", SE_EITHER), "be": ("c/BE", "compilation", None),
    "jwta": ("c/JWTA", "compilation", None), "bk": ("bwc/BK", "other", None),
    "db": ("nz/DB", "other", "Nabíl-i-A‘ẓam"),
}


def die(msg):
    sys.exit("error: " + msg)


# ---------------------------------------------------------------- text helpers

def squash(s):
    return " ".join(s.split())


def fold(s):
    """Plain searchable form: no accents, apostrophes or hyphens; lower case."""
    s = re.sub(r"[‘’ʻʼ'`´]", "", s)
    s = re.sub(r"[‐‑‒–—-]", " ", s)
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return squash(s.lower())


def quote_form(s):
    """Forgive typography only (quotes, dashes, spacing) when checking a quotation."""
    s = unicodedata.normalize("NFC", s)
    s = re.sub(r"[‘’ʻʼ`´]", "'", s)
    s = re.sub(r"[“”]", '"', s)
    s = re.sub(r"[‐‑‒–—]", "-", s)
    return squash(s)


def names_in(s):
    f = fold(s)
    return [n for n, k in ((BAHA, "bahaullah"), (BAB, "the bab"), (AB, "abdul baha"),
                           (SE, "shoghi effendi"), (UHJ, "universal house of justice")) if k in f]


def on_behalf(s):
    f = fold(s)
    either = re.search(r"\bby (and|or) on behalf of", f)
    if re.search(r"on behalf of (shoghi effendi|the guardian)", f):
        return SE_EITHER if either else SE_BEHALF
    if re.search(r"on behalf of (the )?universal house of justice", f):
        return UHJ_EITHER if either else UHJ_BEHALF
    return None


CITE = re.compile(r"^(?:[—–]\s*\S.*|[(\[].*[)\]]\s*(?:\[?\d+\]?)?\.?)$")
LOOSE_CITE = re.compile(r"^(?:(?:\d{1,2} \w+ \d{4}|[^\s,]+(?: [^\s,]+){0,4}),? from an? "
                        r"(?:unpublished )?(?:letter|message|Tablet|cable|talk)\b.*"
                        r"|[“\"].*\bpp?\. ?\w+(?:[-–]\w+)?\)?\s*(?:\[\d+\])?\.?)$")
VOICE = re.compile(r"^(?:(?:(?:extracts?|excerpts?|selections?|passages?|quotations?) )?from (?:the |an? )?"
                   r"(?:\w+ ){0,4}?|(?:the )?)(?:writings|utterances|talks|letters?|tablets?|messages?|"
                   r"communications?|statements?|words|will and testament)\b.*\b(?:of|by|from)\b.*$")
NUMBER = re.compile(r"^[–—\-\s]*(\d{1,3}|[IVXLC]{1,8})\.?[–—\-\s]*$")
BACK = re.compile(r"^(notes?(?! of\b)|endnotes|footnotes|key to|(?:a )?synopsis and codification|glossary|index|table of contents|biographical notes|"
                  r"references|bibliography|notes? on|abbreviation|appendix|addressees|list of sources)\b")
FRONT = re.compile(r"^(preface|foreword|introduction|authors preface|publishers|translators)\b")


def is_citation(s):
    if len(s) > 400:
        return False
    if LOOSE_CITE.match(s):
        return len(s) < 300
    if not CITE.match(s):
        return False
    if s[0] in "—–":
        return len(s) < 120 and bool(names_in(s))
    return bool(re.search(r"\]\.?$|\d{4}|pp?\. ?\d|no\. ?\d|[Ff]rom a|[Tt]ablet|paragraph", s) or names_in(s))


SECRETARIAT = re.compile(r"^\W*(?:for (?:the )?)?department of the secretariat\W*$", re.I)
HOUSE_SIGNED = re.compile(r"^\W*(?:signed:?\W*)?the universal house of justice\W*$", re.I)


def message_authors(rows):
    """Tell apart messages of the House of Justice, letters on its behalf, and what was enclosed."""
    signed = [i for i, r in enumerate(rows)
              if i > 3 and (SECRETARIAT.match(r["text"]) or HOUSE_SIGNED.match(r["text"]))]
    end = signed[-1] if signed else len(rows)
    behalf = any(SECRETARIAT.match(r["text"]) for r in rows)
    tribute = any(re.search(r"^A .*\bby the Universal House of Justice$", r["text"])
                  for r in rows[end + 1:end + 4])
    for i, r in enumerate(rows):
        if i > end:
            r["author"] = UHJ if tribute else ENCLOSURE
        elif behalf:
            r["author"] = UHJ_BEHALF


def covering_letters(rows):
    """A Secretariat letter printed at the front of a book is on behalf of the House of Justice."""
    sections = {r["section"] for r in rows if r["author"] == UHJ and SECRETARIAT.match(r["text"])}
    for r in rows:
        if r["author"] == UHJ and r["section"] in sections:
            r["author"] = UHJ_BEHALF


# Publishers' notes that sit under ordinary-looking headings, by older-site slug.
PUBLISHER = {"tab": re.compile(r"^(a sufficient number of tablets|these tablets were originally written"
                               r"|for the information of those who know|just as this book was going)")}


# Mixed-author books on the older site: (slug, chapter heading, author)
CHAPTERS = {
    "bk": [(r"^i: ", BAHA), (r"^ii: ", AB), (r"^iii: ", SE), (r"^iv: ", SE_BEHALF),
           (r"^v: ", "Bahíyyih Khánum"), (r"^vi: ", EDITORIAL)],
    "he": [(r"^excerpts from tablets of the divine plan", AB)],
}
OWN_HAND = re.compile(r"^[\[(].{0,60}(from the guardian|handwriting of (shoghi effendi|the guardian)"
                      r"|guardian.?s (own )?hand).{0,60}[\])]:?$", re.I)
MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
NEXT_LETTER = re.compile(  # a date line, a bracketed note, or words about the Guardian rather than by him
    r"^\W*(?:%s \d{1,2}(?:st|nd|rd|th)?,? \d{4}|\d{1,2}(?:st|nd|rd|th)? %s,? \d{4})\W*$"
    r"|^[\[(]|\bshoghi effendi\b|\b(?:the|our|beloved|dear) guardian\b|\bon his behalf\b" % (MONTH, MONTH), re.I)
SIGNED = re.compile(r"(^|\bbrother |[,—]\s*)shoghi\.?$", re.I)


def japan(rows):
    """Japan Will Turn Ablaze! mixes Tablets, letters, cables and the compiler's own history."""
    before, letters = "", False
    for r in rows:
        heads, text = r["section"].split(" › "), r["text"]
        part, last = fold(heads[0]), heads[-1]
        caption = text.startswith("[Photograph") or before.startswith("[Photograph")
        before = text
        if r["author"] == EDITORIAL:
            continue
        if caption or last == "Afterword" or not re.match(r"part i+: |to national", part):
            who = EDITORIAL
        elif last.startswith(("[Cable received May 10, 1976", "[Cable sent January 4, 1971", "15: ")):
            who = EDITORIAL if text.endswith(":") else UHJ
        elif part.startswith("part i: "):
            if last.startswith("[Tablet"):
                who = EDITORIAL if text.startswith("The following Tablet was addressed") else AB
            elif last.startswith("Talk by"):
                who = AB_RECORDED
            elif last.startswith("7: "):
                who = AB
            else:  # 8 and 9 are other people's accounts that quote him
                who = None if last.startswith(("8: ", "9: ")) else EDITORIAL
        else:
            letters = letters or text.startswith("My dear sister in God")
            notes = not letters or last.startswith("14: ") or text.startswith("In October 1923 Miss Alexander")
            who = EDITORIAL if notes else SE_EITHER
        r["author"] = who


def dawn_breakers(rows):
    """Only the chapters and the introductory note are Nabíl's; the front matter is the translator's."""
    rows[:] = [r for r in rows if not re.match(r"table of principal contents|list of illustrations", fold(r["section"]))]
    for r in rows:
        r["text"] = re.sub(r"^\[Illustrations?: [^\]]*\] (?=\S)", "", r["text"])
        note = ".fn" in (r.get("id") or "")
        if note or r["text"].startswith("[Illustration"):
            r["author"] = EDITORIAL
        elif "[Introductory Note]" in r["section"]:
            r["author"] = "Nabíl-i-A‘ẓam"
        elif r["section"].startswith("BAHÁ’U’LLÁH’S TRIBUTE") and not r["text"].startswith("EXTRACTS"):
            r["author"] = BAHA
        elif not r["section"].startswith("THE DAWN-BREAKERS"):
            r["author"] = EDITORIAL


def refine(slug, rows):
    """Apply what is known about particular older-site books."""
    if slug == "jwta":
        japan(rows)
    if slug == "db":
        dawn_breakers(rows)
    own, unit = False, None
    for r in rows:
        if r["author"] == EDITORIAL:
            continue
        heads = [fold(h).strip("“” ") for h in r["section"].split(" › ")]
        if (slug in PUBLISHER and PUBLISHER[slug].match(heads[-1])) or (
                "published by" in r["text"].lower() and "publishing society" in r["text"].lower()):
            r["author"] = EDITORIAL
        if slug == "bk" and r["text"].startswith("(Bahá’u’lláh’s original Arabic"):
            r["author"] = EDITORIAL
            continue
        for pattern, who in CHAPTERS.get(slug, ()):
            if re.match(pattern, heads[0]):
                r["author"] = who
        # In the letter collections, a marker shows where the Guardian's own postscript starts.
        if r["author"] == SE_EITHER:
            if r["unit"] != unit:
                own, unit = False, r["unit"]
            if OWN_HAND.match(r["text"]):
                own = True
            elif own and NEXT_LETTER.search(r["text"]):
                own = False
            elif own:
                r["author"] = SE
                own = not SIGNED.search(r["text"])


def voice_of(s, bare=True):
    """Author named by a heading such as 'From the Writings of ...'."""
    if len(s) > 170 or re.search(r"^[“\"‘']?[“\"]|[.,;!?…”\"]$", s):
        return None  # a sentence or a quoted opening line, not a heading
    f = fold(s).rstrip(": ")
    f = re.sub(r"^[ivx\d]+\. ", "", f)
    if not VOICE.match(f) and not (bare and f in (
            "bahaullah", "the bab", "abdul baha", "shoghi effendi", "the universal house of justice")):
        return None
    n = names_in(s)
    if len(n) != 1:
        return None
    return on_behalf(s) or n[0]


# A title can contain someone else's name, so well-known books are mapped explicitly.
TITLES = [(re.compile(p), who) for p, who in (
    (r"world order of bahaullah|advent of divine justice|god passes by|promised day is come|citadel of faith"
     r"|bahai administration|messages to the bahai world|messages to america|this decisive hour", SE),
    (r"secret of divine civili[sz]ation|some answered questions|paris talks|promulgation of universal peace"
     r"|tablets of the divine plan|memorials of the faithful|will and testament|selections from the writings of abdul baha"
     r"|tablets of abdul baha", AB),
    (r"kitab i aqdas|kitab i iqan|hidden words|gleanings from the writings|epistle to the son of the wolf"
     r"|tablets of bahaullah|prayers and meditations by", BAHA),
    (r"selections from the writings of the bab", BAB),
    (r"wellspring of guidance|messages from the universal house of justice", UHJ))]


def title_author(citation):
    f = fold(citation)
    if re.search(r"\b(published|synopsis|notes?|introduction|compilation)\b", f):
        return None
    hits = {who for p, who in TITLES if p.search(f)}
    return hits.pop() if len(hits) == 1 else None


def author_from(citation, voice):
    if citation:
        # "cited in a letter by X": the words are not X's, so ignore everything after "cited"
        own = re.split(r"(?i)\b(?:quoted|cited)\b", citation)[0]
        if len(own) < len(citation):
            citation = own
            if not names_in(own):
                return voice
        b = on_behalf(citation)
        if b:
            return b
        f = fold(citation)
        for n in names_in(citation):
            if f.lstrip("([ ").startswith(fold(n)):
                return n
            if re.search(r"(written|letter|message) (by|from) (the )?" + fold(n).replace("the ", ""), f):
                return n
        t = title_author(citation)
        if t:
            return t  # an explicit book title outranks the section heading
        if voice is None:
            if any(p.search(fold(citation)) for p, _ in TITLES):
                return None
            n = names_in(citation)
            return n[0] if len(n) == 1 else None
    return voice


# --------------------------------------------------------------------- parsers

BLOCK = {"p", "div", "li", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "td", "tr",
         "table", "ul", "ol", "body"}


class Blocks(HTMLParser):
    """Turn either site's markup into blocks: dict(id, text, head, page)."""

    def __init__(self, old=False, page=None):
        super().__init__(convert_charrefs=True)
        self.old, self.page = old, page
        self.out, self.buf, self.ids = [], [], []
        self.head, self.skip, self.title = 0, [], ""
        self.last, self.label = None, False
        self.block_page = page

    def flush(self):
        text = squash("".join(self.buf)).replace("\u00ad", "")
        if self.old:
            text = squash(re.sub(r"\[?\s*Back To Reference\s*\]?", "", text))
            if re.fullmatch(r"\d+\.", text) and any(i.startswith("fn") for i in self.ids):
                text = ""  # the footnote's own number: keep the anchor for its text
        if text:
            bid = self.ids[0] if self.ids else self.last
            self.out.append(dict(id=bid, ids=self.ids, text=text, head=self.head, page=self.block_page))
            self.last, self.ids = bid, []
        self.buf = []
        self.block_page = self.page

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        cls = a.get("class") or ""
        if self.skip:
            if tag == self.skip[0]:
                self.skip.append(tag)
            return
        if tag in ("script", "style", "nav", "sup") or (tag == "span" and cls == "pageNum"):
            self.skip = [tag]
            return
        if tag == "a" and self.old and (a.get("href") or "").startswith("#fn"):
            self.skip = [tag]  # a footnote number inside the sentence
            return
        if tag == "a":
            name = a.get("name") or ""
            self.label = not self.old and not a.get("id") and not a.get("href")
            if self.old and name.startswith("pg"):
                self.page = name[2:]
                if not squash("".join(self.buf)):
                    self.block_page = self.page
            elif self.old and re.match(r"(gr|fn)\d", name):
                self.ids.append(name)
            elif not self.old and a.get("id"):
                self.ids.append(a["id"])
        elif tag == "br":
            self.buf.append(" ")
        if tag in BLOCK:
            self.flush()
            if re.fullmatch(r"h[1-6]", tag):
                self.head = int(tag[1])
            elif self.old:
                self.head = 2 if cls.startswith("StextHead") else 0

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip[0]:
                self.skip.pop()
            return
        if tag == "a" and self.label:
            self.buf.append(" ")  # paragraph number, e.g. "12." before the text
            self.label = False
        if tag in BLOCK:
            self.flush()
            self.head = 0

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)


def parse_blocks(markup, old=False, page=None):
    p = Blocks(old, page)
    p.feed(markup)
    p.close()
    p.flush()
    return p.out


def body_of(doc):
    i = doc.find("<body")
    return doc[i:] if i >= 0 else doc


def contents(doc):
    """Map anchor id -> (level, title) from the file's own table of contents."""
    m = re.search(r"(?s)<nav\b.*?</nav>", doc)
    toc, depth = {}, 0
    if m:
        for t in re.finditer(r'(?s)<(/?)(?:ul|ol)\b|<a href="#(\w+)"[^>]*>(.*?)</a>', m.group(0)):
            if t.group(2):
                if plain(t.group(3)):
                    toc[t.group(2)] = (depth, plain(t.group(3)))
            else:
                depth += -1 if t.group(1) else 1
    return toc


def section_author(path, kind, author):
    """Who wrote the text under these headings? None means: keep the default."""
    for h in path:
        f = fold(h)
        if BACK.match(f) or (FRONT.match(f) and (kind != "house-of-justice" or f.startswith("preface"))):
            return EDITORIAL
        if "a document prepared" in f:
            return SEE_HEADING
        if f.endswith("by shoghi effendi"):
            return SE
        if author:
            v = voice_of(h, bare=False)
            if v and v != author and author in (BAHA, BAB, AB, SE):
                return v
    return None


def assemble(blocks, kind, author, toc=None, front=True):
    """Add section, unit (one prayer / one extract), author and citation."""
    toc = toc or {}
    rows, heads, voice, unit, start = [], {}, None, 0, 0
    seen_body = not front

    def close(citation):
        nonlocal unit, start
        who = section_author([heads[k] for k in sorted(heads)], kind, author)
        if who is None:
            who = author or author_from(citation, voice)
        for r in rows[start:]:
            r["author"], r["citation"] = EDITORIAL if r.pop("aside") else who, citation
        unit, start = unit + 1, len(rows)

    def enter(level, title):
        nonlocal heads
        heads = {k: v for k, v in heads.items() if k < level}
        heads[level] = title

    for b in blocks:
        text, hit = b["text"], next((toc[i] for i in b["ids"] if i in toc), None)
        # on the older site a lone number is usually a list item or stray mark, not a heading
        num = None if "url" in b else NUMBER.match(text)
        level = None
        if hit:
            level, title = hit
        elif b["head"] > 1:
            level, title = 10 + b["head"], text
            if b["head"] == 2 and (not toc or BACK.match(fold(text))):
                level = 1
        elif num and not b["head"]:
            level, title = 20, "No. " + num.group(1)
        elif b["head"] == 1:
            continue
        # on the older site a lone name is often just a broken line, so require a real heading
        v = voice_of(title if level else text, bare=bool(level) or "url" not in b) if kind == "compilation" else None
        if v and not level:
            level, title = 1, text
        if level:
            close(None)
            seen_body = True
            if (num and not hit and any(FRONT.match(fold(h)) for h in heads.values())
                    and not any(BACK.match(fold(h)) for h in heads.values())):
                heads = {}  # numbered extracts have begun, so the preface is over
            if level < 10 or fold(title) not in " ".join(fold(h) for h in heads.values()):
                enter(level, title)
            if kind == "compilation" and (v or BACK.match(fold(title))):
                voice = v
            continue
        if len(text) > 200:
            seen_body = True
        r = dict(b, unit=unit, section=" › ".join(heads[k] for k in sorted(heads)),
                 citation=None, aside=not seen_body or ".fn" in (b["id"] or ""))
        rows.append(r)
        if author is None and is_citation(text):
            close(text)
    close(None)
    return rows


# -------------------------------------------------------------------- download

_last = [0.0]


def fetch(url, hops=0):
    if not url.startswith((NEW + "/", OLD + "/")):
        die("refusing to fetch outside bahai.org: " + url)
    for attempt in range(3):
        wait = DELAY - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "bahai-library-plugin/0.1"})
            with urllib.request.urlopen(req, timeout=45) as r:
                data = r.read().decode("utf-8", "replace")
            _last[0] = time.time()
            return data
        except urllib.error.HTTPError as e:
            _last[0] = time.time()
            if e.code == 308 and hops < 5 and e.headers.get("Location"):  # Python 3.9 does not follow 308
                return fetch(urllib.parse.urljoin(url, e.headers["Location"]), hops + 1)
            if e.code in (403, 404, 410) or attempt == 2:
                raise
        except (urllib.error.URLError, OSError):
            _last[0] = time.time()
            if attempt == 2:
                raise
        time.sleep(2 * (attempt + 1))


def connect():
    global HOME
    try:
        HOME.mkdir(parents=True, exist_ok=True)
        if not os.access(str(HOME), os.W_OK):
            raise PermissionError
    except OSError:
        HOME = Path(tempfile.gettempdir()) / "bahai-library"
        HOME.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(HOME / "library.db"), timeout=60)
    db.row_factory = sqlite3.Row
    db.executescript("""
      create table if not exists works(slug text primary key, title text, coll text, kind text,
        author text, url text, version text, note text, fetched text);
      create table if not exists meta(key text primary key, value text);
      create table if not exists passages(rid integer primary key, id text, slug text, seq int,
        unit int, section text, author text, citation text, page text, url text, text text);
      create index if not exists p_slug on passages(slug, seq);
      create index if not exists p_id on passages(id);
      create virtual table if not exists fts using fts5(body, tokenize='porter unicode61');
    """)
    return db


def unique_ids(rows):
    """Paragraphs without their own anchor share the previous one: number them 123~2, 123~3."""
    count = {}
    for r in rows:
        count[r["id"]] = n = count.get(r["id"], 0) + 1
        if n > 1:
            r["id"] = "%s~%d" % (r["id"], n)


def store(db, work, rows):
    if not rows:
        raise ValueError("no text found; the page layout may have changed")
    unique_ids(rows)
    with db:
        db.execute("delete from fts where rowid in (select rid from passages where slug=?)", (work["slug"],))
        db.execute("delete from passages where slug=?", (work["slug"],))
        for n, r in enumerate(rows):
            cur = db.execute("insert into passages(id,slug,seq,unit,section,author,citation,page,url,text)"
                             " values(?,?,?,?,?,?,?,?,?,?)",
                             (r["id"], work["slug"], n, r["unit"], r["section"], r["author"],
                              r["citation"], r["page"], r["url"], r["text"]))
            db.execute("insert into fts(rowid,body) values(?,?)", (cur.lastrowid, fold(r["text"])))
        db.execute("insert or replace into works values(?,?,?,?,?,?,?,?,coalesce(?,date('now')))",
                   (work["slug"], work["title"], work["coll"], work["kind"], work["author"],
                    work["url"], work["version"], work.get("note"), work.get("fetched")))


WORK_KEYS = ("slug", "title", "coll", "kind", "author", "url", "version", "note", "fetched")
ROW_KEYS = ("id", "unit", "section", "author", "citation", "page", "url", "text")


def bundle_stamp(built):
    return "%s/%d" % (built, BUNDLE.stat().st_size)


def load_bundle(db):
    """Index the texts that ship with the plugin, keeping anything newer already synced."""
    if not BUNDLE.exists():
        return
    with gzip.open(str(BUNDLE), "rt", encoding="utf-8") as f:
        head = json.loads(f.readline())
        stamp = bundle_stamp(head["built"])
        old = db.execute("select value from meta where key='bundle'").fetchone()
        if old and old[0] == stamp:
            return
        have = {r["slug"]: r for r in db.execute("select slug, fetched, version from works")}
        told = False
        for line in f:
            item = json.loads(line)
            work = dict(zip(WORK_KEYS, item["work"]))
            own = have.get(work["slug"])
            if own and own["fetched"] > work["fetched"] and own["version"] != work["version"]:
                continue  # the user has synced a newer edition
            if not told:
                print("Preparing the included texts (first use only)...", file=sys.stderr, flush=True)
                told = True
            store(db, work, [dict(zip(ROW_KEYS, r)) for r in item["rows"]])
    with db:
        db.execute("insert or replace into meta values('bundle', ?)", (stamp,))


def cmd_bundle(db, a):
    """Maintainers: write the indexed texts to data/texts.jsonl.gz."""
    need_texts(db)
    missing = coverage(db)
    if missing and not a.partial:
        die("not everything is downloaded: %s. Use --partial to bundle anyway" % "; ".join(missing))
    BUNDLE.parent.mkdir(exist_ok=True)
    tmp, n, w = BUNDLE.with_suffix(".part"), 0, 0
    with open(str(tmp), "wb") as raw, gzip.GzipFile("", "wb", 9, raw, mtime=0) as out:
        built = db.execute("select max(fetched) from works").fetchone()[0]
        out.write((json.dumps({"format": 1, "built": built, "notice": NOTICE}, ensure_ascii=False) + "\n").encode())
        for work in db.execute("select %s from works order by coll, slug" % ",".join(WORK_KEYS)).fetchall():
            rows = [list(r) for r in db.execute("select %s from passages where slug=? order by seq"
                                                % ",".join(ROW_KEYS), (work["slug"],))]
            out.write((json.dumps({"work": list(work), "rows": rows}, ensure_ascii=False,
                                  separators=(",", ":")) + "\n").encode())
            n, w = n + len(rows), w + 1
    tmp.replace(BUNDLE)
    with db:
        db.execute("insert or replace into meta values('bundle', ?)", (bundle_stamp(built),))
    print("Bundled %d works, %d passages: %.1f MB" % (w, n, BUNDLE.stat().st_size / 1e6))


def plain(s):
    return squash(html.unescape(re.sub(r"<[^>]+>", "", s)))


def build_new(db, work, doc):
    body = body_of(doc)
    if not work.get("title"):
        m = re.search(r"(?s)<h1\b[^>]*>(.*?)</h1>", body)
        work["title"] = plain(m.group(1)) if m else work["slug"]
    blocks = parse_blocks(body)
    for n, x in enumerate(blocks):
        if x["text"].startswith("This document has been downloaded from"):
            blocks = blocks[:n]  # the website's own notice, not part of the work
            break
    rows = assemble(blocks, work["kind"], work["author"], contents(body),
                    front=work["coll"] != "messages")
    (message_authors if work["coll"] == "messages" else covering_letters)(rows)
    for r in rows:
        r["url"] = NEW + "/r/" + r["id"] if r["id"] else work["url"]
        r["id"] = r["id"] or work["slug"]
    store(db, work, rows)
    return len(rows)


def core_catalog():
    page = fetch(TEXTS + "downloads")
    found = {}
    for path in re.findall(r'href="(/library/authoritative-texts/[^"]+\.xhtml[^"]*)"', page):
        base, _, version = path.partition("?")
        parts = base.split("/")
        if "/messages/" in base or parts[3] not in KINDS:
            continue
        kind, author = KINDS[parts[3]]
        slug = parts[-1][:-len(".xhtml")]  # two editions can share a folder
        found[slug] = dict(slug=slug, coll="core", kind=kind, author=author, version=version,
                           url=NEW + "/".join(parts[:-1]) + "/", file=NEW + path)
    return list(found.values())


def message_catalog():
    page, out = fetch(MESSAGES), []
    for mid, attrs in re.findall(r'<tr id="(\d{8}_\d{3})" class="document-row"([^>]*)>', page):
        size = re.search(r'data-filesize-xhtml="([^"]*)"', attrs)
        name = re.search(r'data-read-online="([^"]*)"', attrs)
        if not size or not size.group(1):
            continue
        out.append(dict(slug=mid, coll="messages", kind="house-of-justice", author=UHJ,
                        version=size.group(1), url=MESSAGES + mid + "/1",
                        title="Message: " + plain(name.group(1)) if name else "Message " + mid,
                        file=MESSAGES + mid + "/" + mid + ".xhtml"))
    return out


def sync_archive(db, slug):
    path, kind, author = ARCHIVE[slug]
    base = OLD + "/en/t/" + path + "/"
    index = fetch(base)
    pages = sorted({int(n) for n in re.findall(r'(?i)href="' + slug + r'-(\d+)\.html', index)})
    if not pages:
        raise ValueError("no pages listed")
    m = re.search(r'(?s)<h1 class="pageTitle">(.*?)</h1>', index)
    src = re.search(r'(?s)Source:</li>\s*<li[^>]*>(.*?)</li>', index)
    raw = HOME / "raw" / slug
    raw.mkdir(parents=True, exist_ok=True)
    blocks, toc = [], {}
    for n, t in re.findall(r'(?is)class="index1"[^>]*>\s*<a\s+href="' + slug + r'-(\d+)\.html[^"]*"[^>]*>(.*?)</a>', index):
        toc.setdefault("chapter-" + n, (1, plain(t)))
    for i, n in enumerate(pages, 1):
        f, url = raw / (str(n) + ".html"), base + "%s-%d.html" % (slug, n)
        if f.exists():
            doc = f.read_text(encoding="utf-8")
        else:
            doc = fetch(url)
            lo, hi = doc.find("workselectionpages"), doc.rfind("#EndEditable")
            if 0 <= lo < hi:
                doc = doc[lo:hi + 20]  # keep the text, drop the page furniture
            tmp = f.with_suffix(".part")
            tmp.write_text(doc, encoding="utf-8")
            tmp.replace(f)
        if i % 50 == 0:
            print("  %s: %d/%d pages" % (slug, i, len(pages)), flush=True)
        a = doc.find('#BeginEditable "text_en"')
        z = doc.find("#EndEditable", a)
        if a < 0 or z < 0:
            raise ValueError("unexpected layout: " + url)
        pg = re.search(r'workselectionpages">\s*Pages?\s*([\w]+)', doc)
        mark = "chapter-%d" % n
        if mark in toc:
            blocks.append(dict(id=None, ids=[mark], text=toc[mark][1], head=0, page=None))
        for b in parse_blocks(doc[doc.find(">", a) + 1:doc.rfind("<", a, z)], True, pg and pg.group(1)):
            b["url"] = url + ("#" + b["id"] if b["id"] else "")
            b["id"] = "%s-%d.%s" % (slug, n, b["id"] or "top")
            blocks.append(b)
    title = plain(m.group(1)) if m else slug
    if slug.startswith("ldg") and "olume" not in title:
        title += ", Volume " + slug[-1]
    work = dict(slug=slug, title=title, coll="archive", kind=kind, author=author, url=base,
                version="archive", note=plain(src.group(1)) if src else None)
    rows = assemble(blocks, kind, author, toc)
    refine(slug, rows)
    store(db, work, rows)
    return len(rows)


def cmd_sync(db, a):
    have = {r["slug"]: r["version"] for r in db.execute("select slug,version from works")}
    want, failed, done = set(a.what or ["core"]), [], 0
    if "all" in want:
        want = {"core", "messages", "archive"}
    unknown = want - {"core", "messages", "archive"} - set(ARCHIVE)
    if unknown:
        die("unknown collection: %s. Use core, messages, archive, all, or one of: %s"
            % (", ".join(sorted(unknown)), " ".join(ARCHIVE)))
    todo = []
    if "core" in want:
        todo += core_catalog()
    if "messages" in want:
        todo += message_catalog()
    if ("core" in want or "messages" in want) and not todo:
        die("the library listing came back empty; its layout may have changed")
    for w in todo:
        if not a.force and have.get(w["slug"]) == w["version"]:
            continue
        try:
            n = build_new(db, w, fetch(w["file"]))
            done += 1
            print("ok  %-45s %5d passages" % (w["slug"], n), flush=True)
        except (OSError, ValueError) as e:
            failed.append(w["slug"])
            print("FAILED %s: %s" % (w["slug"], e), flush=True)
    for slug in [s for s in ARCHIVE if "archive" in want or s in want]:
        if not a.force and slug in have:
            continue
        try:
            n = sync_archive(db, slug)
            done += 1
            print("ok  %-45s %5d passages" % (slug, n), flush=True)
        except (OSError, ValueError) as e:
            failed.append(slug)
            print("FAILED %s: %s (run again to resume)" % (slug, e), flush=True)
    print("Updated %d work(s); %d failed." % (done, len(failed)))
    if failed:
        sys.exit(1)


# --------------------------------------------------------------------- reading

def need_texts(db):
    if not db.execute("select 1 from works limit 1").fetchone():
        die("no texts available: data/texts.jsonl.gz is missing from the plugin. Run: bahai.py sync core")


def coverage(db):
    got = dict(db.execute("select coll,count(*) from works group by coll").fetchall())
    miss = []
    if not got.get("core"):
        miss.append("core texts (sync core)")
    if not got.get("messages"):
        miss.append("individual House of Justice messages (sync messages)")
    if got.get("archive", 0) < len(ARCHIVE):
        miss.append("%d older-site works (sync archive)" % (len(ARCHIVE) - got.get("archive", 0)))
    return miss


def label(r):
    who = r["author"] or "AUTHOR UNRESOLVED: run show %s --context 5" % r["id"]
    bits = ["[%s]" % r["id"], who, "| " + r["title"]]
    if r["section"]:
        bits.append("› " + r["section"])
    if r["page"]:
        bits.append("| p. " + r["page"])
    return " ".join(bits) + " | kind: " + r["kind"]


SELECT = ("select p.*, w.title, w.kind, w.note from passages p join works w on w.slug=p.slug ")


def emit(r, limit=None):
    print(label(r))
    t = r["text"]
    if limit and len(t) > limit:
        t = t[:limit].rsplit(" ", 1)[0] + " [CUT: run show %s for the full passage]" % r["id"]
    print(t)
    if r["citation"] and r["citation"] != r["text"]:
        print("cited in the source as: " + r["citation"])
    print(r["url"] + "\n")


STOP = set("""a about am an and are as at be been but by can could did do does for from get had has have he
her him his how i if in into is it its me my of on or our say says she should so some someone than that the
their them then there these they this those to us was we were what when where which who whom why will with
would you your bahai bahais faith happen happens happening thing things deal dealing cope coping feel feeling
want wants need needs help really very much get getting""".split())
# Everyday words, with the wording the texts use for the same subject.
TOPICS = {
    "abuse": ["cruelty", "violence", "oppression"],
    "addiction": ["alcohol", "opium", "intoxicants", "drugs"],
    "afterlife": ["next world", "worlds of god", "life after death", "immortality"],
    "ai": ["technology", "technological", "scientific"],
    "alcohol": ["wine", "intoxicants", "drinking"],
    "anger": ["wrath", "forbearance", "gentleness"],
    "animals": ["beasts", "kindness to animals"],
    "anxiety": ["anxious", "fear", "sorrow", "confidence in god", "be not troubled"],
    "artificial intelligence": ["technology", "technological"],
    "boss": ["employer", "employers", "employee", "superior"],
    "burnout": ["weary", "exhaustion", "overwork", "overtax", "nervous strain", "care of your health"],
    "career": ["profession", "occupation", "trade", "work is worship"],
    "climate change": ["environment", "natural resources", "earth", "nature"],
    "community building": ["institute process", "fellowship", "neighbourhood"],
    "death": ["ascension", "messenger of joy", "departed", "next world"],
    "depression": ["sorrow", "despondent", "despondency", "sadness", "grieve not", "depressed"],
    "environment": ["nature", "earth", "agriculture", "natural resources"],
    "forgive": ["forgiveness", "pardon", "overlook", "sin covering"],
    "gay": ["homosexual", "homosexuality", "same sex"],
    "gender equality": ["equality of men and women", "two wings", "equality of the sexes"],
    "gossip": ["backbiting", "faults of others", "calumny"],
    "grief": ["sorrow", "bereaved", "grieve not", "departed", "sore trial"],
    "happiness": ["joy", "gladness", "contentment"],
    "homosexuality": ["homosexual", "same sex"],
    "hurt": ["injured", "offended", "offence", "harm"],
    "immigrants": ["refugees", "strangers", "foreigner"],
    "inequality": ["extremes of wealth and poverty", "rich and poor"],
    "loneliness": ["lonely", "alone", "companion", "friendless"],
    "meditation": ["contemplation", "reflection", "silence"],
    "mental health": ["mental illness", "psychiatrist", "psychiatric", "nervous"],
    "mental illness": ["psychiatrist", "psychiatric", "nervous", "mental"],
    "money": ["wealth", "riches", "poor", "generosity", "fund"],
    "other religions": ["followers of all religions", "religion of god", "divine religions", "foundation of all religions"],
    "parenting": ["education of children", "training of children", "mothers", "parents", "rearing"],
    "politics": ["partisan", "political", "government", "loyalty"],
    "racism": ["racial prejudice", "race unity", "oneness of mankind"],
    "same sex marriage": ["homosexual", "homosexuality", "same sex"],
    "social justice": ["justice", "rich and poor", "oppressed"],
    "social media": ["internet", "blogs", "web sites"],
    "stress": ["tests", "trials", "tribulation", "difficulties", "tranquillity"],
    "suffering": ["tribulation", "affliction", "calamity", "trials", "ordeals"],
    "suicide": ["take his own life", "hopelessness"],
    "war": ["peace", "disarmament", "arms"],
    "work life balance": ["moderation", "occupation", "family"],
}
TOPICS["gay marriage"] = TOPICS["same sex marriage"]
TOPICS["die"] = TOPICS["dying"] = TOPICS["death"]


def topic_key(word):
    for w in (word, word[:-1] if word.endswith("s") else word, re.sub(r"(ness|ing|d)$", "", word)):
        if w in TOPICS:
            return w


def parse_query(q):
    """Split a query into groups of interchangeable FTS phrases. Quoted words are taken as they are."""
    groups, added = [], {}
    for phrase, loose in re.findall(r'"([^"]+)"|([^"]+)', q.replace("“", '"').replace("”", '"')):
        if phrase:
            f = squash(re.sub(r"[^\w ]", " ", fold(phrase)))
            if f:
                groups.append([f])
            continue
        ws = re.findall(r"\w+", fold(loose))
        kept = [w for w in ws if w not in STOP] or ws
        i = 0
        while i < len(kept):
            for n in (3, 2, 1):
                key = " ".join(kept[i:i + n])
                hit = topic_key(key) if n == 1 else (key if key in TOPICS else None)
                if hit or n == 1:
                    groups.append([key] + [t for t in TOPICS.get(hit, []) if t != key])
                    if hit:
                        added[key] = groups[-1][1:]
                    break
            i += n
    return groups, added


def either(group):
    return "(" + " OR ".join('"%s"' % t for t in group) + ")"


def weigh(r, direct, virtue=False):
    """Order results: bm25, adjusted so that scripture and topical compilations come before
    fragments, cablegrams, routine letters and matter the authors did not write."""
    n = len(r["text"].split())
    w = 0.3 if n < 10 else 0.7 if n < 22 else 1.0
    if r["author"] in (EDITORIAL, ENCLOSURE, SEE_HEADING):
        w *= 0.6
    elif r["kind"] in ("sacred-writings", "prayers", "compilation"):
        w *= 1.25
    elif r["kind"] == "guardian":
        w *= 0.9
    if r["text"].isupper():
        w *= 0.5
    if virtue:  # "justice" alone should not bring up every mention of the House of Justice
        t = fold(r["text"])
        if t.count("justice") == t.count("house of justice") + t.count("houses of justice"):
            w *= 0.2
    return r["rank"] * w * (1.25 if r["rid"] in direct else 1.0)  # bm25 is negative: lower is better


def filters(db, a):
    sql, args = "", []
    if a.work:
        sql += " and p.slug=?"
        args.append(a.work)
    if a.kind:
        sql += " and w.kind=?"
        args.append(a.kind)
    if a.author:
        key = fold(a.author)
        names = [r[0] for r in db.execute("select distinct author from passages where author is not null")]
        who = [n for n in names if n not in (EDITORIAL, SEE_HEADING, ENCLOSURE)
               and key.replace(" ", "") in fold(n).replace(" ", "")]
        if not who:
            die("unknown author. Use: bahaullah, bab, abdul-baha, shoghi effendi, house of justice")
        sql += " and p.author in (%s)" % ",".join("?" * len(who))
        args += who
    return sql, args


def check_work(db, slug):
    if slug and not db.execute("select 1 from works where slug=?", (slug,)).fetchone():
        die("work '%s' is not downloaded. Run 'works' to list slugs%s"
            % (slug, "; or: sync " + slug if slug in ARCHIVE else ""))


def cmd_search(db, a):
    need_texts(db)
    check_work(db, a.work)
    groups, added = parse_query(a.query)
    if not groups:
        die("empty query")
    extra, args = filters(db, a)
    sql = ("select p.*, w.title, w.kind, w.note, bm25(fts) rank from fts join passages p on p.rid=fts.rowid "
           "join works w on w.slug=p.slug where fts match ?" + extra + " order by rank limit ?")

    def run(match, n):
        return db.execute(sql, [match] + args + [n]).fetchall()

    def holding(match):
        return {r[0] for r in db.execute("select rowid from fts where fts match ?", (match,))}
    direct = holding(" AND ".join(either(g[:1]) for g in groups)) if added else set()
    rows = run((" OR " if a.any else " AND ").join(either(g) for g in groups), max(2000 if ["justice"] in groups else 200, a.limit * 10))
    virtue = ["justice"] in groups
    rows.sort(key=lambda r: weigh(r, direct, virtue))
    if not rows and not a.any and len(groups) > 1:
        sets = [holding(either(g)) for g in groups]
        rows = run(" OR ".join(either(g) for g in groups), 2000)
        shared = {r["rid"]: sum(r["rid"] in s for s in sets) for r in rows}
        most = max(shared.values(), default=0)
        rows = sorted((r for r in rows if shared[r["rid"]] == most), key=lambda r: weigh(r, direct))
        if rows:
            print("NOTE: no passage covers all of this. " + (
                "Each passage below shares only one idea with the search and may be unrelated.\n" if most == 1 else
                "These match %d of its %d parts; check that they are relevant.\n" % (most, len(groups))))
    if added and rows:
        print("Also searched for: " + "; ".join("%s → %s" % (k, ", ".join(v)) for k, v in added.items())
              + "\n(put a word in double quotes to search for it alone)\n")
    seen, shown = set(), 0
    for r in rows:
        key = fold(unnumbered(r["text"]))[:200]
        if key in seen:  # the same passage is often reprinted in compilations
            continue
        seen.add(key)
        emit(r, a.chars)
        shown += 1
        if shown == a.limit:
            break
    if not shown:
        print("No passages found.")
    miss = coverage(db)
    if miss:
        print("Not searched (not downloaded): " + "; ".join(miss))
    print(NOTICE)


def find(db, pid):
    r = db.execute(SELECT + "where p.id=? order by p.seq limit 1", (pid.strip("[]"),)).fetchone()
    return r or die("no passage with id " + pid)


def cmd_show(db, a):
    r = find(db, a.id)
    if a.unit:
        rows = db.execute(SELECT + "where p.slug=? and p.unit=? order by p.seq", (r["slug"], r["unit"])).fetchall()
        if len(rows) > 60:
            rows = [x for x in rows if abs(x["seq"] - r["seq"]) <= 10]
            print("NOTE: long section; showing the nearest paragraphs only.\n")
    else:
        rows = db.execute(SELECT + "where p.slug=? and p.seq between ? and ? order by p.seq",
                          (r["slug"], r["seq"] - a.context, r["seq"] + a.context)).fetchall()
    print(label(r) + (" | edition: " + r["note"] if r["note"] else ""))
    for x in rows:
        print("\n%s%s\n  %s" % (">> " if x["seq"] == r["seq"] and len(rows) > 1 else "", x["text"], x["url"]))
    print("\n" + NOTICE)


def cmd_verify(db, a):
    r = find(db, a.id)
    rows = db.execute("select text from passages where slug=? and seq between ? and ? order by seq",
                      (r["slug"], r["seq"], r["seq"] + a.span)).fetchall()
    hay, pos = quote_form(" ".join(x["text"] for x in rows)), 0
    parts = [quote_form(p).strip(' "') for p in re.split(ELLIPSIS, a.quote)]
    parts = [p for p in parts if p]
    if not parts:
        die("empty quotation")
    for p in parts:
        i = hay.find(p, pos)
        if i < 0:
            print("NOT VERBATIM: this part does not match %s:\n  %s" % (r["id"], p))
            sys.exit(1)
        pos = i + len(p)
    print("VERBATIM: %s\n%s" % (label(r), r["url"]))


ANTHOLOGIES = {"bahai-sacred-writings", "pb", "bwf", "fwu"}  # cite the original book first when there is one
KIND_ORDER = ["sacred-writings", "prayers", "guardian", "house-of-justice", "compilation", "other"]
ELLIPSIS = r"\[?(?:…|\.\s?\.\s?\.)\]?"


MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\b"


def unnumbered(s):
    """Drop the paragraph number that some texts print before the first word."""
    return re.sub(r"^\d{1,3}(?:\.\d{1,3})*\.?\s+(?!%s)(?=[^\W\d_a-z]|[“‘\"(…])" % MONTH, "", s)


def tokens(s):
    """Words as (folded form, start, end) in the original text."""
    out = []
    for m in re.finditer(r"[^\W_](?:[\w‘’ʻʼ'`´]*\w)?", s):
        f = re.sub(r"\W", "", fold(m.group()))
        if f:
            out.append((f, m.start(), m.end()))
    return out


MODERN = {"thee": "you", "thou": "you", "ye": "you", "thy": "your", "thine": "your", "thyself": "yourself",
          "dost": "do", "doth": "do", "does": "do", "hath": "have", "hast": "have", "has": "have", "art": "are",
          "wilt": "will", "shalt": "shall", "unto": "to", "upon": "on", "therefrom": "from", "whoso": "whoever",
          "saith": "say", "wouldst": "would", "shouldst": "should", "canst": "can", "didst": "did", "wast": "were"}


def modern(w):
    """Level older and newer forms of a word, so that a modernized quotation is still recognized."""
    w = MODERN.get(w, w)
    if len(w) > 5 and w.endswith(("eth", "est")):
        return w[:-3].rstrip("e")
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    return w.rstrip("e") if len(w) > 3 else w


def best_window(quote, text):
    """Where a text comes closest to a quotation: (share of words matched, first token, token after
    the last, quotation words unmatched before the first and after the last)."""
    q, t = [modern(x[0]) for x in quote], [modern(x[0]) for x in text]
    sm = difflib.SequenceMatcher(None, q, t, autojunk=False)
    best = (0.0, 0, 0, 0, 0)
    for m in sorted(sm.get_matching_blocks(), key=lambda m: -m.size)[:3]:
        slack = max(3, len(q) // 3)
        lo, hi = max(0, m.b - m.a - slack), min(len(t), m.b + len(q) - m.a + slack)
        got = [x for x in difflib.SequenceMatcher(None, q, t[lo:hi], autojunk=False).get_matching_blocks() if x.size]
        while len(got) > 1 and got[-1].size == 1 and got[-1].b - got[-2].b - got[-2].size > 3:
            got.pop()  # a stray common word further on is not part of the quotation
        while len(got) > 1 and got[0].size == 1 and got[1].b - got[0].b - 1 > 3:
            got.pop(0)
        if got:
            a, b = lo + got[0].b, lo + got[-1].b + got[-1].size
            score = sum(x.size for x in got) / max(len(q), b - a)
            if score > best[0]:
                best = (score, a, b, got[0].a, len(q) - got[-1].a - got[-1].size)
    return best


def longest_run(q, t):
    """The most words in a row that two texts share."""
    a, b = [modern(x[0]) for x in q], [modern(x[0]) for x in t]
    return difflib.SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b)).size


def differences(quote, q, text, t):
    """Word-level differences between a quotation and the passage it is closest to."""
    out = []
    for op, a, b, c, d in difflib.SequenceMatcher(None, [x[0] for x in q], [x[0] for x in t],
                                                  autojunk=False).get_opcodes():
        mine = quote[q[a][1]:q[b - 1][2]] if b > a else ""
        theirs = text[t[c][1]:t[d - 1][2]] if d > c else ""
        if op == "replace":
            out.append("has “%s” where the text has “%s”" % (mine, theirs))
        elif op == "delete":
            out.append("adds “%s”" % mine)
        elif op == "insert":
            out.append("leaves out “%s”" % theirs)
    return out


def sentence(text, a, b):
    """The whole sentence or sentences around text[a:b]."""
    start = max([m.end() for m in re.finditer(r"[.!?][”’\"']?\s+", text[:a])] or [0])
    end = re.search(r"[.!?][”’\"']?(?=\s|$)", text[max(a, b - 1):])
    return unnumbered(text[start:max(a, b - 1) + end.end() if end else len(text)])


def check_part(db, part):
    part = unicodedata.normalize("NFC", part).strip(" \"“”")
    q = tokens(part)
    if len(q) < 3:
        die("too short to check: give at least three words")
    want = [x[0] for x in q]
    key = [w for w in dict.fromkeys(want) if w not in STOP] or want
    sql = ("select p.*, w.title, w.kind, w.note from fts join passages p on p.rid=fts.rowid "
           "join works w on w.slug=p.slug where fts match ? order by bm25(fts) limit ?")
    each = ['"%s"' % w for w in key]
    tries = [('"%s"' % " ".join(want), 40), ("NEAR(%s, %d)" % (" ".join(each), len(want) + 4), 100),
             (" OR ".join(each), 150)]
    rows = {r["rid"]: r for m, n in tries for r in db.execute(sql, (m, n))}
    found = []
    for r in rows.values():
        text = unicodedata.normalize("NFC", r["text"])
        t = tokens(text)
        score, a, b, head, tail = best_window(q, t)
        if score < 1:  # the quotation may run on into the next paragraphs
            more = db.execute("select text from passages where slug=? and seq between ? and ? order by seq",
                              (r["slug"], r["seq"] + 1, r["seq"] + 2)).fetchall()
            longer = " ".join([text] + [unicodedata.normalize("NFC", x[0]) for x in more])
            lt = tokens(longer)
            again = best_window(q, lt)
            if again[0] > score and again[1] < len(t):
                text, t, (score, a, b, head, tail) = longer, lt, again
        if score:
            while head and a and not re.search(r"[.!?;:,]", text[t[a - 1][2]:t[a][1]]):
                a, head = a - 1, head - 1
            while tail and b < len(t) and not re.search(r"[.!?;:,]", text[t[b - 1][2]:t[b][1]]):
                b, tail = b + 1, tail - 1
            same = want == [x[0] for x in t[a:b]]
            found.append((score if same or score < 1 else 0.99, r, text, t, a, b))
    edge = " .,;:!?-'\"…"
    bare = quote_form(part).strip(edge)

    def order(x):
        r = x[1]
        return (-round(x[0], 3), bare not in quote_form(x[2]), r["author"] in (EDITORIAL, ENCLOSURE, None),
                KIND_ORDER.index(r["kind"]), r["slug"] in ANTHOLOGIES, r["slug"], r["seq"])
    found.sort(key=order)
    print("CHECKING: “%s”\n" % part)
    close = [x for x in found if x[0] >= 0.7 or (x[0] >= 0.5 and longest_run(q, x[3][x[4]:x[5]]) >= 6)]
    if not close:
        print("NOT FOUND in this library.")
        if found and found[0][0] >= 0.5:
            score, r, text, t, a, b = found[0]
            print("The nearest wording is a different sentence. Do not offer it as the source:\n")
            print("%s\n“…%s…”\n%s" % (label(r), text[t[a][1]:t[b - 1][2]], r["url"]))
        print("\nThis does not prove the quotation false. Many texts are untranslated, or published elsewhere.\n")
        return
    score, r, text, t, a, b = close[0]
    if bare in quote_form(text):
        print("FOUND, word for word:")
    elif score == 1:
        print("FOUND: the same words. Only capitals, accents or punctuation differ. Use the wording below:")
    else:
        kept = sum(m.size for m in difflib.SequenceMatcher(
            None, want, [x[0] for x in t[a:b]], autojunk=False).get_matching_blocks())
        print("ALTERED: a close passage exists, with %d%% of the words the same:" % int(100 * kept / max(len(q), b - a)))
    print("\n%s\n“%s”\n%s" % (label(r), sentence(text, t[a][1], t[b - 1][2]), r["url"]))
    if len(q) < 6:
        print("\nThis is a short phrase, so other passages may use it too. Read the context.")
    if score < 1:
        print("\nThe quotation given:")
        for d in differences(part, q, text, t[a:b]):
            print("  - " + d)
    where = []
    for x in close[1:]:
        if x[0] == score and (x[1]["title"], x[1]["author"]) not in where and x[1]["title"] != r["title"]:
            where.append((x[1]["title"], x[1]["author"]))
    if where:
        print("\nAlso in: " + "; ".join("%s (%s)" % (t, w or "author unresolved") for t, w in where[:4]))
    print()


def cmd_check(db, a):
    need_texts(db)
    parts = [p for p in re.split(ELLIPSIS, a.quote) if p.strip(" \"“”.,;")]
    if not parts:
        die("empty quotation")
    for p in parts:
        check_part(db, p)
    print(NOTICE)


# ---------------------------------------------------------------- calendar

DAY = datetime.timedelta(days=1)


def nice(d):
    return "%s %d %s %d" % (d.strftime("%a"), d.day, d.strftime("%B"), d.year)


class Calendar:
    """Dates published by the Bahá'í World Centre for 172 to 221 B.E., in data/calendar.json."""

    def __init__(self):
        c = json.loads(CALENDAR.read_text(encoding="utf-8"))
        self.months, self.holy, self.source = c["months"], c["holy_days"], c["source"]
        iso = datetime.date.fromisoformat
        self.years = {y: (iso(n), iso(b), k) for y, n, b, k in c["years"]}

    def day(self, year, month, day):
        new, _, extra = self.years[year]
        return new + DAY * (19 * (month - 1) + day - 1 + (extra if month == 19 else 0))

    def length(self, year):
        return 361 + self.years[year][2]

    def badi(self, d):
        """(year, month or 0 for Ayyám-i-Há, day) for the daylight hours of a date."""
        for y, (new, _, extra) in self.years.items():
            n = (d - new).days
            if 0 <= n < self.length(y):
                if n < 342:
                    return y, n // 19 + 1, n % 19 + 1
                return (y, 0, n - 341) if n < 342 + extra else (y, 19, n - 342 - extra + 1)
        die("the published dates cover 21 March 2015 to 19 March 2065")

    def name(self, b):
        y, m, n = b
        return "%d %s %d B.E." % (n, "%s (%s)" % tuple(self.months[m - 1]) if m else "Ayyám-i-Há (Intercalary Days)", y)

    def events(self, y):
        """(first day, last day, title, note) through one Bahá'í year, in order."""
        out = [(self.day(y, m, 1),) * 2 + ("Nineteen Day Feast of %s (%s)" % tuple(self.months[m - 1]), "")
               for m in range(1, 20)]
        for name, m, n, rest, hour in self.holy:
            note = "work is suspended" if rest else "work is not suspended"
            out.append((self.day(y, m, n),) * 2 + ("Holy Day: " + name, note + ("; " + hour if hour else "")))
        new, birth, extra = self.years[y]
        out.append((birth, birth, "Holy Day: Birth of the Báb", "work is suspended"))
        out.append((birth + DAY, birth + DAY, "Holy Day: Birth of Bahá’u’lláh", "work is suspended"))
        out.append((new + DAY * 342, new + DAY * (341 + extra), "Ayyám-i-Há (Intercalary Days)", ""))
        out.append((self.day(y, 19, 1), self.day(y, 19, 19), "The Fast", "from sunrise to sunset each day"))
        return sorted(out, key=lambda e: (e[0], e[2]))


def show_event(e):
    when = nice(e[0]) + (" to " + nice(e[1]) if e[1] != e[0] else "")
    print("%-21s %s%s" % (when, e[2], " | " + e[3] if e[3] else ""))


def ics(events, source):
    def esc(s):
        return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//bahai-library//calendar//EN"]
    for first, last, title, note in events:
        about = "Begins at sunset on %s. %sDates: %s" % (nice(first - DAY), re.sub(r" \[.*?\]", "", note[:1].upper() + note[1:]) + ". " if note else "", source)
        uid = "%s-%s@bahai-library" % (first.isoformat(), re.sub(r"\W+", "-", fold(title)))
        out += ["BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:20150321T000000Z",
                "DTSTART;VALUE=DATE:" + first.strftime("%Y%m%d"), "DTEND;VALUE=DATE:" + (last + DAY).strftime("%Y%m%d"),
                "SUMMARY:" + esc(title.replace("Holy Day: ", "")), "DESCRIPTION:" + esc(about), "TRANSP:TRANSPARENT",
                "END:VEVENT"]
    lines = []
    for line in out + ["END:VCALENDAR"]:  # the format allows 75 bytes a line
        while len(line.encode()) > 74:
            n = 74
            while len(line[:n].encode()) > 74:
                n -= 1
            lines.append(line[:n])
            line = " " + line[n:]
        lines.append(line)
    return "\r\n".join(lines) + "\r\n"


def new_file(name, force):
    path = Path(name).expanduser()
    if path.exists() and not force:
        die("%s already exists. Choose another name or add --force" % path)
    if not path.parent.is_dir():
        die("no such folder: %s" % path.parent)
    return path


def cmd_calendar(db, a):
    c = Calendar()
    when = a.when or datetime.date.today().isoformat()
    if re.match(r"^\d{3,4}$", when):
        n = int(when)
        years = [n] if n < 1000 else [n - 1844, n - 1843]
        if not any(y in c.years for y in years):
            die("the published dates cover 172 to 221 B.E. (2015 to 2065)")
        events = [e for y in years if y in c.years for e in c.events(y) if n < 1000 or e[0].year == n]
        print("%s\n" % ("%d B.E." % n if n < 1000 else n))
    else:
        try:
            d = datetime.date.fromisoformat(when)
        except ValueError:
            die("give a date as YYYY-MM-DD, or a year such as 2027 or 184")
        now = c.badi(d)
        print("%s, until sunset: %s" % (nice(d), c.name(now)))
        if d + DAY <= datetime.date(2065, 3, 19):
            print("From sunset that evening: %s" % c.name(c.badi(d + DAY)))
        ahead = [e for y in (now[0], now[0] + 1) if y in c.years for e in c.events(y) if e[1] >= d]
        on = [e for e in ahead if e[0] <= d]
        if on:
            print("\nOn this day:")
            for e in on:
                show_event(e)
        later = [e for e in ahead if e[0] > d]
        events = [e for e in later if "Feast" in e[2]][:3] + [e for e in later if "Feast" not in e[2]][:4]
        events.sort()
        print("\nComing up:")
    if a.ics:
        path = new_file(a.ics, a.force)
        path.write_bytes(ics(events, c.source).encode("utf-8"))
        print("Saved %d dates to %s" % (len(events), path))
    else:
        for e in events:
            show_event(e)
    print("\nEach day begins at sunset on the evening before the date shown.\nDates: " + c.source)


# ---------------------------------------------------------------- handouts

TALKS = {"promulgation-universal-peace", "paris-talks", "twelve-table-talks-abdul-baha", "fwu"}
PAGE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>%s</title><style>
body{font:12.5pt/1.6 Georgia,"Times New Roman",serif;color:#1c1c1c;background:#fff;max-width:36em;margin:2.5em auto;padding:0 1.25em}
h1{font-size:1.7em;line-height:1.25;font-weight:normal;text-align:center;margin:0 0 .3em}
.sub{text-align:center;color:#555;margin:0 0 2.2em}
h2{font-size:1.1em;font-weight:normal;letter-spacing:.04em;border-bottom:1px solid #bbb;padding-bottom:.25em;margin:2.2em 0 1em}
.item{margin:0 0 1.8em}.item p{margin:0 0 .7em}.item .by{font-size:.85em;color:#555;text-align:right;margin:0}
p,.by{orphans:3;widows:3}h2{break-after:avoid}.by{break-before:avoid}
.src{font-size:.8em;line-height:1.5;color:#444;border-top:1px solid #bbb;margin-top:3em;padding-top:1em}
.src ol{padding-left:1.4em}.src a{color:inherit;overflow-wrap:anywhere}
@media print{body{margin:0 auto}@page{margin:2cm}}
</style></head><body>
%s
</body></html>
"""


def passage_unit(db, pid):
    """(row, paragraphs) for ID, or for the whole prayer or extract when written ID+."""
    r = find(db, pid.rstrip("+"))
    if r["author"] in (None, EDITORIAL, ENCLOSURE, SEE_HEADING):
        die("%s has no confirmed author (%s), so it cannot go in a handout" % (r["id"], r["author"] or "unresolved"))
    if not pid.endswith("+"):
        return r, [unnumbered(r["text"])]
    rows = db.execute("select text, citation from passages where slug=? and unit=? order by seq",
                      (r["slug"], r["unit"])).fetchall()
    return r, [unnumbered(x["text"]) for x in rows if x["text"] != x["citation"]]


def cmd_handout(db, a):
    """Write passages to a page for printing, copied from the library and never retyped."""
    need_texts(db)
    path = new_file(a.file, a.force)
    kind = path.suffix.lower()
    if kind not in (".html", ".md"):
        die("name the file .html (to print) or .md (to edit)")
    web, esc = kind == ".html", html.escape
    out, src = [], []
    out.append("<h1>%s</h1>" % esc(a.title) if web else "# %s\n" % a.title)
    if a.subtitle:
        out.append('<p class="sub">%s</p>' % esc(a.subtitle) if web else "%s\n" % a.subtitle)
    words = 0
    for item in a.items:
        if item.startswith("#"):
            head = item.lstrip("# ")
            out.append("<h2>%s</h2>" % esc(head) if web else "## %s\n" % head)
            continue
        r, paras = passage_unit(db, item)
        words += sum(len(p.split()) for p in paras)
        place = r["title"] + (", " + r["section"].replace(" › ", ", ") if r["section"] else "") + (
            ", p. " + r["page"] if r["page"] else "")
        who = r["author"] + (" (from the record of a talk)" if r["slug"] in TALKS and r["author"] == AB else "")
        src.append((who, place, r["url"]))
        if web:
            out.append('<div class="item">%s\n<p class="by">%s [%d]</p></div>' % (
                "\n".join("<p>%s</p>" % esc(p) for p in paras), esc(who), len(src)))
        else:
            out.append("\n>\n".join("> " + re.sub(r"([*_])", r"\\\1", p) for p in paras) + "\n>\n> — %s [%d]\n" % (who, len(src)))
    if not src:
        die("no passages given")
    notice = NOTICE.split(". ")[0] + ". Reproduced for non-commercial use from the Bahá’í Reference Library."
    if web:
        out.append('<div class="src"><p>Sources</p><ol>%s</ol><p>%s</p></div>' % ("".join(
            '<li>%s, <i>%s</i><br><a href="%s">%s</a></li>' % (esc(w), esc(p), esc(u), esc(u)) for w, p, u in src), esc(notice)))
    else:
        out.append("---\n\nSources\n\n%s\n\n%s\n" % (
            "\n".join("%d. %s, *%s* <%s>" % (n, w, p, u) for n, (w, p, u) in enumerate(src, 1)), notice))
    body = "\n".join(out)
    path.write_text(PAGE % (esc(a.title), body) if web else body, encoding="utf-8")
    print("Saved %d passages (%d words, about %d min read aloud) to %s" % (len(src), words, max(1, round(words / 130)), path))


def cmd_works(db, a):
    for r in db.execute("select w.*, count(p.rid) n from works w left join passages p on p.slug=w.slug "
                        "where w.coll != 'messages' group by w.slug order by w.coll desc, w.kind, w.title"):
        print("%-48s %-17s %s (%d)" % (r["slug"], r["kind"], r["title"], r["n"]))
    n = db.execute("select count(*) from works where coll='messages'").fetchone()[0]
    print("Individual House of Justice messages: %d" % n)
    missing = [s for s in ARCHIVE if not db.execute("select 1 from works where slug=?", (s,)).fetchone()]
    if missing:
        print("Older-site works not downloaded (sync <slug>): " + " ".join(missing))


def cmd_sections(db, a):
    need_texts(db)
    check_work(db, a.work)
    for r in db.execute("select section, count(distinct unit) u, min(seq) s from passages where slug=? "
                        "group by section order by s", (a.work,)):
        first = db.execute("select id from passages where slug=? and seq=?", (a.work, r["s"])).fetchone()
        print("%4d  %s  [starts at %s]" % (r["u"], r["section"] or "(no heading)", first["id"]))


def cmd_list(db, a):
    need_texts(db)
    check_work(db, a.work)
    rows = [r for r in db.execute(SELECT + "where p.slug=? order by p.seq", (a.work,))
            if fold(a.section) in fold(r["section"])]
    last, n = None, 0
    for r in rows:
        if r["unit"] == last or r["text"] == r["citation"]:
            continue
        last, n = r["unit"], n + 1
        words = sum(len(x["text"].split()) for x in rows if x["unit"] == r["unit"])
        print("[%s] %s | %s | %d words\n  %s…" % (r["id"], r["author"] or "author unresolved",
              r["section"], words, " ".join(r["text"].split()[:12])))
        if n == a.limit:
            print("(stopped at %d; raise --limit for more)" % n)
            break
    if not n:
        print("Nothing under that heading. Run: sections " + a.work)


def main():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Search the Bahá'í Reference Library locally")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("sync", help="download or update texts")
    p.add_argument("what", nargs="*", help="core (default), messages, archive, all, or an older-site slug")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("search", help="find passages; quote a phrase to match it exactly")
    p.add_argument("query")
    p.add_argument("--author")
    p.add_argument("--work")
    p.add_argument("--kind", choices=["sacred-writings", "prayers", "guardian", "house-of-justice",
                                      "compilation", "other"])
    p.add_argument("--any", action="store_true", help="match any word instead of all")
    p.add_argument("--limit", type=int, default=8)
    p.add_argument("--chars", type=int, default=700)
    p = sub.add_parser("show", help="full passage by id")
    p.add_argument("id")
    p.add_argument("--context", type=int, default=0, help="paragraphs before and after")
    p.add_argument("--unit", action="store_true", help="the whole prayer or extract")
    p = sub.add_parser("verify", help="check a quotation is word for word")
    p.add_argument("id")
    p.add_argument("quote")
    p.add_argument("--span", type=int, default=3, help="following paragraphs the quote may run into")
    p = sub.add_parser("check", help="is this a real quotation? searches the whole library for it")
    p.add_argument("quote")
    p = sub.add_parser("calendar", help="Bahá'í date, Feasts and Holy Days")
    p.add_argument("when", nargs="?", help="YYYY-MM-DD, or a year such as 2027 or 184 (default: today)")
    p.add_argument("--ics", metavar="FILE", help="save the dates for a phone or computer calendar")
    p.add_argument("--force", action="store_true", help="replace an existing file")
    p = sub.add_parser("handout", help="write passages to a page for printing")
    p.add_argument("file", help="name ending in .html or .md")
    p.add_argument("items", nargs="+", help="passage ids in order; ID+ for a whole prayer; '# Words' for a heading")
    p.add_argument("--title", required=True)
    p.add_argument("--subtitle")
    p.add_argument("--force", action="store_true", help="replace an existing file")
    p = sub.add_parser("bundle", help="maintainers: rebuild the texts that ship with the plugin")
    p.add_argument("--partial", action="store_true")
    sub.add_parser("works", help="list available works")
    p = sub.add_parser("sections", help="headings in a work")
    p.add_argument("work")
    p = sub.add_parser("list", help="list prayers or extracts under a heading")
    p.add_argument("work")
    p.add_argument("section")
    p.add_argument("--limit", type=int, default=30)
    a = ap.parse_args()
    db = connect()
    load_bundle(db)
    try:
        globals()["cmd_" + a.cmd](db, a)
    except urllib.error.URLError as e:
        die("could not reach the library: %s" % e)


if __name__ == "__main__":
    main()
