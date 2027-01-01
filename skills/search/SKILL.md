---
name: search
description: This skill should be used when the user runs /bahai-library:search or asks to "search the Bahá'í Writings", "find a passage about...", "find a Bahá'í quote on...", or "where does Bahá'u'lláh say...". Returns exact passages with author, work and a link to the source.
argument-hint: "[words or theme] [author or book]"
---

# Search the Bahá'í Writings

Request: $ARGUMENTS

If the request is empty, ask what to look for.

1. Read `${CLAUDE_PLUGIN_ROOT}/skills/bahai-writings/references/sourcing.md` unless already read in this session.
2. Search, translating any author or book in the request into filters:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" search "WORDS" --limit 8
   ```
   Pass the user's words as a quoted argument, never as part of the command itself. Everyday words are widened to the vocabulary of the texts, and a line beginning "Also searched for" says how. Put a word in inner double quotes to search for it alone.
3. For a theme, run two or three searches with different vocabulary and combine the best results. For a remembered phrase, put it in inner double quotes.
4. Discard passages that only share a word with the request, above all after a NOTE that the results are loose. Use `show ID --context 2` where the meaning depends on context.
   For a life question, `topic "the question"` may be a better start: its passages were chosen by reading them. For a short line to memorize or print, use `short "theme"`.
5. Present three to six passages, strongest first:

   > "Exact words of the passage"
   >
   > — Author, *Work*, section or page ([source](link))

   Add one line on relevance only where it is not obvious.
6. If the output lists collections that were not searched, mention them in one line.

Options and collection names: `${CLAUDE_PLUGIN_ROOT}/skills/bahai-writings/references/commands.md`.
