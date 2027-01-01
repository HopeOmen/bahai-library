#!/usr/bin/env python3
"""Local search over the Bahá'í Reference Library. Standard library only (Python 3.9+).

The texts ship with the plugin in data/texts-*.jsonl.gz. On first use they are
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
import math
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
DATA = Path(__file__).resolve().parent.parent / "data"
PART = 4000000  # bytes: start another file after this, as plugin directories refuse files over 5 MiB
CALENDAR = DATA / "calendar.json"
PLACE = HOME / "place.json"  # kept on this computer only
GUIDE = DATA / "topics.json"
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
    "be": [(r"^supplement: extracts from the talks of", AB)],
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


TALK_HEAD = re.compile(r"^(?:\d{1,2} [A-Z][a-z]+ \d{4}|(?:Talk|Address|Discourse|Reception|Remarks) (?:at|to|by|before|given|in|for|on) (?:the |a )?[A-Z0-9‘“].{3,200}"
                       r"|.{0,16}[Nn]otes by .{3,80}|From (?:Stenographic |Persian )?Notes|\(.{3,60}\)|Translated by .{3,40}"
                       r"|\d{1,2}(?: \w+)? ?[–-] ?\d{1,2} \w+ \d{4})$")


HEADNOTE = {"kitab-i-aqdas": "A number of Tablets revealed by Bahá’u’lláh after the", "tablets-divine-plan": "Revealed on "}


def talk_headings(slug, rows):
    """The date, place and note-taker printed above a recorded talk are not the speaker's words."""
    for r in rows:
        if slug in HEADNOTE and r["text"].startswith(HEADNOTE[slug]):
            r["author"] = EDITORIAL
    if slug in TALKS:
        for r in rows:
            title = slug == "paris-talks" and not re.search(r"[.!?…:;,”’—]$", r["text"])  # chapter names and dates
            if r["author"] == AB and len(r["text"]) < 220 and (title or TALK_HEAD.match(r["text"])):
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
        if slug == "be" and re.match(r"\(Compiled for inclusion|Revised July", r["text"]):
            r["author"] = EDITORIAL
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
    seen_body, dashed = not front, False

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
        num = None if "url" in b else NUMBER.match(text.replace("\u2060", ""))
        if num and not hit:  # where chapters are printed as "– 7 –", a bare number belongs to a list
            dashed = dashed or not text[0].isalnum()
            num = num if not (dashed and text[0].isalnum() and not any(BACK.match(fold(h)) for h in heads.values())) else None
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


def parts():
    return sorted(DATA.glob("texts-*.jsonl.gz"))


def bundled():
    """The heading line of the included texts, then one line for each work."""
    for i, part in enumerate(parts()):
        with gzip.open(str(part), "rt", encoding="utf-8") as f:
            head = json.loads(f.readline())
            if i == 0:
                yield head
            for line in f:
                yield json.loads(line)


def bundle_stamp(built):
    return "%s/%d" % (built, sum(p.stat().st_size for p in parts()))


