---
name: study
description: This skill should be used when the user runs /bahai-library:study or asks for a "Bahá'í study guide", "deepening materials", a "devotional program", "readings for a devotional gathering", "readings for a Feast or Holy Day", or a talk outline based on the Bahá'í Writings.
argument-hint: "[topic or occasion] [length or audience]"
---

# Study guides and devotional programs

Request: $ARGUMENTS

Decide from the request whether this is a **study guide** (to understand a topic) or a **devotional program** (to read aloud). If the topic is missing, ask for it. Otherwise choose sensible defaults, such as 45 minutes for a mixed adult group, and state them.

Read `${CLAUDE_PLUGIN_ROOT}/skills/bahai-writings/references/sourcing.md` unless already read in this session.

## Gather passages

Run `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" search "WORDS"` several times with varied vocabulary. Use `--author` to draw on different sources and `--kind compilation` to find extracts already gathered on the topic. Read each candidate with `show ID --context 2`, and `verify` every quotation used.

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

If the occasion is a Holy Day, search `days-remembrance` first. Calendar dates vary from year to year, so do not state a date without a reliable source.

Do not present any program as an official or required form. Devotional gatherings have no set ritual.

End both formats with: "Copyright © Bahá'í International Community". Offer to save the result as a file.
