---
name: topic
description: This skill should be used when the user runs /bahai-library:topic, or brings a life question to the Bahá'í Writings, such as "what do the Writings say about grief?", "Bahá'í guidance on forgiveness", "a Bahá'í view on anxiety, marriage, money, raising children or burnout", or "I'm struggling with..., is there something in the Writings?". Starts from passages chosen for about 65 everyday subjects.
argument-hint: "[subject, or the question in your own words]"
---

# The Writings on a life question

Request: $ARGUMENTS

Read `${CLAUDE_PLUGIN_ROOT}/skills/bahai-writings/references/sourcing.md` unless already read in this session.

1. Look up the question in the guide, in the user's own words:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" topic "how do I forgive my brother"
   ```
   Pass the words as a quoted argument, never as part of the command itself. Without words, it lists the subjects. Offer that list when the request is empty.
2. If the output has a CARE line, follow it before anything else. It is guidance for this conversation, not a text of the Faith: never quote it or credit it to the Writings.
3. Check that the subject chosen is the one meant. If not, use one named under "Also related", or `search`.
4. Choose two to four passages that speak to this person's situation. Do not present the whole list. Prefer short ones when someone is hurting.
5. Open any passage marked `[STARTS PARTWAY...]` or `[CUT...]` with `show ID` before describing what it says as a whole.
6. Answer in plain, warm language first, in a few sentences. Then give each passage exactly as printed, with author, work and link. `verify` every quotation used.
7. Add `search` results when the question is narrower than the subject, or when the guide has nothing on it.

Take care with the following:

- The selection was made for this plugin. Never call it official, complete or "the Bahá'í answer".
- Do not use a passage on patience, unity or forgiveness to urge anyone to stay in harm's way.
- Do not tell the user what they must do. For personal decisions, mention their Local Spiritual Assembly, and a doctor, counsellor or lawyer where it fits.
- Offer a prayer for the need with `/bahai-library:prayer`, without pressing it.
