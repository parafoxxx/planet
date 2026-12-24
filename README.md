<p align="center">
  <img src="assets/hero.svg" alt="Planet: a voice and screen agent for Windows that understands Hinglish, Hindi, Marathi and Bengali" width="100%">
</p>

<p align="center">
  <img alt="Windows 11" src="https://img.shields.io/badge/Windows-11-0078D4?style=for-the-badge&logo=windows11&logoColor=white">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white">
  <img alt="PySide6" src="https://img.shields.io/badge/UI-PySide6-41CD52?style=for-the-badge&logo=qt&logoColor=white">
  <img alt="Powered by Sarvam AI" src="https://img.shields.io/badge/Brain-Sarvam_AI-7C5CFF?style=for-the-badge">
  <img alt="About 700 tests" src="https://img.shields.io/badge/tests-~700_passing-34D399?style=for-the-badge&logo=pytest&logoColor=white">
</p>

<p align="center">
  <b>Hold <kbd>Ctrl</kbd> + <kbd>Win</kbd>. Say it in your language. Planet does it.</b><br>
  <sub>An AI that hears you, looks at your screen, and clicks, types and draws for you.</sub>
</p>

<p align="center">
  <a href="#-say-it">Say it</a> ·
  <a href="#-how-live-works">How Live works</a> ·
  <a href="#-the-stack">The stack</a> ·
  <a href="#-benchmarks">Benchmarks</a> ·
  <a href="#-run-it">Run it</a> ·
  <a href="#-roadmap">Roadmap</a>
</p>

<p align="center"><img src="assets/stats.svg" alt="About 1 second speech to text, 0.6 seconds to first action, 93 of 95 commands understood, about 700 tests" width="100%"></p>

---

## 🪐 What is this?

<img align="right" src="assets/planet.png" width="190" alt="Planet logo">

**Planet** is a floating, glowing planet on your Windows desktop that you **talk to**. It takes mixed-language commands like *"Chrome खोल के web WhatsApp चालू करो"* and turns them into real actions on your PC.

Then there's **Live mode**. Planet reads the window in front of you (buttons, text, pixels) and drives it like a person would: it clicks, types, scrolls, answers questions about what's on screen, and draws in Paint.

