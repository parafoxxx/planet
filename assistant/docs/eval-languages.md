# Language accuracy check (2026-12-15)

**Headline: 92/100 spoken commands understood correctly the first time, on a fresh set of 20 commands
x 5 languages (English, Hindi, Hinglish, Marathi, Bengali), synthetic voice.** The fresh set was written
after fixing the bugs the first set found, and run once; nothing was tuned to it.

| Fresh set, spoken | English | Hindi | Hinglish | Marathi | Bengali | Total |
|---|---|---|---|---|---|---|
| | 20 | 19 | 17 | 19 | 17 | **92/100** |

Fresh-set misses: 6 speech-recognition errors ("Notepad band karo" heard as "Notepad ban karo", "Google pe"
as "Google Pay", Bengali "গান থামাও" as "गंथा माओ"), 1 planner error on a 3 pm reminder in Hindi,
1 Bengali "next song" taken as "play old songs".

## First set (found bugs, then fixed)

20 everyday desktop commands (open apps, Spotify, app volume, YouTube/Google/Gmail search, WhatsApp
draft and chat, reminder, folder, volume, mute, dark mode, lock, close tab, minimize others,
brightness), each in English, Hindi, Hinglish, Marathi and Bengali: 100 commands.

A command passes when Planet's **first plan** has the expected action and arguments and nothing
extra. Plans only; nothing was executed.

| Input | English | Hindi | Hinglish | Marathi | Bengali | Total |
|---|---|---|---|---|---|---|
| Spoken (Sarvam TTS voice → Planet STT → plan) | 18 | 18 | 19 | 17 | 17 | **89/100** |
| Typed | 20 | 20 | 20 | 19 | 16 | **95/100** |

Spoken audio is synthetic (Sarvam bulbul:v3, one voice), not real speakers or room noise.
Three spoken runs that failed on HTTP 429 (the test sent 4 requests at once) were re-run once.

Misses seen: speech recognition errors ("30" heard as "230", "Pune" as "कोने"); duplicate actions
(two reminders, two searches); "बाकी सारी windows minimize" read as a window named "बाकी सारी";
Gmail search in Marathi/Bengali sent to the on-screen agent; Bengali transcripts converted to
Devanagari lose meaning; Bengali time "৬টা" not understood.

Run: `python -X utf8 tests/eval_languages.py` (spoken) or `--typed`. Results: `tests/eval_languages_*.json`.
