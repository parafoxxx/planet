# Planet: technical deep dive

This document explains how Planet is built, which Sarvam models it uses and why, and what was measured. For a quick tour, see the [README](README.md).

## What Planet is
- A **Windows desktop voice assistant** (Python, PySide6) that understands **Hinglish, Hindi, Marathi and Bengali**.
- **Sarvam AI** is the only cloud provider (speech-to-text, language models, text-to-speech). Everything that touches the PC runs locally.
- The goal is a Windows counterpart to computer-use agents like OpenAI's Skydive: you talk, and it operates apps by understanding the UI.
- Code: [`assistant/`](assistant/) (`app/` package, `tests/`, `docs/`).
- The Sarvam API key is stored in Windows Credential Manager, never in a file or log.

## Architecture

### Normal commands
mic → Sarvam STT → `planner/local.py` (fast local rules for common commands) → `planner/rewrite.py` (Sarvam LLM turns free-form text into structured tool calls) → `actions/` (apps, sites, media, files, Gmail, Calendar, reminders, documents).
- With the setting `understand_first: always`, every command goes through the LLM rewrite. A single screen task (`agent_task`) skips it and goes straight to Live.
- Multi-step requests can chain up to 32 steps. Anything with side effects (sending, shutting down, reminders) waits for a **Confirm** card.

### Live mode (screen tasks): `assistant/app/live/`
A loop of up to **20 rounds**: **look → think → act → verify**.
- **Look** (`perception.py`, `ocr.py`): the window's controls via Windows UI Automation, Windows OCR text, and a downscaled screenshot. The screenshot is sent only with consent; the `agent_vision` setting turns it off.
- **Think** (`goal.py`, `stream_steps`): `glm5.3-flash` gets the goal, controls, text, screenshot and step history, and **streams one command per line**: `status, click, double_click, right_click, click_at, drag, draw, type, press, scroll, open, look, done, stuck`. A batch has up to 16 commands, then `look`.
- **Act** (`executor.py`, `batch()`): each line runs **as soon as it arrives**, while the model is still writing. Mouse and keys go through `SendInput`. `draw` and `drag` follow multi-point paths (`schema.Drag.via`), so curves are drawn as one continuous stroke.
- **Verify**: compares the screen before and after each action and records the outcome in the history for the next round.
- **Pre-open** (`opening.py`): goals that start with an app or site open it directly before the loop starts. For example, "Instagram reel chala" goes straight to `instagram.com/reels/`.
- **Safety** (`safety_probe.py`, executor guards):
  - Stops when the foreground window changes, a planned target has moved, the user takes the mouse, or nothing changes for 3 rounds.
  - Risky actions wait for **Enter** (approve once) or **Esc** (cancel). The Enter hotkey is registered only while an approval is pending, so it never steals Enter from other apps.
- **Live speech** uses Sarvam STT. The `live_speech: local` setting switches it to on-device Whisper.
- **Run log**: each run is recorded locally in `%LOCALAPPDATA%\LionAssistant\live.jsonl` for debugging.

## What Planet uses from Sarvam
| Job | API / model | Notes |
|---|---|---|
| Hearing | `/speech-to-text`, **saaras:v4**, mode `codemix`, language auto | Long recordings are split near pauses into clips under 30 s |
| Understanding commands | `/v2/chat/completions`, **glm5.3-flash**, tool calls | Structured actions, not free text |
| Live screen reasoning | `/v2/chat/completions`, **glm5.3-flash**, streamed, with screenshot | Line-by-line commands |
| Inbox summaries | **sarvam-105b** | Text only |
| Spoken replies | `/text-to-speech`, **bulbul:v4-flash** | Hinglish voice |

Sarvam has no computer-use API, so every click and keystroke is local Python (`pywin32`, `comtypes`, UI Automation, `SendInput`).

## Design decisions
- **Streamed line-by-line commands.** Waiting for a full JSON plan took several seconds. With one command per line, executed as each line arrives, the first action starts in **0.6–1.0 s**. The idea comes from the open-source project [Freefall](https://github.com/walidboulanouar/freefall) (MIT).
- **Accessibility tree plus screenshot.** UI Automation gives exact button names and positions where apps expose them. The screenshot covers canvases, games and web pages that don't expose controls, and lets the model answer questions about pictures and videos.
- **Local rules first.** Common commands ("open Chrome", "pause the song") are matched locally and run instantly, without a key or network.
- **Model choice by measurement.** Each model was picked by benchmark, not reputation (see below).
- **Consent and approvals.** Window contents leave the PC only after the user approves sharing that window, and risky actions need Enter.

## Measurements
- **Speech-to-text:** 6 Hinglish test phrases transcribed exactly, 0.6–1.6 s each. This replaced local Whisper, which misheard code-mixed speech.
- **Time to first Live command:** 0.6–1.0 s.
- **Pointing benchmark** (34 on-screen targets, every vision model available on Sarvam): glm5.3-flash **34/34, 1 px median error**; deepseekv4.1-flash 30/34; gemma4 3/34; qwen38-27b 2/34.
- **Command understanding** (about 100 commands across 5 languages): **93/95** correct with thinking on (0.8 s median). Thinking off scored 90/98 (0.7 s) and sometimes added unrequested actions, so thinking stays on.
- **Questions about the screen:** a reel's genre from a screenshot, 15/15.
- **Game reasoning:** tic-tac-toe best move, 8/8.
- **Drawing:** a house and a circle drawn in Paint end to end.
- **Test suite:** **697 tests passing**. Audio, hotkeys, HTTP and Windows launches are simulated, so no key or microphone is needed.

## Roadmap
- Turn-based games end to end (2048, tic-tac-toe).
- Detailed drawings planned in one pass.
- Pause and resume when the user touches the mouse.
- UI Automation-first actions: press buttons and fill fields without moving the mouse.
- Realtime Sarvam STT over WebSocket, to start acting before the user finishes speaking.
- Streaming bulbul TTS, so replies start speaking immediately.

## Files in this repo
- `README.md`: the visual overview.
- `CONTEXT.md`: this document.
- `assistant/`: the Planet source code. Start with `assistant/app/live/` for screen control and `assistant/app/planner/` for command understanding.
- `assets/`: artwork for the README.