It's inspired by OpenAI's *Skydive* computer-use demo, but built for Windows, for Indian languages, and on top of [Sarvam AI](https://www.sarvam.ai).

<br clear="right">

<p align="center"><img src="assets/panel.png" width="440" alt="The Planet panel: Ready to listen, with buttons for Inbox summary, New project, Show tabs and Start Live"></p>

## 🎙 Say it

| You say | Planet does |
|---|---|
| *"Spotify खोल के Billie Jean चला दे"* | Opens desktop Spotify and plays the track |
| *"YouTube वर Goa Beach शोध"* (Marathi) | Searches YouTube |
| *"Instagram kholo, reel chalao, aur pehli reel ka genre batao"* | Opens Reels, watches the first one, tells you its genre from the screenshot |
| *"paint kholo aur ghar banao"* | Opens Paint, picks tools and draws a house stroke by stroke |
| *"MS Word pe ek leave letter likh do"* | Writes the letter in a new Word document |
| *"Do minute baad ticket book karne ka reminder laga do"* | Sets a Windows reminder (after you confirm) |
| *"Start a 25 minute focus timer"* | Focus timer in the tray |
| *"Open Chrome, search train tickets, and remind me tomorrow at 10 AM"* | Chains up to 32 steps, waits for **Confirm** first |
| Drop a sales CSV on the planet | Builds a sales report |

<details>
<summary><b>➕ More: Gmail, Calendar, WhatsApp drafts, Claude Code alerts…</b></summary>

- **Gmail and Google Calendar:** inbox summaries, email drafts, calendar events (OAuth, with the token kept in Windows Credential Manager).
- **WhatsApp Web drafts:** *"मम्मी को text करो Hi"* prepares a draft. It never sends on its own.
- **Desktop control:** volume per app, media keys, tabs, windows, files, shutdown with a confirm step.
- **Claude Code alerts:** cards for permission requests and replies from your Claude Code sessions.
- **Works without a key** for common shortcuts. Fast local rules handle them before any cloud call.

</details>

## ⚡ How Live works

<p align="center"><img src="assets/loop.svg" alt="The agent loop: look, think, act, verify" width="100%"></p>

1. **👁 Look.** Planet collects the window's **UI Automation tree** (real names of buttons and fields), Windows **OCR** text, and a downscaled **screenshot**.
2. **🧠 Think.** `glm5.3-flash` gets the goal, the screen and the history, and **streams one command per line**:
   ```text
   click "Pencil"
   draw [[410,420],[430,400],[455,395],[480,410]]
   press right
   look
   ```
3. **⚡ Act.** Each line **runs the moment it arrives**, before the model has finished writing. That gets the first action in **0.6 to 1.0 s**. Mouse and keys go through `SendInput`, and strokes follow multi-point paths.
4. **✅ Verify.** Planet compares the screen before and after, notes *"done"*, *"no visible change"* or *"screen changed first"* in the history, and goes round again. The limit is 20 rounds, and it stops if nothing changes for three.

> [!NOTE]
> The *streamed line-by-line commands* idea comes from **[Freefall](https://github.com/walidboulanouar/freefall)** (MIT), an open-source Skydive-style agent for macOS. I also ported Freefall to Windows with Sarvam as an experiment, then folded the best idea back into Planet.

### 🛡 Safety, because an AI is moving your mouse

| Guard | What it does |
|---|---|
| **Focus guard** | Stops if the window in front changes |
| **Target-moved check** | Skips a click if the screen changed after the screenshot it was planned on |
| **Hands off** | Stops the moment you move the mouse |
| **Approvals** | Risky actions wait for <kbd>Enter</kbd> (approve once) or <kbd>Esc</kbd> (cancel) |
| **Consent to share** | Window text and screenshots go to Sarvam only after you approve that window |
| **No keys in files** | The Sarvam key lives in Windows Credential Manager, never in the repo or logs |

## 🧩 The stack

```mermaid
flowchart LR
    MIC(["🎙 Ctrl + Win"]) --> STT["Sarvam saaras:v4<br/>speech-to-text, codemix"]
    STT --> RULES{"Local rules<br/>(instant, no cloud)"}
    RULES -- "known command" --> ACT["Actions<br/>apps · media · files · Gmail · reminders"]
    RULES -- "needs understanding" --> LLM["Sarvam glm5.3-flash<br/>tool calls"]
    LLM --> ACT
    RULES -- "screen task" --> LIVE
    LLM -- "agent_task" --> LIVE
    subgraph LIVE ["⚡ Live mode"]
      direction TB
      L1["👁 UIA + OCR + screenshot"] --> L2["🧠 glm5.3-flash<br/>streamed lines"]
      L2 --> L3["⚡ SendInput"] --> L4["✅ diff and history"] --> L1
    end
    ACT --> TTS["Sarvam bulbul:v4-flash<br/>spoken reply"]
    LIVE --> TTS
```

| Job | Sarvam model | Why this one |
|---|---|---|
| 👂 Hearing | `saaras:v4` · codemix | Got every one of my Hinglish test phrases exactly right, in ~1 s. Local Whisper kept mishearing. |
| 🧠 Understanding commands | `glm5.3-flash` | 93/95 correct with thinking on. Thinking off was faster but added actions nobody asked for. |
| 👁 Live screen reasoning | `glm5.3-flash` + screenshot | The only model that hit every target (see below) |
| 📬 Inbox summaries | `sarvam-105b` | Strong in Indian languages, cheap, text-only is enough |
| 🗣 Spoken replies | `bulbul:v4-flash` | Natural Hinglish voice |

Sarvam has no computer-use API. **Every click and keystroke is local Python** (`pywin32`, `comtypes`, UI Automation, `SendInput`).

## 📊 Benchmarks

<p align="center"><img src="assets/benchmark.svg" alt="Pointing benchmark: glm5.3-flash 34 of 34, deepseekv4.1-flash 30, gemma4 3, qwen38-27b 2" width="100%"></p>

| Test | Result |
|---|---|
| 🎯 Pointing at 34 on-screen targets | `glm5.3-flash` **34/34, 1 px median miss** |
| 🗣 Hinglish speech-to-text | **6/6 exact**, 0.6 to 1.6 s |
| 🧠 Command understanding (≈100 commands, 5 languages) | **93/95** with thinking, 90/98 without |
| ⚡ Time to first Live command | **0.6 to 1.0 s** |
| 🎬 *"What genre is this reel?"* from a screenshot | **15/15** |
| 🎮 Tic-tac-toe best move | **8/8** |
| 🎨 Drawing in Paint (house, circle) | **Done end to end**, 19–32 s |
| 🧪 Automated tests | **~700 passing** |

## 🚀 Run it

```powershell
# Windows 10/11, Python 3.11+
cd assistant
python -m pip install -r requirements.txt
python -m app.main
```

1. Right-click the planet → **API key** → paste your [Sarvam](https://indus.sarvam.ai) key. It's stored in Windows Credential Manager, never in a file.
2. Hold <kbd>Ctrl</kbd> + <kbd>Win</kbd>, wait for the beep, and speak. Or click the planet and type.
3. Press <kbd>Ctrl</kbd> + <kbd>Alt</kbd> + <kbd>L</kbd> for **Live mode** on the window in front.

```powershell
python -m pytest -q    # the full test suite, no key or mic needed
```

> [!TIP]
> Settings live in `%LOCALAPPDATA%\LionAssistant\settings.json`. Use `"agent_vision": "off"` to share text but never screenshots, and `"live_speech": "local"` to keep Live speech on your PC.

## 🗺 Roadmap

**Shipped**

- [x] Voice commands in Hinglish, Hindi, Marathi and Bengali
- [x] Live mode with streamed line-by-line commands
- [x] Drawing in Paint with multi-point strokes
- [x] Enter/Esc approvals, consent before sharing the screen

## 🚧 Under development

| Area | What's being built |
|---|---|
| 🎮 **Live on complex apps** | Turn-based games end to end (2048, tic-tac-toe), detailed drawings planned in one pass, menus and popups handled as part of the same app |
| 🖱 **Smoother hand-off** | Live pauses when you touch the mouse and resumes when you let go, instead of stopping |
| ♿ **UI Automation-first actions** | Press buttons and fill fields through Windows accessibility, without moving your mouse. Mouse and keys stay for canvases and games. |
| 🎙 **Realtime voice** | Sarvam streaming speech-to-text, so Planet acts before you finish talking, and streaming bulbul TTS, so replies start at once |
| 🇮🇳 **Sarvam-native brain** | Benchmarking `sarvam-105b` for command understanding, keeping a vision model only for the screen |
| 🌏 **More languages** | Tamil, Telugu, Gujarati, Kannada and more, each with its own accuracy test |
| 🛡 **Prompt-injection hardening** | Screen text is already treated as untrusted data in the prompts, and risky actions need approval. Next: a separate check that blocks actions the user never asked for. |
| 🧪 **Real-world evals** | Recorded voices from real speakers and noisy rooms (today's voice tests use synthetic speech), plus repeatable Live task suites |
| 🧱 **Code health** | Type hints, a formatter and linter, splitting the large rules module, narrower exception handling, CI on every push |
| 📦 **Easy install** | A packaged installer, `pyproject.toml`, licence, and finishing the rename from the project's original codename |

## 📁 What's in this repo

```text
planet/
├── README.md            ← you are here
├── CONTEXT.md           ← technical deep dive (architecture, models, measurements)
├── assets/              ← the artwork on this page
└── assistant/           ← the Planet source code
    ├── app/
    │   ├── live/        ← screen agent: perception, goal planner, executor, safety
    │   ├── planner/     ← command understanding: local rules + Sarvam rewrite
    │   ├── actions/     ← apps, media, Gmail, Calendar, WhatsApp, files, reminders
    │   ├── ui/          ← the floating planet and its panel (PySide6)
    │   └── sarvam_client.py
    ├── tests/           ← ~700 tests
    └── docs/
```

> [!TIP]
> **🤖 Asking another AI about this project?** Give it this repo's link and say:
> *"Read CONTEXT.md and the code in assistant/app/live, then explain how Planet's Live mode works."*

<p align="center"><img src="assets/footer.svg" alt="Made in India, spoken in Hinglish, runs on Windows" width="100%"></p>
