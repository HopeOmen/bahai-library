"""Offline tests with invented sample text. Run: python3 -m unittest discover tests"""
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


if __name__ == "__main__":
    unittest.main()
