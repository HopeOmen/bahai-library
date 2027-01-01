---
name: talk
description: This skill should be used when the user runs /bahai-library:talk or asks to "write a talk", "prepare a fireside", "outline a speech", "give a presentation on the Bahá'í view of...", "a short talk for a Holy Day, wedding, memorial or interfaith event", or asks for an introduction to the Bahá'í Faith to say aloud. Produces a timed outline with exact quotations and sources.
argument-hint: "[subject or occasion] [minutes] [audience]"
---

# Prepare a talk

Request: $ARGUMENTS

Read `${CLAUDE_PLUGIN_ROOT}/skills/bahai-writings/references/sourcing.md` unless already read in this session. Commands below are run as `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" ...`.

If the subject is missing, ask for it. Otherwise assume 15 minutes and a mixed audience that includes people new to the Faith, and say so.

1. **Settle one message.** Put it in a single sentence that a listener could repeat the next day. Everything in the talk serves it.
2. **Gather.** Run `topic "SUBJECT"`, then `search` with varied words. Use `short "SUBJECT"` for a line to open or close with. Read each candidate with `show ID --context 2`.
3. **Choose few quotations.** About one for every four minutes. Spoken quotations should be short. Place a longer one where the audience can read it.
4. **Plan the time** at about 130 words a minute, pauses included. Leave a tenth of the time unused.

   | Part | Share |
   |---|---|
   | Opening: a question, a moment from life or a striking line | 10% |
   | Why it matters to these listeners | 15% |
   | Two or three points, each with one quotation and one example | 60% |
   | What could change if we lived this, and the closing line | 15% |

5. **Write the outline**: for each part, the time, the point, the exact quotation with author and link, and what to say around it. Write the full text only if asked.
6. `verify` every quotation used.
7. Offer a page to speak from. In `handout`, `#` starts a heading, `~` adds the speaker's notes, and `"ID::exact words"` copies part of a passage:
   ```bash
   python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" handout "talk.html" --title "The Oneness of Humankind" --subtitle "15 minutes" "# Opening" "~ Ask: who is my neighbor?" "867043958::So powerful is the light of unity that it can illuminate the whole earth"
   ```

Take care with the following:

- Explain names and terms at first use for listeners who are new to the Faith.
- Say who is speaking in each quotation. A letter written on someone's behalf is introduced as such.
- Leave personal stories as prompts for the speaker, such as "[a time you were welcomed by strangers]". Never invent an experience for them.
- Dates, numbers and historical claims need a source from the library, or a note that they should be checked.
- Speak of other religions and of present-day politics with respect. Do not take a partisan side or criticize a government.
- For an interfaith event, share what the texts say without comparing religions to their disadvantage.
- For a memorial, keep it short and gentle. Use `topic grief` and leave room for silence.
- The result is the speaker's own view of the subject, not an official statement. Say so once when handing it over.
