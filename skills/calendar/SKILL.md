---
name: calendar
description: This skill should be used when the user runs /bahai-library:calendar or asks "when is the next Feast?", "when is Naw-Rúz / Riḍván / Ayyám-i-Há / the Fast this year?", "what is today's Bahá'í date?", "which Bahá'í Holy Days suspend work?", "what time does the Feast begin here?", "sunrise and sunset for the Fast", or wants Bahá'í dates added to a phone or computer calendar.
argument-hint: "[date, year, Feast or Holy Day]"
---

# Bahá'í dates

Request: $ARGUMENTS

Take every date from the script, never from memory. Several dates move from year to year.

| Need | Command, after `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/bahai.py"` |
|---|---|
| Today, and what is next | `calendar` |
| A particular date | `calendar 2027-05-23` |
| A whole year | `calendar 2027`, or `calendar 184` for the Bahá'í year |
| A file for a phone or computer calendar | `calendar 184 --ics "bahai-184.ics"` |
| Sunrise and sunset through the Fast | `fast --at=51.51,-0.13 --tz Europe/London --name London` |
| The same as a page to print | add `--save "fast-2027.html"` |
| Remember the user's town | `place --at=51.51,-0.13 --tz Europe/London --name London` |

## Local times

`calendar` and `fast` take a place as `--at=LATITUDE,LONGITUDE` with `--tz` and `--name`. Write `--at=` with the equals sign, since southern and western values are negative. With a place, `calendar` adds sunrise, noon and sunset for the day, and the time each Feast and Holy Day begins.

- Ask for the town if it is not known. Two decimal places are enough. Work out the latitude, longitude and time zone from the town, and name the town in the answer so that the user can catch a mix-up between places of the same name.
- A NOTE that the time zone does not fit means one of the two is wrong. Correct it before answering.
- `place` saves the town so that it need not be given again. Run it only when the user agrees. It is kept on this computer and sent nowhere. `place --forget` removes it.
- Times are calculated, and agree with published tables to about a minute. Hills and tall buildings are not considered.
- Where the sun does not rise or set, say so and point to the National Spiritual Assembly.
- When giving times for the Fast, mention that the texts exempt some people from fasting. Use `topic fasting` for the passages.

## Rules

1. Give the answer first, then only the other dates that help.
2. State the sunset rule whenever a date is given: each day begins at sunset on the evening before the date shown. A Feast dated 19 January may be held from sunset on 18 January.
3. If the user's evening has already begun, use the "From sunset" line.
4. Passage numbers in square brackets name the source of an observance time. Open it with `show ID` before quoting it.
5. Without a place, offer to add local sunset times.
6. For a calendar file, save it in the user's working folder. Opening it adds the dates.

The dates are those published by the Bahá'í World Centre for 172 to 221 B.E. (2015 to 2065). For a year outside that range, say that no date has been published here. Do not calculate one.

For readings or a program for a Feast or Holy Day, continue with `/bahai-library:study`.
