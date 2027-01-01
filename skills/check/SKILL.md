---
name: check
description: This skill should be used when the user runs /bahai-library:check or asks "is this a real Bahá'í quote?", "did Bahá'u'lláh really say this?", "who said this?", "is this quote accurate?", "where is this quote from?", or wants the Bahá'í quotations in a post, slide, talk or document checked. Compares wording against the whole library and shows any differences.
argument-hint: "[quotation, or a file containing quotations]"
---

# Check a quotation

Request: $ARGUMENTS

If no quotation is given, ask for it. If a file or a longer text is given, collect every quotation in it that is attributed to a Bahá'í source and check each one.

1. Run the check with the quotation alone, without its attribution:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" check "THE QUOTATION"
   ```
   Pass the words as a quoted argument, never as part of the command itself. An ellipsis splits a quotation into parts, and each part is checked separately.
2. Report the result in the first line of the answer:

   | Result | Say |
   |---|---|
   | FOUND, word for word | It is genuine. Give author, work and link |
   | FOUND: the same words | It is genuine. Give the punctuation and capitals of the source |
   | ALTERED | Show the real wording beside the version given, and name what changed |
   | NOT FOUND | It is not in this library. Say that this does not prove it false |

3. Compare the attribution too. If the user credits someone other than the author shown, say so plainly.
4. Judge whether an alteration matters. A modernized "you" for "thee" keeps the sense. A dropped "not" or a changed subject does not.
5. After NOT FOUND, run one or two `search` commands on its rarer words, in case it is a paraphrase or an older translation. Offer a genuine passage on the same theme only if one fits, and label it as a different passage.

Take care with the following:

- Never call a quotation fake. Say where it was looked for and that it was not found.
- Words found inside a talk, a letter written on someone's behalf or an enclosure need that description. See the attribution table in `${CLAUDE_PLUGIN_ROOT}/skills/bahai-writings/references/sourcing.md`.
- A phrase of a few words may match by chance. Read it with `show ID --context 2` before confirming it.
- Do not name another origin for a quotation from memory as if it were established. Say it is from general knowledge, and unverified.

For several quotations, answer with a table: quotation, result, author and work, link, correction.
