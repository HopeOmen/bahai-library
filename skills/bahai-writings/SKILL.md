---
name: bahai-writings
description: This skill should be used when the user asks about the Bahá'í Faith, its teachings, laws, history or central figures (Bahá'u'lláh, the Báb, 'Abdu'l-Bahá, Shoghi Effendi, the Universal House of Justice), asks "what do Bahá'ís believe about...", "what did Bahá'u'lláh say about...", wants a Bahá'í quotation found, checked or sourced, or is writing something that quotes the Bahá'í Writings. Grounds answers in the text of the Bahá'í Reference Library with a link for every quotation.
---

# Answering from the Bahá'í Writings

Ground every answer in text retrieved from the local copy of the Bahá'í Reference Library. Memory is unreliable here: many quotations circulating online are paraphrased, misattributed or invented.

Before answering, read `${CLAUDE_PLUGIN_ROOT}/skills/bahai-writings/references/sourcing.md`. Its rules on quoting, attribution and limits apply to every skill in this plugin.

## Workflow

1. For a life question, such as grief, anger or money, start with `topic "the question"`, which gives chosen passages. For anything else, turn the question into two or three searches. The translations use an elevated, older English, so try the vocabulary of the texts as well as the user's words. Common modern words such as "stress" or "racism" are widened automatically, and the output says how.
2. Run the searches:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" search "independent investigation truth" --limit 6
   ```
   A line starting with NOTE means that the results are loose. Discard what does not fit, and say so if nothing does.
3. Open promising passages in context before relying on them, with `show ID --context 2`.
4. Check each quotation with `verify ID "quoted words"` before presenting it.
5. Answer the question directly in plain language first. Then give the supporting passages, each with author, work and link.

The texts ship with the plugin. The first command in a new environment takes a few extra seconds to index them and needs no internet access. Python 3.9 or later is required.

## Checking a quotation the user supplies

Run `check "the quotation"`. It searches every work, shows the real wording and lists the differences. Follow `/bahai-library:check` when reporting the result.

When the quotation is in Persian or Arabic, `check` and `verify` compare it with the included originals. Follow `/bahai-library:original`.

## The latest messages

To answer "what is the latest message from the Universal House of Justice?", run `news`. It lists the newest messages and says whether bahai.org has any that are not here yet. `news --get` downloads those to this computer.

## Related skills

- `/bahai-library:search` for a direct passage search
- `/bahai-library:topic` for life questions
- `/bahai-library:study` for study guides and devotional programs
- `/bahai-library:prayer` for prayers by occasion
- `/bahai-library:check` to find out whether a quotation is genuine
- `/bahai-library:calendar` for Feasts, Holy Days, the Fast and local sunset times
- `/bahai-library:childrens-class` for lessons with a prayer and a quotation to memorize
- `/bahai-library:talk` for talks and firesides
- `/bahai-library:original` for the Persian and Arabic originals

Full command reference: `references/commands.md`.
