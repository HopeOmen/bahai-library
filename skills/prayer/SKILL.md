---
name: prayer
description: This skill should be used when the user runs /bahai-library:prayer or asks for a "Bahá'í prayer for...", such as healing, children, the departed, marriage, difficulties, morning or evening, or asks for a Bahá'í obligatory prayer. Returns complete prayers with their author and source link.
argument-hint: "[occasion or need] [short or long]"
---

# Find a prayer

Request: $ARGUMENTS

Read `${CLAUDE_PLUGIN_ROOT}/skills/bahai-writings/references/sourcing.md` unless already read in this session. Commands below are run as `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" ...`.

1. If the request is empty, run `sections bahai-prayers` and offer the occasions as a short list.
2. Match the request to a heading and run `list bahai-prayers "HEADING"`. Match the need, not only the word: bereavement is "The Departed", anxiety may be "Aid and Assistance" or "Tests and Difficulties". For children, also run `list bahai-prayers-tablets-children "" --limit 50`; that book has no headings, so the empty heading lists everything.
3. If no heading fits, run `search "WORDS" --kind prayers`, then try `--work prayers-meditations`.
4. Choose one prayer, honoring any length requested. Print it with `show ID --unit`.
5. Present the prayer **complete and unaltered**, keeping its paragraphs, followed by its author and link. Mention one or two alternatives by their opening words and length.
6. To print or share prayers, use `handout "prayers.html" --title "TITLE" ID+ ID+`. The `+` includes the whole prayer, and the text is copied from the library rather than retyped.

Take care with the following:

- Never compose a prayer and present it as a Bahá'í prayer, and never fill a gap from memory.
- Never change pronouns. Some prayers, such as those for the departed, print guidance on this. Show the guidance as printed.
- Obligatory prayers and the Prayer for the Dead come with specific directions. Include the directions exactly as printed and do not add any.
- When someone is grieving, ill or in distress, begin with a brief, warm sentence and keep the rest simple. If there are signs of danger, give crisis resources first.
