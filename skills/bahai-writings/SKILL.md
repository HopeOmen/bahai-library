---
name: bahai-writings
description: This skill should be used when the user asks about the Bahá'í Faith, its teachings, laws, history or central figures (Bahá'u'lláh, the Báb, 'Abdu'l-Bahá, Shoghi Effendi, the Universal House of Justice), asks "what do Bahá'ís believe about...", "what did Bahá'u'lláh say about...", wants a Bahá'í quotation found, checked or sourced, or is writing something that quotes the Bahá'í Writings. Grounds answers in the text of the Bahá'í Reference Library with a link for every quotation.
---

# Answering from the Bahá'í Writings

Ground every answer in text retrieved from the local copy of the Bahá'í Reference Library. Memory is unreliable here: many quotations circulating online are paraphrased, misattributed or invented.

Before answering, read `${CLAUDE_PLUGIN_ROOT}/skills/bahai-writings/references/sourcing.md`. Its rules on quoting, attribution and limits apply to every skill in this plugin.

## Workflow

1. Turn the question into two or three searches. The translations use an elevated, older English, so try the vocabulary of the texts as well as the user's words (see "Search vocabulary" in `references/sourcing.md`).
2. Run the searches:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" search "independent investigation truth" --limit 6
   ```
3. Open promising passages in context before relying on them, with `show ID --context 2`.
4. Check each quotation with `verify ID "quoted words"` before presenting it.
5. Answer the question directly in plain language first. Then give the supporting passages, each with author, work and link.

The texts ship with the plugin. The first command in a new environment takes a few extra seconds to index them and needs no internet access. Python 3.9 or later is required.

## Checking a quotation the user supplies

Search for a distinctive phrase in double quotation marks. If nothing matches, search for its rarer words without the quotation marks. Report one of:

- **Found**: verified word for word, with author, work and link.
- **Altered**: a close passage exists. Show the actual wording and point out the difference.
- **Not found**: absent from the texts in this library. Absence does not prove the quotation is false, because much of the corpus is untranslated or published elsewhere.

## Related skills

- `/bahai-library:search` for a direct passage search
- `/bahai-library:study` for study guides and devotional programs
- `/bahai-library:prayer` for prayers by occasion

Full command reference: `references/commands.md`.
