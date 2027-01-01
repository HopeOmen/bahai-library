# bahai-library

A Claude Code plugin for searching, studying and quoting the Bahá'í Writings accurately. Every quotation is copied from the source text and linked to it.

This is an independent project. It is not produced or endorsed by the Bahá'í International Community.

## Skills

| Skill | Example |
|---|---|
| `/bahai-library:search` | `/bahai-library:search consultation, by 'Abdu'l-Bahá` |
| `/bahai-library:study` | `/bahai-library:study devotional program on unity, 30 minutes` |
| `/bahai-library:prayer` | `/bahai-library:prayer healing, short` |
| `bahai-writings` | Used automatically for questions about the Bahá'í Faith |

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

The texts ship in `data/texts.jsonl.gz`. To fetch newer versions or new messages from the official site:

```bash
python3 scripts/bahai.py sync core messages
```

The search index is kept in `~/.bahai-library`, and is rebuilt if you delete it. Set `BAHAI_LIBRARY_HOME` to keep it somewhere else.

To update the texts that ship with the plugin, run `sync core messages`, then `python3 scripts/bahai.py bundle`, and raise the version in `plugin.json`.

## Limits

- English only. The "Other Bahá'í Literature" section is not included.
- Authors are worked out from headings and citations. Where those are unclear, the passage is marked as unresolved rather than guessed.
- Many letters in the older collections were written by a secretary for Shoghi Effendi. They are labeled "By or on behalf of Shoghi Effendi" unless the source marks the words as his own.
- The older site says it will be replaced, so its links may stop working one day.

## Copyright and license

The software is under the [MIT License](LICENSE). That license does not cover the texts.

The texts in `data/` are **Copyright © Bahá'í International Community**. See [data/NOTICE.md](data/NOTICE.md) for their sources and terms. Anyone who shares this plugin must keep that notice with it, and must not use the texts commercially without permission.

## Tests

```bash
python3 -m unittest discover tests
```
