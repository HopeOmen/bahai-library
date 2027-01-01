# bahai-library

Ask Claude about the Bahá'í Writings and get the exact words, with the author and a link to the source. It also checks quotations, finds prayers, gives Feast and Fast times for your town, and prepares lessons, talks and programs to print.

Every quotation is copied from the included texts, not written from memory.

For 18 works, such as the Hidden Words and the Kitáb-i-Aqdas, it can also show the original Persian or Arabic alongside the English translation:

| English translation | Arabic original |
|---|---|
| O Son of Being! Love Me, that I may love thee. If thou lovest Me not, My love can in no wise reach thee. Know this, O servant. | <div dir="rtl">یا ابن الوجود<br>احببنی لأحبّک ان لم تحبّنی لن احبّک ابداً فاعرف یا عبد</div> |

Bahá'u'lláh, *The Hidden Words*, Arabic no. 5. Sources: [English](https://www.bahai.org/r/590841570), [Arabic](https://www.bahai.org/r/385876488). Copyright © Bahá'í International Community.

This is an independent project. It is not produced or endorsed by the Bahá'í International Community.

## Skills

| Skill | Example |
|---|---|
| `/bahai-library:search` | `/bahai-library:search consultation, by 'Abdu'l-Bahá` |
| `/bahai-library:topic` | `/bahai-library:topic I can't forgive my brother` |
| `/bahai-library:study` | `/bahai-library:study devotional program on unity, 30 minutes` |
| `/bahai-library:prayer` | `/bahai-library:prayer healing, short` |
| `/bahai-library:check` | `/bahai-library:check So powerful is the light of unity...` |
| `/bahai-library:calendar` | `/bahai-library:calendar sunrise and sunset for the Fast in London` |
| `/bahai-library:childrens-class` | `/bahai-library:childrens-class kindness, ages 6 to 8, 45 minutes` |
| `/bahai-library:talk` | `/bahai-library:talk unity of religion, 10 minutes, interfaith group` |
| `/bahai-library:original` | `/bahai-library:original Short Obligatory Prayer` |
| `bahai-writings` | Used automatically for questions about the Bahá'í Faith |

What it can do:

- **Start from a life question.** Chosen passages for 65 subjects, such as grief, marriage, money and raising children.
- **Search by everyday words.** "Burnout" or "parenting" also looks for the words the texts use for the same thing.
- **Check a quotation.** It says whether the words are genuine, altered or not found, and shows what was changed.
- **Give Bahá'í dates.** Feasts, Holy Days, Ayyám-i-Há and the Fast up to 2065, with a file for your phone's calendar. It works out sunrise and sunset where you live, and prints a timetable for the Fast.
- **Prepare classes and talks.** A lesson or talk outline with a prayer, exact quotations and your own notes, ready to print.
- **Read the original.** See the Persian or Arabic of 18 works alongside the English translation, on screen or on a printed page. It also finds the published English of Persian or Arabic words.
- **Make printable programs.** Prayers and readings are copied straight from the library, with authors and sources.
- **Look for new messages.** It lists new messages of the Universal House of Justice on bahai.org.

## Install

In Claude Code, run these two commands:

```
/plugin marketplace add HopeOmen/bahai-library
/plugin install bahai-library@bahai-library
```

To try a downloaded copy for one session instead:

```bash
claude --plugin-dir /path/to/bahai-library
```

It needs Python 3.9 or later and no other packages. The texts are included, so it works without internet access. The first search takes a few extra seconds to index them.

## Sources

- **[Bahá'í Reference Library](https://www.bahai.org/library/)**: 70 books, prayer books and compilations, plus the individual messages of the Universal House of Justice.
- **[The older Reference Library](https://reference.bahai.org/en/)**: 19 works that the new site does not offer for download, such as *Messages to the Bahá'í World* and *Tablets of 'Abdu'l-Bahá*.
- **[The Persian and Arabic library](https://www.bahai.org/fa/library/)**: the originals of 18 works, such as the Hidden Words, the Kitáb-i-Aqdas, the Kitáb-i-Íqán, and Prayers and Meditations.
- **[The Bahá'í calendar on bahai.org](https://www.bahai.org/action/devotional-life/calendar)**: the published dates for 172 to 221 B.E.

The texts ship in the `data` folder. To see whether the official site has anything newer, and to download it:

```bash
python3 scripts/bahai.py news --get
```

The search index is kept in `~/.bahai-library`, and is rebuilt if you delete it. Set `BAHAI_LIBRARY_HOME` to keep it somewhere else.

To update the texts that ship with the plugin, run `news --get`, then `python3 scripts/bahai.py bundle`, and raise the version in `plugin.json`. `python3 scripts/originals.py` rebuilds the originals.

## Privacy

The plugin collects nothing and sends nothing about you to anyone.

- Searches run on the computer where Claude runs the plugin. They do not go to a website.
- It connects to the internet only for `news`, `sync` and `originals.py`, which download public pages from bahai.org and reference.bahai.org.
- It keeps its search index, and a place if you ask it to remember one, in `~/.bahai-library`. Delete that folder to remove both.

What you type to Claude is covered by [Anthropic's privacy policy](https://www.anthropic.com/legal/privacy).

## Help

Report a mistake or ask a question on the [issues page](https://github.com/HopeOmen/bahai-library/issues). Corrections to author labels, topic choices and Persian or Arabic matches are especially welcome.

- **"No texts available"**: the `data` folder is missing. Install the plugin again.
- **Something looks wrong after an update**: delete `~/.bahai-library` and search again. The index is rebuilt.

## Limits

- The "Other Bahá'í Literature" section is not included. Persian and Arabic are included for 18 works only, and most prayers for children have no original here.
- The originals were matched with the English automatically. A match that is not certain is marked.
- The passages in the topic guide were chosen for this plugin. The choice has no official standing.
- Authors are worked out from headings and citations. Where those are unclear, the passage is marked as unresolved rather than guessed.
- Many letters in the older collections were written by a secretary for Shoghi Effendi. They are labeled "By or on behalf of Shoghi Effendi" unless the source marks the words as his own.
- A quotation that is "not found" may still be genuine. Many texts are untranslated or published elsewhere.
- Sunrise and sunset are calculated, and can differ by a minute or so from published tables. Hills and height above sea level are not taken into account.
- The older site says it will be replaced, so its links may stop working one day.

## Copyright and license

The software is under the [MIT License](LICENSE). That license does not cover the texts.

The texts in `data/` are **Copyright © Bahá'í International Community**. See [data/NOTICE.md](data/NOTICE.md) for their sources and terms. Anyone who shares this plugin must keep that notice with it, and must not use the texts commercially without permission.

## Changes

**0.4.4**

- Shorter description, to fit the 500 characters that claude.ai allows.

**0.4.3**

- The description now mentions the Persian and Arabic originals, with an example.
- When asked for an original, Claude shows it together with the English.

**0.4.2**

- Clearer description.

**0.4.1**

- New icon: a woven nine-pointed star.

**0.4.0**

- New: topic guide, local sunrise and sunset times with a Fast timetable, children's classes, talks, short quotations to memorize, Persian and Arabic originals, and a check for new messages.
- Handouts can include part of a passage, your own notes, and the original above the English.
- Corrected authors: 594 passages in five books. Most were dates, places and talk titles credited to 'Abdu'l-Bahá in *The Promulgation of Universal Peace* and *Paris Talks*. Seven passages by 'Abdu'l-Bahá in *Bahá'í Education* were credited to Shoghi Effendi.
- Corrected numbers: letters 20 and 227 in *Selections from the Writings of 'Abdu'l-Bahá* were shown under 19 and 226, and part of talk 10 in *Twelve Table Talks* was shown under 13. No wording was affected.

**0.3.0**

- New: quotation checker, Bahá'í calendar and printable handouts.
- Search understands everyday words and whole questions, and says when results are loose.
- Corrected authors: letters written by the Secretariat are now labeled "On behalf of the Universal House of Justice", and papers enclosed with a message are no longer credited to the House of Justice. This affects about 3,800 passages.

## Tests

```bash
python3 -m unittest discover tests
```
