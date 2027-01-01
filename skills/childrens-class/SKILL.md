---
name: childrens-class
description: This skill should be used when the user runs /bahai-library:childrens-class or asks for a "Bahá'í children's class", "lesson plan on kindness for 7 year olds", "a virtue lesson", "a quote for children to memorize", "junior youth activity", or family devotions with young children. Builds an age-appropriate lesson around a prayer and a short exact quotation, ready to print.
argument-hint: "[theme] [ages] [minutes]"
---

# Plan a children's class

Request: $ARGUMENTS

Read `${CLAUDE_PLUGIN_ROOT}/skills/bahai-writings/references/sourcing.md` unless already read in this session. Commands below are run as `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" ...`.

If the theme is missing, ask for it. Otherwise assume ages 6 to 8 and 45 minutes, and say so. Use materials found in any home unless told otherwise.

## Choose the texts

1. **A quotation to learn.** Run `short "THEME" --max 15` and two or three related words. For ages 5 to 7 stay under about 10 words, and for ages 8 to 10 under about 18. Older children can take a whole Hidden Word. Check the meaning with `show ID --context 1`, since a sentence can say something else on its own.
2. **Prayers.** Run `list bahai-prayers-tablets-children "" --limit 50` and `list bahai-prayers "Children"`. For ages 11 and over, also `list bahai-prayers "Youth"`. Short ones suit young children. Read each with `show ID --unit`, and print it whole.
3. **Background for the teacher.** One or two passages from `topic "THEME"`. These are for the teacher to read, not the children.
4. `verify` every quotation used.

## Shape the lesson

| Part | Share of the time |
|---|---|
| Welcome and opening prayer | 10% |
| The idea, through a question or an object they can hold | 10% |
| The quotation: meaning of the hard words, then learning it by heart | 20% |
| Story | 20% |
| Game, drama or art that practices the idea | 30% |
| What we will try this week, and closing prayer | 10% |

- Explain each older word in a child's language, such as "radiant: shining with light". Keep the quotation itself unchanged, even when it is hard.
- Give the teacher words to say, two or three open questions, and one way to adapt for a younger or older child.
- Ages 11 to 14: replace the game with a discussion of a real situation and a small act of service they choose themselves.

## Stories

- A story invented for the lesson must be introduced as made up. Never put words or deeds in the mouths of Bahá'u'lláh, the Báb or 'Abdu'l-Bahá.
- For a true story of 'Abdu'l-Bahá or an early believer, use one found in the library, for example with `search "WORDS" --work memorials-faithful`. Retell it in simple words, say that it is retold, and give the link. If none is found, say so and use an everyday story.
- Do not draw, act out or have children play Bahá'u'lláh, the Báb or 'Abdu'l-Bahá.

## Print it

```bash
python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py" handout "kindness-lesson.html" --title "Kindness" --subtitle "Ages 6 to 8, 45 minutes" "# Opening prayer" 568903061+ "# To learn by heart" "986635113::Possess a pure, kindly and radiant heart" "~ Radiant means shining with light." "# Closing prayer" 181248878+
```

`#` starts a heading, `~` a note in your own words, `ID+` a whole prayer, and `"ID::exact words"` part of a passage. The script copies the texts from the library and refuses words that are not there.

Many communities use the materials of their training institute for classes. If the user does, offer this lesson as an addition, not a replacement, and do not reproduce those books. Mention that the lesson is unofficial.
