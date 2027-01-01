"""Offline tests with invented sample text. Run: python3 -m unittest discover tests"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import bahai as b  # noqa: E402

NEW = """<body><h1>Sample</h1><nav><ul><li><a href="#1">Preface</a></li><li><a href="#3">Chapter One</a></li>
<li><a href="#9"> </a></li></ul></nav>
<p><a class="sf" id="1"></a>Preface</p><p><a class="sf" id="2"></a>An editor wrote this.</p>
<p><a class="sf" id="3"></a>Chapter One</p><p><a class="sf" id="4"></a>Words of <u>Sh</u>ine.<sup>1</sup></p>
<h2><a class="sf" id="5"></a>Notes</h2><p><a class="sf" id="6"></a>A footnote.</p></body>"""
PRAYERS = """<body><h2>Healing</h2><p><a id="1"></a>First line.</p><p><a id="2"></a>Second line.</p>
<p><a id="3"></a>—‘Abdu’l‑Bahá</p><p><a id="4"></a>Another.</p><p><a id="5"></a>—The Báb</p></body>"""
COMP = """<body><p><a id="1"></a>From Letters Written on Behalf of Shoghi Effendi</p><p><a id="2"></a>Text one.</p>
<p><a id="3"></a>(12 November 1930) [29]</p></body>"""
OLD = """<table><tr><td><p class="StextHead2">Title</p><A Name="pg3"><span class="pageNum">3</span></A></div></td></tr>
<tr><TD><div class="Stext2"><A Name="gr1"></A> Begins here <A Name="pg4"><span class="pageNum">4</span></A> and ends<span><a href="#fn1" class="Sfootnumber">1</a></span>.
</div></td></tr><tr><TD><div class="Stext2"><A Name="gr2"></A>Next.</div></td></tr>
<tr><td class="Sfootnote"><a name="fn1"></a>1.</td><td class="Sfootnote">A note.</td></tr></table>"""


def rows(doc, kind, author):
    return {r["id"]: r for r in b.assemble(b.parse_blocks(doc), kind, author, b.contents(doc), front=False)}


class Attribution(unittest.TestCase):
    def test_front_and_back_matter_is_not_the_author(self):
        r = rows(NEW, "sacred-writings", b.BAHA)
        self.assertEqual([r[i]["author"] for i in "246"], [b.EDITORIAL, b.BAHA, b.EDITORIAL])
        self.assertEqual(r["4"]["text"], "Words of Shine.")
        self.assertEqual(r["4"]["section"], "Chapter One")

    def test_each_prayer_keeps_its_own_author(self):
        r = rows(PRAYERS, "prayers", None)
        self.assertEqual([r[i]["author"] for i in "124"], [b.AB, b.AB, b.BAB])
        self.assertEqual(r["1"]["unit"], r["2"]["unit"])
        self.assertNotEqual(r["1"]["unit"], r["4"]["unit"])

    def test_letters_on_behalf_are_distinguished(self):
        r = rows(COMP, "compilation", None)["2"]
        self.assertEqual((r["author"], r["citation"]), (b.SE_BEHALF, "(12 November 1930) [29]"))
        self.assertEqual(b.voice_of("From Letters Written by and on Behalf of Shoghi Effendi"), b.SE_EITHER)

    def test_book_title_is_not_mistaken_for_its_author(self):
        self.assertEqual(b.author_from("(“The World Order of Bahá’u’lláh”, p. 5)", None), b.SE)
        self.assertEqual(b.author_from("(The Kitáb-i-Aqdas, par. 51) [17]", None), b.BAHA)
        self.assertIsNone(b.author_from("(quoted in “The Advent of Divine Justice”, p. 6)", None))
        self.assertEqual(b.author_from("(Bahá’u’lláh, cited in “The Advent of Divine Justice”)", None), b.BAHA)

    def test_cited_in_does_not_credit_the_citing_author(self):
        c = "(Cited in a letter dated 5 March 1922 written by Shoghi Effendi to the friends) [9]"
        self.assertEqual(b.author_from(c, b.AB), b.AB)
        self.assertIsNone(b.author_from(c, None))

    def test_sentences_are_not_taken_for_headings(self):
        for s in ("“42: And among the teachings and words of Bahá’u’lláh is…”", "These are the words of Bahá’u’lláh.",
                  "And among the words of Bahá’u’lláh is this"):
            self.assertIsNone(b.voice_of(s), s)
        self.assertEqual(b.author_from("(“Selections from the Writings of ‘Abdu’l-Bahá”, Sec. 98)", b.BAHA), b.AB)

    def test_guardians_postscript_is_separated_from_the_secretary(self):
        texts = ["Shoghi Effendi asks me to write.", "[From the Guardian:]", "Dear co-worker:", "I was glad.",
                 "Your true brother, Shoghi", "A later letter."]
        r = [dict(text=t, author=b.SE_EITHER, section="Letter", unit=1) for t in texts]
        b.refine("aro", r)
        self.assertEqual([x["author"] for x in r],
                         [b.SE_EITHER, b.SE_EITHER, b.SE, b.SE, b.SE, b.SE_EITHER])
        texts = ["[From the Guardian:]", "I pray for you.", "January 6, 1930", "Miss Root is in Tehran."]
        r = [dict(text=t, author=b.SE_EITHER, section="Letter", unit=1) for t in texts]
        b.refine("dnd", r)
        self.assertEqual([x["author"] for x in r], [b.SE_EITHER, b.SE, b.SE_EITHER, b.SE_EITHER])

    def test_mixed_book_does_not_carry_an_author_into_the_next_part(self):
        p1, p2 = "Part I: The Epoch", "PART II: Letters of Shoghi Effendi and Communications"
        rows = [(p1 + " › 1: Miss X", "She sailed.", b.EDITORIAL), (p1 + " › [Tablet of 1901]", "O thou!", b.AB),
                (p2 + " › 10: Letters", "She wrote:", b.EDITORIAL), (p2 + " › 10: Letters", "My dear sister in God,", b.SE_EITHER),
                (p2 + " › [Letter of 1927]", "(in the Guardian’s handwriting)", b.SE_EITHER),
                (p2 + " › [Letter of 1927]", "I pray for you.", b.SE), (p2 + " › [Letter of 1927]", "Love, Shoghi", b.SE),
                (p2 + " › [Letter of 1927]", "He (the Guardian) was glad.", b.SE_EITHER),
                ("To National Spiritual Assemblies › 15: Message", "Dearly-loved Friends,", b.UHJ)]
        r = [dict(text=t, author=b.AB, section=s, unit=1) for s, t, _ in rows]
        b.refine("jwta", r)
        self.assertEqual([x["author"] for x in r], [w for _, _, w in rows])

    def test_dawn_breakers_front_matter_is_not_nabils(self):
        want = [("A. THE QÁJÁR SOVEREIGNS", "In theory the king…", b.EDITORIAL),
                ("BAHÁ’U’LLÁH’S TRIBUTE TO THE BÁB", "Though young…", b.BAHA),
                ("KEY › [Introductory Note]", "It is my intention…", "Nabíl-i-A‘ẓam"),
                ("THE DAWN-BREAKERS › CHAPTER I", "[Illustration: A TOWN]", b.EDITORIAL),
                ("THE DAWN-BREAKERS › CHAPTER I", "[Illustration: A TOWN] he wrote.", "Nabíl-i-A‘ẓam")]
        r = [dict(id="db-1.gr%d" % i, text=t, author="Nabíl-i-A‘ẓam", section=s, unit=1) for i, (s, t, _) in enumerate(want)]
        r.append(dict(id="db-2.gr1", text="Chapter I", author="Nabíl-i-A‘ẓam", section="TABLE OF PRINCIPAL CONTENTS", unit=1))
        b.refine("db", r)
        self.assertEqual([x["author"] for x in r], [w for _, _, w in want])
        self.assertEqual(r[-1]["text"], "he wrote.")

    def test_letters_on_behalf_and_enclosures_are_not_credited_to_the_house(self):
        head, sec, house = "The Universal House of Justice", "Department of the Secretariat", "[signed: The Universal House of Justice]"
        behalf = "On behalf of the Universal House of Justice"

        def who(*texts):
            r = [dict(text=t, author=b.UHJ) for t in texts]
            b.message_authors(r)
            return [x["author"] for x in r]
        self.assertEqual(who(head, sec, "3 May 1982", "To an individual", "We are asked to say…", sec, "From a Tablet", "O friend!"),
                         [behalf] * 6 + [b.ENCLOSURE] * 2)
        self.assertEqual(who(head, "3 May 1982", "To all", "Dear friends,", "We rejoice.", house, "Annex"),
                         [b.UHJ] * 6 + [b.ENCLOSURE])
        self.assertEqual(who(head, "3 May 1982", "To all", "Dear friends,", "We rejoice.", house, "On the Occasion",
                             "A Tribute by the Universal House of Justice", "With joy we gather."), [b.UHJ] * 9)

    def test_secretariat_letter_at_the_front_of_a_book(self):
        r = [dict(text=t, author=w, section=s) for t, w, s in (
            ("Department of the Secretariat", b.UHJ, "Letter"), ("Dear Friends,", b.UHJ, "Letter"),
            ("A Statement", b.UHJ, "Statement"), ("A note", b.EDITORIAL, "Letter"))]
        b.covering_letters(r)
        self.assertEqual([x["author"] for x in r], [b.UHJ_BEHALF, b.UHJ_BEHALF, b.UHJ, b.EDITORIAL])

    def test_paragraphs_sharing_an_anchor_get_unique_ids(self):
        r = [{"id": "7"}, {"id": "7"}, {"id": "8"}, {"id": "7"}]
        b.unique_ids(r)
        self.assertEqual([x["id"] for x in r], ["7", "7~2", "8", "7~3"])

    def test_old_site_pages(self):
        r = {x["id"]: x for x in b.parse_blocks(OLD, True, "3") if x["id"]}
        self.assertEqual((r["gr1"]["page"], r["gr1"]["text"]), ("3", "Begins here and ends."))
        self.assertEqual(r["gr2"]["page"], "4")
        self.assertEqual(r["fn1"]["text"], "A note.")


class Cli(unittest.TestCase):
    def test_search_verify_and_empty_state(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "scripts").mkdir()  # a copy of the script with no bundled texts beside it
            script = shutil.copy(str(ROOT / "scripts/bahai.py"), str(Path(d) / "scripts"))
            env = {"BAHAI_LIBRARY_HOME": d, "PATH": "/usr/bin:/bin"}

            def run(*a):
                return subprocess.run([sys.executable, script, *a],
                                      env=env, capture_output=True, encoding="utf-8")
            r = run("search", "justice")
            self.assertEqual(r.returncode, 1)
            self.assertIn("sync core", r.stderr)
            old, b.HOME = b.HOME, Path(d)
            try:
                db = b.connect()
                b.build_new(db, dict(slug="sample", coll="core", kind="sacred-writings", author=b.BAHA,
                                     url="https://www.bahai.org/x", version="1"), NEW)
                db.close()
            finally:
                b.HOME = old
            self.assertIn("https://www.bahai.org/r/4", run("search", "words shine").stdout)
            self.assertEqual(run("verify", "4", "Words of … Shine").returncode, 0)
            self.assertEqual(run("verify", "4", "Words of light").returncode, 1)
            self.assertIn("No passages found", run("search", "zebra").stdout)

            # bundle, then start again in an empty folder using only the bundle
            self.assertEqual(run("bundle").returncode, 1)  # refuses an incomplete bundle
            self.assertEqual(run("bundle", "--partial").returncode, 0)
            env["BAHAI_LIBRARY_HOME"] = str(Path(d) / "fresh")
            first, second = run("search", "words shine"), run("search", "words shine")
            self.assertIn("https://www.bahai.org/r/4", first.stdout)
            self.assertIn("first use only", first.stderr)
            self.assertEqual((second.stderr, second.stdout), ("", first.stdout))


class CalendarDates(unittest.TestCase):
    """The published table, checked against the rules in the House of Justice's message of 10 July 2014."""

    def setUp(self):
        self.c = b.Calendar()
        self.d = b.datetime.date.fromisoformat

    def test_table_is_complete_and_consistent(self):
        ys = self.c.years
        self.assertEqual(list(ys), list(range(172, 222)))
        for y, (new, birth, extra) in ys.items():
            self.assertIn((new.month, new.day), [(3, 20), (3, 21)])
            self.assertIn(extra, (4, 5))
            self.assertIn((birth - new).days // 19 + 1, (11, 12, 13))  # Mashíyyat, ‘Ilm or Qudrat
            if y < 221:
                self.assertEqual(ys[y + 1][0], new + b.DAY * self.c.length(y))

    def test_every_day_converts_there_and_back(self):
        for y in (172, 174, 183, 221):
            d = self.c.years[y][0]
            for n in range(self.c.length(y)):
                yy, m, k = self.c.badi(d + b.DAY * n)
                back = self.c.day(y, m, k) if m else self.c.years[y][0] + b.DAY * (341 + k)
                self.assertEqual((yy, back), (y, d + b.DAY * n))

    def test_known_dates(self):
        # from the message of 10 July 2014: the Twin Birthdays of 172 B.E. fall on 10 and 11 Qudrat
        self.assertEqual(self.c.badi(self.c.years[172][1]), (172, 13, 10))
        got = {e[2]: e[0] for e in self.c.events(183)}
        for name, day in (("Holy Day: First Day of Riḍván", "2026-04-21"), ("Holy Day: Twelfth Day of Riḍván", "2026-05-02"),
                          ("Holy Day: Declaration of the Báb", "2026-05-24"), ("Holy Day: Ascension of Bahá’u’lláh", "2026-05-29"),
                          ("Holy Day: Martyrdom of the Báb", "2026-07-10"), ("Holy Day: Birth of Bahá’u’lláh", "2026-11-11"),
                          ("Holy Day: Day of the Covenant", "2026-11-26"), ("Holy Day: Ascension of ‘Abdu’l-Bahá", "2026-11-28"),
                          ("Nineteen Day Feast of Sharaf (Honour)", "2026-12-31"), ("The Fast", "2027-03-02"),
                          ("Ayyám-i-Há (Intercalary Days)", "2027-02-26")):
            self.assertEqual(got[name], self.d(day), name)

    def test_outside_the_published_years(self):
        for day in ("2015-03-20", "2065-03-20"):
            with self.assertRaises(SystemExit):
                self.c.badi(self.d(day))

    def test_calendar_file_lines_fit_the_format(self):
        text = b.ics(self.c.events(184), self.c.source)
        self.assertEqual(text.count("BEGIN:VEVENT"), text.count("END:VEVENT"))
        self.assertTrue(all(len(x.encode()) <= 75 for x in text.split("\r\n")))


class Checker(unittest.TestCase):
    TEXT = "9.2 O Son of Spring! Noble have I grown thee, yet thou hast hidden thyself; rise, and blossom. Go now."

    def best(self, quote):
        q, t = b.tokens(quote), b.tokens(self.TEXT)
        score, x, y = b.best_window(q, t)[:3]
        return score, self.TEXT[t[x][1]:t[y - 1][2]] if y else ""

    def test_modernized_wording_is_recognized(self):
        score, where = self.best("Noble have I grown you, yet you have hidden yourself")
        self.assertEqual((score, where), (1, "Noble have I grown thee, yet thou hast hidden thyself"))

    def test_unrelated_wording_is_not(self):
        self.assertLess(self.best("Be the change you wish to see in the world")[0], 0.4)

    def test_differences_and_sentence(self):
        q, t = "noble have they grown thee", "Noble have I grown thee"
        self.assertEqual(b.differences(q, b.tokens(q), t, b.tokens(t)), ["has “they” where the text has “I”"])
        at = self.TEXT.index("rise")
        self.assertTrue(b.sentence(self.TEXT, at, at + 4).startswith("Noble have I"))

    def test_paragraph_numbers_are_dropped_but_dates_are_kept(self):
        self.assertEqual([b.unnumbered(x) for x in ("9.2 O Son", "12. “He said", "19 April 1912", "3 days later")],
                         ["O Son", "“He said", "19 April 1912", "3 days later"])


class Query(unittest.TestCase):
    def test_sentences_topics_and_exact_words(self):
        groups, added = b.parse_query("how do I forgive someone")
        self.assertEqual((groups[0][0], len(groups)), ("forgive", 1))
        self.assertIn("pardon", added["forgive"])
        self.assertEqual(b.parse_query('"grief"'), ([["grief"]], {}))
        self.assertEqual(b.parse_query("climate change")[0][0][0], "climate change")
        self.assertEqual(b.parse_query("to be")[0], [["to"], ["be"]])


class ShortQuotations(unittest.TestCase):
    def test_sentences_are_whole(self):
        self.assertEqual(b.sentences("12. O Son of Dawn! Rise. He said: “Be kind.” Then go; be glad."),
                         ["O Son of Dawn!", "Rise.", "He said: “Be kind.”", "Then go; be glad."])

    def test_headings_of_talks_are_not_the_speaker(self):
        texts = ["12 April 1912", "Talk at Studio Hall 1219 Connecticut Avenue, Washington, D.C.", "Notes by A. Writer",
                 "From Stenographic Notes", "Talk to him with love and he will listen to you, for kindness opens hearts."]
        r = [{"text": t, "author": b.AB} for t in texts]
        b.talk_headings("promulgation-universal-peace", r)
        self.assertEqual([x["author"] for x in r], [b.EDITORIAL] * 4 + [b.AB])


class Originals(unittest.TestCase):
    def setUp(self):
        if not b.ORIGINALS.exists():
            self.skipTest("originals not built")
        self.found, self.where = b.originals()

    def test_pairs_by_printed_number(self):
        x = self.found[self.where["590841570"]]  # Hidden Words, Arabic no. 5
        self.assertTrue(x["sure"])
        self.assertIn(b.letters("احببنی لأحبّک"), b.letters(x["text"][1][1]))

    def test_spelling_of_letters_is_forgiven_and_words_are_not(self):
        self.assertEqual(b.letters("همه بار يك داريد"), b.letters("همه بار یک دارید"))
        self.assertEqual(b.letters("حقّ"), b.letters("حق"))
        self.assertNotEqual(b.letters("لن احبّک"), b.letters("احبّک"))

    def test_every_pair_names_known_passages_once(self):
        ids = [i for x in self.found for i in x["en"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreater(sum(len(x["en"]) for x in self.found if x["sure"]) / len(ids), .85)


class WithLibrary(unittest.TestCase):
    """Runs against the included texts, indexed in a folder of its own."""
    @classmethod
    def setUpClass(cls):
        cls.home = tempfile.mkdtemp()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.home)

    def run_it(self, *args):
        env = dict(os.environ, BAHAI_LIBRARY_HOME=self.home, PYTHONIOENCODING="utf-8")
        r = subprocess.run([sys.executable, "-B", str(Path(b.__file__).resolve())] + list(args), env=env, cwd=self.home,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return r.stdout.decode("utf-8")

    def test_a_shared_ending_is_not_the_same_prayer(self):
        self.assertIn("not included", self.run_it("original", "568903061+"))

    def test_a_prayer_is_found_in_the_book_it_comes_from(self):
        out = self.run_it("original", "726904719+")
        self.assertIn("اشهد یا الهی بأنّک خلقتنی لعرفانک", out)
        self.assertNotIn("not certain", out)

    def test_persian_quotations_are_checked(self):
        self.assertIn("VERBATIM", self.run_it("verify", "867043958", "همه بار یک دارید"))
        self.assertIn("NOT VERBATIM", self.run_it("verify", "867043958", "همه بار دو دارید"))
        self.assertIn("Not found", self.run_it("check", "بنی آدم اعضای یکدیگرند"))

    def test_letters_are_filed_under_their_own_number(self):
        out = self.run_it("sections", "selections-writings-abdul-baha")
        for n in ("No. 19", "No. 20", "No. 226", "No. 227"):
            self.assertIn(n, out)

    def test_handout_prints_both_languages_and_marks_notes(self):
        out = self.run_it("handout", "a.md", "--title", "T", "--original", "867043958", "~ A note.")
        page = (Path(self.home) / "a.md").read_text(encoding="utf-8")
        self.assertIn("Saved 1 passages", out)
        for words in ("همه بار یک دارید", "Ye are the fruits of one tree", "A note."):
            self.assertIn(words, page)


class SunTimes(unittest.TestCase):
    """Reference values: U.S. Naval Observatory, aa.usno.navy.mil."""

    def at(self, lat, lon, zone, day):
        try:
            p = b.Place(lat, lon, zone)
        except SystemExit:
            self.skipTest("no time zone data on this computer")
        return [b.clock(t) for t in p.sun(datetime.date.fromisoformat(day))]

    def test_sunrise_and_sunset(self):
        self.assertEqual(self.at(40.71, -74.01, "America/New_York", "2027-03-02")[::2], ["6:29 am", "5:48 pm"])
        self.assertEqual(self.at(51.51, -0.13, "Europe/London", "2027-03-02")[0], "6:44 am")

    def test_date_line_and_polar_night(self):
        self.assertTrue(self.at(-13.83, -171.77, "Pacific/Apia", "2027-01-01")[0].startswith("6:0"))
        self.assertEqual(self.at(69.65, 18.96, "Europe/Oslo", "2026-12-21")[::2], ["none", "none"])


class Bundle(unittest.TestCase):
    def test_files_are_small_enough_for_a_plugin_directory(self):
        self.assertTrue(b.parts())
        for p in b.DATA.iterdir():
            self.assertLess(p.stat().st_size, 5 * 1024 * 1024, p.name)


class Manifest(unittest.TestCase):
    def test_descriptions_fit_where_they_are_shown(self):
        folder = b.DATA.parent / ".claude-plugin"
        plugin = json.loads((folder / "plugin.json").read_text(encoding="utf-8"))
        self.assertLessEqual(len(plugin["description"]), 500)  # claude.ai refuses more
        if (folder / "marketplace.json").exists():
            entry = json.loads((folder / "marketplace.json").read_text(encoding="utf-8"))["plugins"][0]
            self.assertLessEqual(len(entry["description"]), 350)  # also the About line on GitHub


class TopicGuide(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.topics = json.loads(b.GUIDE.read_text(encoding="utf-8"))["topics"]
        cls.texts = {}
        items = b.bundled()
        next(items)
        for item in items:
            for r in item["rows"]:
                r = dict(zip(b.ROW_KEYS, r))
                cls.texts.setdefault(r["id"], r)

    def test_every_passage_exists_and_has_a_confirmed_author(self):
        self.assertEqual(len({t["name"] for t in self.topics}), len(self.topics))
        for t in self.topics:
            for p in t["passages"]:
                r = self.texts.get(p["id"])
                self.assertIsNotNone(r, (t["name"], p["id"]))
                self.assertNotIn(r["author"], (None, b.EDITORIAL, b.ENCLOSURE, b.SEE_HEADING), (t["name"], p["id"]))
                if "at" in p:
                    self.assertTrue(b.from_phrase(r["text"], p["at"]), (t["name"], p["id"]))

    def test_questions_reach_the_right_topic(self):
        for q, name in (("my father died last week", "Grief and loss"), ("I can’t forgive my sister", "Forgiving others"),
                        ("how do I stop worrying", "Fear and anxiety"), ("lost my job", "Work"),
                        ("what about climate change", "Environment"), ("raising our kids", "Raising children")):
            self.assertEqual(b.match_topics(q)[0]["name"], name, q)
        self.assertEqual(b.match_topics("birthday cake"), [])

    def test_danger_comes_first(self):
        for q, name in (("marriage is hard and my husband hits me", "Abuse and violence at home"),
                        ("so tired and sad, I don’t want to live", "Suicide"), ("I want to end my life", "Suicide")):
            t = b.match_topics(q)[0]
            self.assertEqual(t["name"], name, q)
            self.assertIn("crisis line", t["care"])


if __name__ == "__main__":
    unittest.main()
