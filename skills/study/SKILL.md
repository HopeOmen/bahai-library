---
name: study
description: This skill should be used when the user runs /bahai-library:study or asks for a "Bahá'í study guide", "deepening materials", a "devotional program", "readings for a devotional gathering", or "readings for a Feast or Holy Day" based on the Bahá'í Writings. For a talk use the talk skill, and for a children's class the childrens-class skill.
argument-hint: "[topic or occasion] [length or audience]"
---

# Study guides and devotional programs

Request: $ARGUMENTS

Decide from the request whether this is a **study guide** (to understand a topic) or a **devotional program** (to read aloud). If the topic is missing, ask for it. Otherwise choose sensible defaults, such as 45 minutes for a mixed adult group, and state them.

Read `${CLAUDE_PLUGIN_ROOT}/skills/bahai-writings/references/sourcing.md` unless already read in this session.

## Gather passages

Start with `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" topic "SUBJECT"`, which has chosen passages for about 65 subjects. Then run `search "WORDS"` several times with varied vocabulary. Use `--author` to draw on different sources and `--kind compilation` to find extracts already gathered on the topic. Read each candidate with `show ID --context 2`, and `verify` every quotation used.

## Study guide

1. **Overview**: two or three sentences on the topic, labeled as a summary.
2. **Passages**: five to eight, ordered so that the ideas build. Begin with scripture, then interpretation by 'Abdu'l-Bahá and Shoghi Effendi, then guidance from the House of Justice.
3. **Questions**: one or two per passage. Begin with what the passage says, then what it means, then how it applies. Avoid questions with an answer already built in.
4. **Unfamiliar words**: short definitions of older English or Persian and Arabic terms.
5. **Further reading**: links to the works used.

## Devotional program

1. An opening prayer, four to six short readings, and a closing prayer, with room for music or silence.
2. Find prayers with `list bahai-prayers "HEADING"` and print them whole with `show ID --unit`. Never shorten a prayer.
3. Vary the authors and keep each reading easy to read aloud.
4. Estimate timing at about 130 words a minute.
5. Put sources in a list at the end, so the program itself reads cleanly.

### For a Nineteen Day Feast

1. Run `calendar` for the date and the name of the month. Each Feast is named after an attribute, such as Mercy or Knowledge, which makes a natural theme. Search for it and for related words.
2. For the devotional part, choose only from the writings of Bahá'u'lláh, the Báb and 'Abdu'l-Bahá. A letter of 11 May 1948 written for Shoghi Effendi says that only these should be read in it (`show lanz-49.gr10`). Keep letters, messages and compilations of guidance for the consultation that follows.
3. `list bahai-prayers "Nineteen Day Feast"` gives a prayer for the occasion.

### For a Holy Day

Run `calendar` for the date and any time of observance. Search `--work days-remembrance` first, then `bahai-prayers`. Tablets of Visitation are under "Tablets of Visitation".

## Printed program or handout

When the result is to be printed, shared or read from, build it with the script. It copies each passage from the library, so no wording can slip:

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" handout "feast.html" --title "Feast of Sulṭán" --subtitle "19 January 2027" "# Opening prayer" 643455944+ "# Readings" 986635113 715034234 "# Closing prayer" 044572770+
```

Arguments in quotation marks that begin with `#` are headings. `ID+` gives the whole prayer or extract, `ID` a single paragraph, and `"ID::exact words"` part of one. Arguments that begin with `~` are notes in your own words, printed in a different style. Use `.html` to print and `.md` to edit. Authors, sources and the copyright notice are added. The command reports the reading time. Read every passage in full before including it, and check that each begins and ends well when read alone.

Do not present any program as an official or required form. Devotional gatherings have no set ritual.

End both formats with: "Copyright © Bahá'í International Community". Offer a printable version.
