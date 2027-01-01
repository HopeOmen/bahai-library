---
name: calendar
description: This skill should be used when the user runs /bahai-library:calendar or asks "when is the next Feast?", "when is Naw-Rúz / Riḍván / Ayyám-i-Há / the Fast this year?", "what is today's Bahá'í date?", "which Bahá'í Holy Days suspend work?", or wants Bahá'í dates added to a phone or computer calendar.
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

1. Give the answer first, then only the other dates that help.
2. State the sunset rule whenever a date is given: each day begins at sunset on the evening before the date shown. A Feast dated 19 January may be held from sunset on 18 January.
3. If the user's evening has already begun, use the "From sunset" line.
4. Passage numbers in square brackets name the source of an observance time. Open it with `show ID` before quoting it.
5. Local sunset times are not included. Point to a local source for them.
6. For a calendar file, save it in the user's working folder. Opening it adds the dates.

The dates are those published by the Bahá'í World Centre for 172 to 221 B.E. (2015 to 2065). For a year outside that range, say that no date has been published here. Do not calculate one.

For readings or a program for a Feast or Holy Day, continue with `/bahai-library:study`.
