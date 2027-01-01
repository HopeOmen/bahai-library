---
name: original
description: This skill should be used when the user runs /bahai-library:original or asks for the "Persian original", "Arabic original", "this prayer in Arabic", "the Hidden Words in Persian", "what does it say in the original", a "bilingual handout", or quotes the Bahá'í Writings in Persian or Arabic script and wants the source or the English translation. Finds the official original text of an English passage, and the published English of Persian or Arabic words.
argument-hint: "[passage, prayer, or words in Persian or Arabic]"
---

# The Persian and Arabic originals

Request: $ARGUMENTS

Read `${CLAUDE_PLUGIN_ROOT}/skills/bahai-writings/references/sourcing.md` unless already read in this session.

| Need | Command, after `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py"` |
|---|---|
| The original of an English passage | find its id with `search` or `check`, then `original ID` |
| The original of a whole prayer or extract | `original ID+` |
| The published English of Persian or Arabic words | `original "همه بار یک دارید"` |
| Check a quotation in Persian or Arabic | `verify ID "متن"`, or `check "متن"` when the source is unknown |
| Which books have their original here | `original` |
| A page with both languages | add `--original` to `handout` |

## Rules

1. Copy the original text exactly as printed by the script. Never write Persian or Arabic scripture from memory, and never fill a gap.
2. Never present a new translation as if it were published. The English in the library is the authorized one. If the user asks about a word or its shades of meaning, explain it as a language note, in your own name, and say that it is not an authoritative translation.
3. The two languages were matched by printed number, then by length and names. When the output says that the match is not certain, say so and compare the two texts before quoting. Name the lines that correspond and leave out the rest.
4. `original` on a prayer from the prayer book looks for the same words in the book it was taken from. Many prayers, among them most prayers for children, have no original here. Say so and point to https://www.bahai.org/fa/library/. Do not offer a different prayer in its place.
5. Persian and Arabic are both written in Arabic script, and one Tablet may use both. Name the language only when certain of it.
6. Show the English translation and the original together, unless the user asks for one of them only: side by side in a two-column table when the passage is short, one below the other when it is long. Copy the English with `show ID`. Give the source link of both.
7. For reading aloud, a transliteration may be offered as a help. Say that it is unofficial, and use it only for short texts.