def load_bundle(db):
    """Index the texts that ship with the plugin, keeping anything newer already synced."""
    items = bundled()
    head = next(items, None)
    if not head:
        return
    stamp = bundle_stamp(head["built"])
    old = db.execute("select value from meta where key='bundle'").fetchone()
    if old and old[0] == stamp:
        return
    have = {r["slug"]: r for r in db.execute("select slug, fetched, version from works")}
    told = False
    for item in items:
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
    """Maintainers: write the indexed texts to data/texts-*.jsonl.gz."""
    need_texts(db)
    missing = coverage(db)
    if missing and not a.partial:
        die("not everything is downloaded: %s. Use --partial to bundle anyway" % "; ".join(missing))
    DATA.mkdir(exist_ok=True)
    built = db.execute("select max(fetched) from works").fetchone()[0]
    line = lambda x: (json.dumps(x, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
    works = db.execute("select %s from works order by coll, slug" % ",".join(WORK_KEYS)).fetchall()
    made, n, at = [], 0, 0
    while at < len(works):
        made.append(DATA / ("texts-%d.part" % (len(made) + 1)))
        with open(str(made[-1]), "wb") as raw, gzip.GzipFile("", "wb", 9, raw, mtime=0) as out:
            out.write(line({"format": 2, "built": built, "notice": NOTICE}))
            while at < len(works) and raw.tell() < PART:
                rows = [list(r) for r in db.execute("select %s from passages where slug=? order by seq"
                                                    % ",".join(ROW_KEYS), (works[at]["slug"],))]
                out.write(line({"work": list(works[at]), "rows": rows}))
                out.flush()
                n, at = n + len(rows), at + 1
    for old in parts():
        old.unlink()
    for p in made:
        p.replace(p.with_suffix(".jsonl.gz"))
    with db:
        db.execute("insert or replace into meta values('bundle', ?)", (bundle_stamp(built),))
    print("Bundled %d works, %d passages in %d files: %s MB" % (
        len(works), n, len(made), " + ".join("%.1f" % (p.stat().st_size / 1e6) for p in parts())))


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
    talk_headings(work["slug"], rows)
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


def cmd_news(db, a):
    """What the official library has that this copy does not."""
    have = {r["slug"]: r["version"] for r in db.execute("select slug,version from works")}
    try:
        messages, core = message_catalog(), core_catalog()
    except OSError as e:
        messages = core = None
        print("Could not reach bahai.org (%s). Showing the included messages only.\n" % e)
    if messages is not None:
        if not messages or not core:
            die("the library listing came back empty; its layout may have changed")
        new = sorted((w for w in messages + core if w["slug"] not in have), key=lambda w: w["slug"], reverse=True)
        changed = [w for w in messages + core if w["slug"] in have and have[w["slug"]] != w["version"]]
        for name, group in (("NEW", new), ("CHANGED", changed)):
            for w in group:
                print("%s: %s\n  %s" % (name, w.get("title") or w["slug"], w["url"]))
        print("%d new and %d changed on bahai.org.%s\n" % (
            len(new), len(changed), " To add them here: news --get" if (new or changed) and not a.get else ""))
        if a.get:
            for w in new + changed:
                print("ok  %-30s %5d passages" % (w["slug"], build_new(db, w, fetch(w["file"]))), flush=True)
    print("Latest messages in this library:")
    for r in db.execute("select w.title, w.url, (select id from passages p where p.slug=w.slug order by seq limit 1) id "
                        "from works w where coll='messages' order by slug desc limit ?", (a.latest,)):
        print("  [%s] %s\n    %s" % (r["id"], r["title"].replace("Message: ", "", 1), r["url"]))
    print(NOTICE)


# --------------------------------------------------------------------- reading

def need_texts(db):
    if not db.execute("select 1 from works limit 1").fetchone():
        die("no texts available: data/texts-*.jsonl.gz are missing from the plugin. Run: bahai.py sync core")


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
    topics = [] if a.work or a.author or a.kind or '"' in a.query else match_topics(a.query)
    if topics:
        print("The topic guide has chosen passages on this. Run: topic \"%s\"\n" % topics[0]["name"])
    miss = coverage(db)
    if miss:
        print("Not searched (not downloaded): " + "; ".join(miss))
    print(NOTICE)


SCRIPTURE = (BAHA, BAB, AB)


def sentences(text):
    """Whole sentences of a passage, exactly as printed."""
    text = unnumbered(text)
    cut = [0] + [m.end() for m in re.finditer(r"[.!?][”’\"']?\s+(?=[“‘\"]?[A-ZÀ-Ý])", text)] + [len(text)]
    return [text[i:j].strip() for i, j in zip(cut, cut[1:])]


def cmd_short(db, a):
    """Short complete sentences of scripture on a theme, to learn by heart or put on a card."""
    need_texts(db)
    groups, added = parse_query(a.query)
    if not groups:
        die("empty query")
    rows = db.execute(
        "select p.*, w.title, w.kind, w.note, bm25(fts) rank from fts join passages p on p.rid=fts.rowid "
        "join works w on w.slug=p.slug where fts match ? and p.author in (?,?,?) order by rank limit 1500",
        (" AND ".join(either(g) for g in groups),) + SCRIPTURE).fetchall()
    words = [[[stem(w) for w in t.split()] for t in g] for g in groups]
    found, seen = [], set()
    for r in rows:
        if r["text"].isupper():
            continue
        for s in sentences(r["text"]):
            n = len(s.split())
            f = " %s " % " ".join(stem(x[0]) for x in tokens(s))
            if not 4 <= n <= a.max or not re.search(r"[.!][”’\"']?$", s) or not re.match(r"[“‘\"]?[A-ZÀ-Ý]", s):
                continue
            if re.search(r"[“”…\[(]|\.\.\.", s) or re.match(r"O [^.,;:]*!$", s):  # a greeting on its own says nothing
                continue
            hit = [min([i for i, t in enumerate(g) if " %s " % " ".join(t) in f] or [99]) for g in words]
            key = " ".join(x[0] for x in tokens(s))
            if max(hit) == 99 or key in seen or re.match(r"(?:Question|Answer):", s) or (
                    ["justice"] in groups and re.search(r"Houses? of Justice", s)):
                continue
            seen.add(key)
            # Teachings before storytelling, the word asked for before its synonyms, medium length first.
            told = len(re.findall(r"\b(?:he|she|his|her|him|they|them|their|was|were|had|did|said|went|came|I|we|our|us|this|these|those)\b",
                                  s, re.I))
            found.append((min(told, 2) + 2 * (max(hit) > 0) + (n < 6) + (n > 16) + (r["slug"] in ANTHOLOGIES)
                          - (r["slug"] == "hidden-words"), r["kind"] == "compilation", r["rank"], s, r))
    found.sort(key=lambda x: x[:3])
    for x in found[:a.limit]:
        r = x[4]
        print("“%s”\n  %s\n  %s\n" % (x[3], label(r), r["url"]))
    print("%d shown of %d sentences of up to %d words.%s" % (
        min(len(found), a.limit), len(found), a.max,
        " Read each in context with: show ID --context 1" if found else " Try a related word, or a higher --max."))
    print(NOTICE)


# ------------------------------------------------- Persian and Arabic originals

ORIGINALS = DATA / "originals.jsonl.gz"
ARABIC = re.compile("[\u0621-\u064a\u0671-\u06d3]")
LETTERS = str.maketrans("يىئكةۀأإآٱؤ۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "یییکههااااو01234567890123456789")
_originals = []


def letters(s):
    """Persian or Arabic without vowel marks, with one form for letters that keyboards write in two ways."""
    s = re.sub("[\u064b-\u065f\u0670\u0640\u200b-\u200f\u2060\u0621]", "", unicodedata.normalize("NFKC", s))
    return squash(re.sub(r"[\W_]+", " ", s.translate(LETTERS)))


def originals():
    """(stretches in order, English id -> place in that list). A stretch pairs a few paragraphs of each language."""
    if not _originals:
        found, where, work = [], {}, None
        if ORIGINALS.exists():
            with gzip.open(str(ORIGINALS), "rt", encoding="utf-8") as f:
                for line in f:
                    x = json.loads(line)
                    if "work" in x:
                        work = x
                        continue
                    x["work"], x["title"] = work["work"], work["title"]
                    for i in x["en"]:
                        where[i] = len(found)
                    found.append(x)
        _originals.extend((found, where))
    return _originals


def runs(words, n=8):
    """Every run of n words; a shorter text counts as one run."""
    return {tuple(words[i:i + n]) for i in range(max(1, len(words) - n + 1))}


def twins(db, rows):
    """(rows, is all of it there): the same English text in a book whose original is here, such as a prayer
    that is also in Prayers and Meditations. Prayers share closing phrases, so most of the text has to agree."""
    found, where = originals()
    books = sorted({x["work"] for x in found})
    if not rows or not books:
        return [], False
    each = [[x[0] for x in tokens(unnumbered(r["text"]))] for r in rows if not re.fullmatch(r"\(.*\)", r["text"])]
    each = [p for p in each if len(p) > 3]  # not the author's name below a prayer
    mine, out = set().union(*(runs(p) for p in each)), {}
    for p in each:
        for i in sorted(set(range(0, max(1, len(p) - 7), 8)) | {max(0, len(p) - 8)}):
            for c in db.execute("select p.* from fts join passages p on p.rid=fts.rowid where fts match ? and p.slug in (%s)"
                                % ",".join("?" * len(books)), ['"%s"' % " ".join(p[i:i + 8])] + books):
                theirs = runs([x[0] for x in tokens(unnumbered(c["text"]))])
                if c["id"] in where and (len(theirs & mine) >= .6 * min(len(theirs), len(mine))):
                    out.setdefault((c["slug"], c["section"]), {})[c["seq"]] = (c, theirs & mine)
    shared = lambda g: len(set().union(*(t for _, t in g.values())))
    groups = []  # paragraphs that stand together, not the same rubric above another prayer
    for g in out.values():
        for k in sorted(g):
            if groups and groups[-1][0] is g and k - max(groups[-1][1]) <= 3:
                groups[-1][1][k] = g[k]
            else:
                groups.append((g, {k: g[k]}))
    best = max((g for _, g in groups), key=shared) if groups else {}
    if not best or shared(best) < .8 * len(mine):
        return [], False
    got = set().union(*(t for _, t in best.values()))
    return [best[k][0] for k in sorted(best)], all(len(runs(p) & got) >= .6 * len(runs(p)) for p in each)


def original_of(db, rows):
    """(stretches, whether every match is certain, the rows they belong to)"""
    found, where = originals()
    complete = True
    if not any(r["id"] in where for r in rows):
        rows, complete = twins(db, rows)
    at = sorted({where[r["id"]] for r in rows if r["id"] in where})
    some, ids = [found[i] for i in at], {r["id"] for r in rows}
    # A whole numbered prayer or extract is certain even where the lines within it are not.
    whole = {k for k in {(x["work"], x["part"]) for x in some if x["part"] is not None}
             if all(set(x["en"]) <= ids for x in found if (x["work"], x["part"]) == k)}
    return some, complete and bool(some) and all(x["sure"] or (x["work"], x["part"]) in whole for x in some), rows


def cmd_original(db, a):
    """The Persian or Arabic text of an English passage, or the English of Persian or Arabic words."""
    need_texts(db)
    found, where = originals()
    if not found:
        die("the originals are missing from this copy; reinstall the plugin")
    if not a.what:
        print("Books with their Persian or Arabic original (the English of a few passages is matched with less certainty):")
        names = {x["work"]: x["title"] for x in found}
        for r in db.execute("select slug, title from works order by title"):
            if r["slug"] in names:
                mine = [x for x in found if x["work"] == r["slug"]]
                n = sum(len(x["en"]) for x in mine)
                print("  %s | %s | %d%% of passages matched with certainty" % (
                    r["title"], names[r["slug"]], 100 * sum(len(x["en"]) for x in mine if x["sure"]) // max(1, n)))
        return
    if ARABIC.search(a.what):
        return search_originals(db, a.what, a.limit)
    r = find(db, a.what.rstrip("+"))
    rows = [r]
    if a.unit or a.what.endswith("+"):
        rows = db.execute(SELECT + "where p.slug=? and p.unit=? order by p.seq", (r["slug"], r["unit"])).fetchall()
    some, sure, used = original_of(db, rows)
    print("%s\n%s\n" % (label(r), r["url"]))
    if not some:
        print("The original of this passage is not included. To see which books have theirs: original\n"
              "The official Persian and Arabic library: %s/fa/library/" % NEW)
        return
    if used[0]["slug"] != r["slug"]:
        print("The same words are in %s, where the original is:" % label(find(db, used[0]["id"])))
    if not sure and len(some) == 1:  # show what stands on either side as well
        i = found.index(some[0])
        some = [x for x in found[max(0, i - 1):i + 2] if x["work"] == some[0]["work"]]
    print("ORIGINAL | %s%s\n" % (some[0]["title"], "" if sure else
          " | NOTE: the match is not certain. The passage is probably among these paragraphs; compare before quoting."))
    for x in some:
        for i, text in x["text"]:
            print("[%s] %s\n" % (i, text))
    more = [i for x in some for i in x["en"] if i not in [u["id"] for u in used]]
    if sure and more:
        print("These lines also cover the English of: " + " ".join("[%s]" % i for i in more))
    print("%s/r/%s\n%s" % (NEW, some[0]["text"][0][0], NOTICE))


def search_originals(db, words, limit=5):
    want, hits = letters(words), []
    parts = want.split()
    for x in originals()[0]:
        t = " %s " % letters(" ".join(p[1] for p in x["text"]))
        whole = " %s " % want in t
        if whole or len(parts) > 1 and all(" %s " % w in t for w in parts):
            hits.append((not whole, len(t), x))
    hits.sort(key=lambda h: h[:2])
    exact = sum(not h[0] for h in hits)
    print("%d passages with these words in this order%s\n" % (
        exact, "" if exact else "; %d with all of them in another order" % len(hits)))
    for _, _, x in hits[:limit]:
        text = " ".join(p[1] for p in x["text"])
        print("%s\n[%s] %s/r/%s" % (text[:600] + (" …" if len(text) > 600 else ""), x["text"][0][0], NEW, x["text"][0][0]))
        for i in x["en"]:
            r = find(db, i)
            print("  %s%s\n  %s%s" % ("" if x["sure"] else "(match not certain) ", label(r), r["text"][:400],
                                     " …" if len(r["text"]) > 400 else ""))
        print()
    print(NOTICE)
    return exact


def verify_original(db, pid, quote, span):
    """Check a Persian or Arabic quotation against the passage with that id, in either language."""
    found, where = originals()
    i = where.get(pid, next((n for n, x in enumerate(found) if pid in [p[0] for p in x["text"]]), None))
    if i is None:
        die("no original with id " + pid)
    near = [x for x in found[i:i + 1 + span] if x["work"] == found[i]["work"]]
    hay, pos = " %s " % letters(" ".join(p[1] for x in near for p in x["text"])), 0
    for p in [letters(p) for p in re.split(ELLIPSIS, quote) if letters(p)]:
        n = hay.find(" %s " % p, pos)
        if n < 0:
            print("NOT VERBATIM: this part does not match %s:\n  %s" % (pid, p))
            sys.exit(1)
        pos = n + len(p) + 1
    print("VERBATIM (letters; vowel marks and punctuation were not compared): %s\n%s/r/%s" % (
        found[i]["title"], NEW, found[i]["text"][0][0]))


# ---------------------------------------------------------------- topic guide

def stem(w):
    w = re.sub(r"(ies|ied)$", "y", w) if len(w) > 4 else w
    return re.sub(r"(ing|ed|es|s|d|e)$", "", w) if len(w) > 3 else w


def match_topics(q):
    """Topics of the guide that a question touches, best first. Danger to life, then loss, outranks the rest."""
    said = " %s " % " ".join(stem(w) for w in re.findall(r"\w+", re.sub(r"['‘’`]", "", fold(q))))
    hits = []
    if not GUIDE.exists():
        return hits
    for n, t in enumerate(json.loads(GUIDE.read_text(encoding="utf-8"))["topics"]):
        keys = [fold(t["name"])] + t["words"]
        got = [k for k in keys if " %s " % " ".join(stem(w) for w in re.findall(r"\w+", fold(k))) in said]
        if got:
            hits.append((-t.get("first", 0), -max(len(k.split()) for k in got), n, t))
    return [h[3] for h in sorted(hits, key=lambda h: h[:3])]


def from_phrase(text, at):
    """The text from a phrase onward, at the start of the phrase as printed."""
    want, t = [x[0] for x in tokens(at)], tokens(text)
    for i in range(len(t) - len(want) + 1):
        if [x[0] for x in t[i:i + len(want)]] == want:
            return text[t[i][1]:]


def cmd_topic(db, a):
    need_texts(db)
    guide = json.loads(GUIDE.read_text(encoding="utf-8"))["topics"]
    if not a.words:
        for g in dict.fromkeys(t["group"] for t in guide):
            print("%s: %s" % (g, "; ".join(t["name"] for t in guide if t["group"] == g)))
        return
    q = " ".join(a.words)
    found = match_topics(q)
    if not found:
        print("No topic in the guide fits. Use: search \"%s\"" % q)
        return
    t = found[0]
    print("TOPIC: %s\nChosen for this plugin as a starting point. Not an official selection.\n" % t["name"])
    if t.get("care"):
        print("CARE (guidance for the assistant, not a text of the Faith): %s\n" % t["care"])
    for p in t["passages"]:
        r = dict(find(db, p["id"]))
        r["text"] = unnumbered(r["text"])
        if p.get("at"):
            r["text"] = "[STARTS PARTWAY: run show %s for the beginning] …%s" % (r["id"], from_phrase(r["text"], p["at"]))
        emit(r, a.chars)
    if found[1:]:
        print("Also related: " + "; ".join(x["name"] for x in found[1:5]))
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
    if ARABIC.search(a.quote):
        return verify_original(db, a.id.strip("[]"), a.quote, a.span)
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
    if ARABIC.search(a.quote):
        if not search_originals(db, a.quote, 3):
            print("Not found word for word in the 18 originals included here. It may be from another Tablet: "
                  "look at %s/fa/library/" % NEW)
        return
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


def solar(when):
    """Declination of the sun (radians) and equation of time (minutes) at a UTC time. NOAA's method."""
    t = ((when - datetime.datetime(2000, 1, 1, 12)).total_seconds() / 86400) / 36525
    sin, cos, rad = math.sin, math.cos, math.radians
    mean = rad((280.46646 + t * (36000.76983 + t * 0.0003032)) % 360)
    anom = rad(357.52911 + t * (35999.05029 - 0.0001537 * t))
    ecc = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)
    centre = (sin(anom) * (1.914602 - t * (0.004817 + 0.000014 * t)) + sin(2 * anom) * (0.019993 - 0.000101 * t)
              + sin(3 * anom) * 0.000289)
    node = rad(125.04 - 1934.136 * t)
    long = mean + rad(centre - 0.00569 - 0.00478 * sin(node))
    tilt = rad(23 + (26 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60) / 60 + 0.00256 * cos(node))
    y = math.tan(tilt / 2) ** 2
    eq = 4 * math.degrees(y * sin(2 * mean) - 2 * ecc * sin(anom) + 4 * ecc * y * sin(anom) * cos(2 * mean)
                          - 0.5 * y * y * sin(4 * mean) - 1.25 * ecc * ecc * sin(2 * anom))
    return math.asin(sin(tilt) * sin(long)), eq


class Place:
    """Sunrise, noon and sunset for one place, worked out here without internet access."""

    def __init__(self, lat, lon, zone=None, name=None):
        self.lat, self.lon, self.zone, self.name = lat, lon, zone, name or "%.2f, %.2f" % (lat, lon)
        self.tz = None  # the computer's own time zone
        if zone:
            try:
                from zoneinfo import ZoneInfo
                self.tz = ZoneInfo(zone)
            except Exception:
                die("unknown time zone '%s'. Use a name such as Europe/London (on Windows, first run: "
                    "pip install tzdata)" % zone)

    def local(self, utc):
        return utc.replace(tzinfo=datetime.timezone.utc).astimezone(self.tz)

    def sun(self, d):
        """(sunrise, noon, sunset) in local time for a date; sunrise and sunset are None when the sun
        does not rise or set that day."""
        for solar_day in (d, d - DAY, d + DAY):  # near the date line the two dates can differ
            base = datetime.datetime.combine(solar_day, datetime.time())

            def event(side):
                m = 720 - 4 * self.lon
                for _ in range(4):
                    dec, eq = solar(base + datetime.timedelta(minutes=m))
                    if side:
                        lat = math.radians(self.lat)
                        c = (math.cos(math.radians(90.833)) / (math.cos(lat) * math.cos(dec))
                             - math.tan(lat) * math.tan(dec))
                        if abs(c) > 1:
                            return None
                    m = 720 - 4 * (self.lon + (side * math.degrees(math.acos(c)) if side else 0)) - eq
                return self.local(base + datetime.timedelta(minutes=m))
            noon = event(0)
            if noon.date() == d:
                return event(1), noon, event(-1)


def clock(t):
    if t is None:
        return "none"
    t += datetime.timedelta(seconds=30)
    return "%d:%02d %s" % (t.hour % 12 or 12, t.minute, "am" if t.hour < 12 else "pm")


def the_place(a):
    """The place given on the command line, or the one saved with 'place'."""
    if a.at:
        m = re.match(r"^\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*$", a.at)
        if not m or abs(float(m.group(1))) > 90 or abs(float(m.group(2))) > 180:
            die("give the place as latitude,longitude in degrees, such as --at=51.51,-0.13 (south and west are negative)")
        p = Place(float(m.group(1)), float(m.group(2)), a.tz, a.name)
    elif PLACE.exists():
        p = Place(**json.loads(PLACE.read_text(encoding="utf-8")))
    else:
        return None
    off = p.local(datetime.datetime(2027, 1, 1)).utcoffset().total_seconds() / 3600
    p.odd = abs((off - p.lon / 15 + 12) % 24 - 12) > 3.5
    if p.odd:
        print("NOTE: the time zone does not seem to fit this place. Check both, and use --tz.\n")
    return p


SUN_NOTE = "Times are calculated for a level horizon and may differ from local tables by a minute or two."


def cmd_place(db, a):
    if a.forget:
        if PLACE.exists():
            PLACE.unlink()
        print("No place is saved.")
        return
    p = the_place(a)
    if not p:
        print("No place is saved. Use: place --at=LATITUDE,LONGITUDE --tz Area/City --name \"Town\"")
        return
    if p.odd:
        die("not saved")
    if a.at:
        PLACE.parent.mkdir(parents=True, exist_ok=True)
        PLACE.write_text(json.dumps({"lat": p.lat, "lon": p.lon, "zone": p.zone, "name": p.name}, ensure_ascii=False),
                         encoding="utf-8")
        print("Saved on this computer only: " + str(PLACE))
    rise, noon, down = p.sun(datetime.date.today())
    print("%s (%.2f, %.2f; %s). Today: sunrise %s, noon %s, sunset %s\n%s" % (
        p.name, p.lat, p.lon, p.zone or "this computer's time zone", clock(rise), clock(noon), clock(down), SUN_NOTE))


def cmd_fast(db, a):
    """Sunrise and sunset for each day of the Fast."""
    c, p = Calendar(), the_place(a)
    if not p:
        die("give the place: fast --at=LATITUDE,LONGITUDE --tz Area/City --name \"Town\"")
    today = datetime.date.today()
    year = a.year or today.year + (today > c.day(today.year - 1844, 19, 19))
    y = year if year < 1000 else year - 1844
    if y not in c.years:
        die("the published dates cover 172 to 221 B.E. (2016 to 2065 for the Fast)")
    days = []
    for n in range(1, 20):
        d = c.day(y, 19, n)
        rise, _, down = p.sun(d)
        days.append((n, d, rise, down))
    title = "The Fast, %d B.E. (%d)" % (y, days[0][1].year)
    shift = days[0][2] and days[-1][2] and days[0][2].utcoffset() != days[-1][2].utcoffset()
    notes = ["Fasting is from sunrise to sunset.", SUN_NOTE, "Dates: " + c.source]
    if shift:
        notes.insert(1, "The clocks change during the Fast. The times allow for it.")
    if any(r is None or s is None for _, _, r, s in days):
        notes.insert(0, "On some days the sun does not rise or set here. Ask the National Spiritual Assembly what to observe.")
    table = [(str(n), nice(d), clock(r), clock(s)) for n, d, r, s in days]
    if a.save:
        path = new_file(a.save, a.force)
        if path.suffix.lower() != ".html":
            die("name the file .html")
        esc = html.escape
        body = "<h1>%s</h1>\n<p class=\"sub\">%s</p>\n<table><tr><th>Day</th><th>Date</th><th>Sunrise</th><th>Sunset</th></tr>\n%s</table>\n<div class=\"src\">%s</div>" % (
            esc(title), esc(p.name), "\n".join("<tr>%s</tr>" % "".join("<td>%s</td>" % esc(x) for x in row) for row in table),
            "".join("<p>%s</p>" % esc(x) for x in notes))
        path.write_text(PAGE % (esc(title), body), encoding="utf-8")
        print("Saved to %s" % path)
        return
    print("%s, %s\n\nDay  %-21s %-9s %s" % (title, p.name, "Date", "Sunrise", "Sunset"))
    for row in table:
        print("%3s  %-21s %-9s %s" % row)
    print("\n" + "\n".join(notes))


def show_event(e, place=None):
    when = nice(e[0]) + (" to " + nice(e[1]) if e[1] != e[0] else "")
    fast = e[2] == "The Fast"  # it begins in the morning; everything else begins the evening before
    at = (place.sun(e[0])[0] if fast else place.sun(e[0] - DAY)[2]) if place else None
    print("%-21s %s%s%s" % (when, e[2], " | " + e[3] if e[3] else "", " | begins at %s, %s on %s" % (
        "sunrise" if fast else "sunset", clock(at), nice(e[0] if fast else e[0] - DAY)) if at else ""))


def ics(events, source, place=None):
    def esc(s):
        return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    out = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//bahai-library//calendar//EN"]
    for first, last, title, note in events:
        fast = title == "The Fast"
        at = (place.sun(first)[0] if fast else place.sun(first - DAY)[2]) if place else None
        about = "Begins at %s%s on %s. %sDates: %s" % ("sunrise" if fast else "sunset", ", %s in %s," % (
            clock(at), place.name) if at else "", nice(first if fast else first - DAY), re.sub(r" \[.*?\]", "", note[:1].upper() + note[1:]) + ". " if note else "", source)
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
    c, place = Calendar(), the_place(a)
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
        if place:
            rise, noon, down = place.sun(d)
            print("%s: sunrise %s, noon %s, sunset %s" % (place.name, clock(rise), clock(noon), clock(down)))
        ahead = [e for y in (now[0], now[0] + 1) if y in c.years for e in c.events(y) if e[1] >= d]
        on = [e for e in ahead if e[0] <= d]
        if on:
            print("\nOn this day:")
            for e in on:
                show_event(e, place)
        later = [e for e in ahead if e[0] > d]
        events = [e for e in later if "Feast" in e[2]][:3] + [e for e in later if "Feast" not in e[2]][:4]
        events.sort()
        print("\nComing up:")
    if a.ics:
        path = new_file(a.ics, a.force)
        path.write_bytes(ics(events, c.source, place).encode("utf-8"))
        print("Saved %d dates to %s" % (len(events), path))
    else:
        for e in events:
            show_event(e, place)
    print("\nEach day begins at sunset on the evening before the date shown.%s\nDates: %s" % ("\n" + SUN_NOTE if place else "", c.source))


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
.orig{font-family:"Geeza Pro","Noto Naskh Arabic","Traditional Arabic","Times New Roman",serif;font-size:1.12em;line-height:1.95}
.note{margin:0 0 .8em;color:#333;font-family:-apple-system,"Segoe UI",Helvetica,Arial,sans-serif;font-size:.88em}
p,.by{orphans:3;widows:3}h2{break-after:avoid}.by{break-before:avoid}
table{border-collapse:collapse;margin:0 auto}td,th{padding:.28em 1.1em;border-bottom:1px solid #ccc;text-align:left;font-weight:normal}th{color:#555}
.src{font-size:.8em;line-height:1.5;color:#444;border-top:1px solid #bbb;margin-top:3em;padding-top:1em}
.src ol{padding-left:1.4em}.src a{color:inherit;overflow-wrap:anywhere}
@media print{body{margin:0 auto}@page{margin:2cm}}
</style></head><body>
%s
</body></html>
"""


def passage_unit(db, pid):
    """(row, paragraphs) for ID, for the whole prayer or extract when written ID+, or for part of a
    passage when written ID::exact words."""
    pid, _, part = pid.partition("::")
    r = find(db, pid.rstrip("+"))
    if r["author"] in (None, EDITORIAL, ENCLOSURE, SEE_HEADING):
        die("%s has no confirmed author (%s), so it cannot go in a handout" % (r["id"], r["author"] or "unresolved"))
    if part:
        want, t = [x[0] for x in tokens(part)], tokens(r["text"])
        for i in range(len(t) - len(want) + 1 if want else 0):
            if [x[0] for x in t[i:i + len(want)]] == want:  # copied from the library, not from what was typed
                start, end = t[i][1], t[i + len(want) - 1][2]
                full = re.match(r"[.!?]", r["text"][end:])
                begins = re.search(r"(?:^|[.!?:][”’]?\s|[“‘])$", unnumbered(r["text"][:start]) if i else "")
                return r, [("" if begins else "… ") + r["text"][start:end] + (full.group() if full else " …")]
        die("these words are not in %s: %s" % (r["id"], part))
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
    words, noted, without = 0, False, []
    for item in a.items:
        if item.startswith("#"):
            head = item.lstrip("# ")
            out.append("<h2>%s</h2>" % esc(head) if web else "## %s\n" % head)
            continue
        if item.startswith("~"):
            noted, words = True, words + len(item.split())
            lines = [x.strip() for x in item.lstrip("~ ").split("\n") if x.strip()]
            out.append("".join('<p class="note">%s</p>' % esc(x) for x in lines) if web else "\n\n".join(lines) + "\n")
            continue
        r, paras = passage_unit(db, item)
        words += sum(len(p.split()) for p in paras)
        place = r["title"] + (", " + r["section"].replace(" › ", ", ") if r["section"] else "") + (
            ", p. " + r["page"] if r["page"] else "")
        who = r["author"] + (" (from the record of a talk)" if r["slug"] in TALKS and r["author"] == AB else "")
        src.append((who, place, r["url"]))
        first = []
        if a.original:
            some, sure, _ = original_of(db, [r] if not item.endswith("+") else db.execute(
                "select * from passages where slug=? and unit=? order by seq", (r["slug"], r["unit"])).fetchall())
            if sure and "::" not in item and all(set(x["en"]) <= {u["id"] for u in _} for x in some):
                first = [unnumbered(p[1]) for x in some for p in x["text"] if not re.fullmatch(r"[\W\d_]*", p[1])]
                paras = ["\u200f" + p for p in first] + paras if not web else paras
            else:
                without.append(r["id"])
        if web:
            out.append('<div class="item">%s\n<p class="by">%s [%d]</p></div>' % (
                "\n".join(['<p class="orig" dir="rtl" lang="fa">%s</p>' % esc(p) for p in first]
                          + ["<p>%s</p>" % esc(p) for p in paras]), esc(who), len(src)))
        else:
            out.append("\n>\n".join("> " + re.sub(r"([*_])", r"\\\1", p) for p in paras) + "\n>\n> — %s [%d]\n" % (who, len(src)))
    if not src:
        die("no passages given")
    notice = NOTICE.split(". ")[0] + ". Reproduced for non-commercial use from the Bahá’í Reference Library."
    if noted:
        notice = "Only the numbered passages are from the Bahá’í Writings. The other words were written for this page. " + notice
    if web:
        out.append('<div class="src"><p>Sources</p><ol>%s</ol><p>%s</p></div>' % ("".join(
            '<li>%s, <i>%s</i><br><a href="%s">%s</a></li>' % (esc(w), esc(p), esc(u), esc(u)) for w, p, u in src), esc(notice)))
    else:
        out.append("---\n\nSources\n\n%s\n\n%s\n" % (
            "\n".join("%d. %s, *%s* <%s>" % (n, w, p, u) for n, (w, p, u) in enumerate(src, 1)), notice))
    body = "\n".join(out)
    path.write_text(PAGE % (esc(a.title), body) if web else body, encoding="utf-8")
    print("Saved %d passages (%d words, about %d min read aloud) to %s" % (len(src), words, max(1, round(words / 130)), path))
    if without:
        print("In English only: %s. Either the original is not included, or the match is not certain, or only part of the "
              "passage is quoted." % " ".join(without))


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
    p = sub.add_parser("news", help="new messages and changed texts on bahai.org (needs internet access)")
    p.add_argument("--get", action="store_true", help="download them")
    p.add_argument("--latest", type=int, default=5, help="how many of the latest messages to list")
    p = sub.add_parser("search", help="find passages; quote a phrase to match it exactly")
    p.add_argument("query")
    p.add_argument("--author")
    p.add_argument("--work")
    p.add_argument("--kind", choices=["sacred-writings", "prayers", "guardian", "house-of-justice",
                                      "compilation", "other"])
    p.add_argument("--any", action="store_true", help="match any word instead of all")
    p.add_argument("--limit", type=int, default=8)
    p.add_argument("--chars", type=int, default=700)
    p = sub.add_parser("topic", help="chosen passages on a life question, such as grief or forgiveness")
    p.add_argument("words", nargs="*", help="a topic, or the question itself (leave out to list the topics)")
    p.add_argument("--chars", type=int, default=1300)
    p = sub.add_parser("short", help="short complete sentences on a theme, to memorize or put on a card")
    p.add_argument("query")
    p.add_argument("--max", type=int, default=20, help="most words in a sentence")
    p.add_argument("--limit", type=int, default=12)
    p = sub.add_parser("show", help="full passage by id")
    p.add_argument("id")
    p.add_argument("--context", type=int, default=0, help="paragraphs before and after")
    p.add_argument("--unit", action="store_true", help="the whole prayer or extract")
    p = sub.add_parser("verify", help="check a quotation is word for word")
    p.add_argument("id")
    p.add_argument("quote")
    p.add_argument("--span", type=int, default=3, help="following paragraphs the quote may run into")
    p = sub.add_parser("original", help="the Persian or Arabic of a passage, or the English of Persian or Arabic words")
    p.add_argument("what", nargs="?", help="a passage id (ID+ for the whole prayer or extract), or words in Persian or "
                   "Arabic (leave out to list the books)")
    p.add_argument("--unit", action="store_true", help="the whole prayer or extract")
    p.add_argument("--limit", type=int, default=5)
    p = sub.add_parser("check", help="is this a real quotation? searches the whole library for it")
    p.add_argument("quote")
    p = sub.add_parser("calendar", help="Bahá'í date, Feasts and Holy Days")
    p.add_argument("when", nargs="?", help="YYYY-MM-DD, or a year such as 2027 or 184 (default: today)")
    p.add_argument("--ics", metavar="FILE", help="save the dates for a phone or computer calendar")
    p.add_argument("--force", action="store_true", help="replace an existing file")
    spots = [p]
    p = sub.add_parser("fast", help="sunrise and sunset for each day of the Fast")
    p.add_argument("year", nargs="?", type=int, help="such as 2027 or 183 (default: the next Fast)")
    p.add_argument("--save", metavar="FILE", help="write a page for printing (.html)")
    p.add_argument("--force", action="store_true", help="replace an existing file")
    spots.append(p)
    p = sub.add_parser("place", help="remember a place for sunset times, on this computer only")
    p.add_argument("--forget", action="store_true")
    spots.append(p)
    for p in spots:
        p.add_argument("--at", metavar="LAT,LON", help="a place in degrees, such as --at=51.51,-0.13")
        p.add_argument("--tz", help="its time zone, such as Europe/London (default: this computer's)")
        p.add_argument("--name", help="its name, for the output")
    p = sub.add_parser("handout", help="write passages to a page for printing")
    p.add_argument("file", help="name ending in .html or .md")
    p.add_argument("items", nargs="+", help="passage ids in order; ID+ for a whole prayer; \"ID::exact words\" "
                   "for part of one; '# Words' for a heading; '~ Words' for your own notes")
    p.add_argument("--title", required=True)
    p.add_argument("--subtitle")
    p.add_argument("--original", action="store_true", help="print the Persian or Arabic above the English where it is included")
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
