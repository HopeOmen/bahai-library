# Command reference

All commands take the form `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" COMMAND`.

| Command | Purpose |
|---|---|
| `search "words"` | Passages containing every word. Put a phrase in inner double quotes to match it exactly: `search '"best beloved"'` |
| `show ID` | One full passage. `--context N` adds paragraphs on each side; `--unit` gives the whole prayer, extract or section |
| `verify ID "quote"` | Confirms a quotation word for word. Ellipses may mark omissions. Exit status 1 means it does not match |
| `check "quote"` | Looks for a quotation in every work. Reports it as found, altered (with the differences) or not found |
| `calendar [DATE or YEAR]` | Bahá'í date, Feasts, Holy Days, Ayyám-i-Há and the Fast, for 172 to 221 B.E. `--ics FILE` saves them for a calendar app |
| `handout FILE --title "T" ID ID+ "# Heading"` | Writes passages to a printable `.html` or an editable `.md` page with authors, sources and copyright notice. `ID+` is the whole prayer or extract. `--subtitle`, `--force` to replace a file |
| `works` | Available works with their slugs |
| `sections SLUG` | Headings in a work, such as the occasions in `bahai-prayers` |
| `list SLUG "heading"` | Each prayer or extract under a heading, with author and length |
| `sync [WHAT]` | Fetch newer versions from the official sites. Rarely needed |

Search options: `--author` (bahaullah, bab, abdul-baha, "shoghi effendi", "house of justice"), `--work SLUG`, `--kind` (sacred-writings, prayers, guardian, house-of-justice, compilation, other), `--any` (match any word), `--limit N`, `--chars N`.

`--author` also returns letters written on that person's behalf. Check the label.

How search works:

- Short common words are ignored, so a question can be searched as it stands.
- Everyday words such as "burnout" or "parenting" are widened to the wording of the texts. The output lists what was added. A word in inner double quotes is searched for alone: `search '"grief"'`.
- Scripture and topical compilations are placed slightly ahead of routine letters, cablegrams and notes. Nothing is left out.
- When no passage covers the whole request, a NOTE says how much of it the results match.

## Collections

All three collections ship with the plugin and are searched together.

| Name | Contents | Time to `sync` |
|---|---|---|
| `core` | 70 books, prayer books and compilations from bahai.org/library | About 1 minute |
| `messages` | More than 500 individual messages of the Universal House of Justice | About 5 minutes, or seconds when little has changed |
| `archive` | 19 works found only on the older site, reference.bahai.org | Not needed: that site appears to be no longer updated |

Run `sync messages` when the user asks for the latest messages, since new ones appear several times a year. It needs internet access to bahai.org.

Slugs of the older-site works, for use with `--work`:

`pb` Proclamation of Bahá'u'lláh · `tab` Tablets of 'Abdu'l-Bahá · `abl` 'Abdu'l-Bahá in London · `fwu` Foundations of World Unity · `bwf` Bahá'í World Faith · `mbw` Messages to the Bahá'í World · `ud` Unfolding Destiny (British Isles) · `mc` Messages to Canada · `dnd` Dawn of a New Day (India) · `he` High Endeavours (Alaska) · `lanz` Letters to Australia and New Zealand · `aro` Arohanui (New Zealand) · `ldg1`, `ldg2` The Light of Divine Guidance (Germany and Austria) · `dg` Directives from the Guardian · `jwta` Japan Will Turn Ablaze · `be` Bahá'í Education · `bk` Bahíyyih Khánum · `db` The Dawn-Breakers

Where both sites carry a work, only the newer edition is included. The search index is kept in `~/.bahai-library` unless `BAHAI_LIBRARY_HOME` is set.
