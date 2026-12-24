# Planet for Windows

Most voice assistants handle Hindi-English mixing badly, so I built one that doesn't.

![Planet panel](docs/panel.png)

Planet is a Windows desktop assistant you talk to in English, Hindi, Hinglish, Marathi or another Indian
language. Hold the hotkey, say what you want (“Spotify pe jazz chalao”, “YouTube वर Goa Beach शोध”,
“WhatsApp pe Rahul ko likho ki late ho jayega”) and Planet does it on your PC. Speech recognition,
understanding and the spoken replies use [Sarvam AI](https://www.sarvam.ai/).

**Accuracy:** 92 of 100 spoken commands understood correctly the first time, across English, Hindi,
Hinglish, Marathi and Bengali (synthetic voice; [method and misses](docs/eval-languages.md)).

**Safety:** WhatsApp messages and emails are drafted, never sent. Closing, deleting, buying and other
risky steps wait for your approval (Enter approves, Esc cancels). Screen contents leave the PC only after you approve.

## Quick start

1. Windows 10 or 11, Python 3.11+.
2. `python -m pip install -r requirements.txt`
3. `python -m app.main`, then right-click Planet → **API key** and paste your Sarvam API key
   (stored in Windows Credential Manager, never in a file).
4. Hold the hotkey and speak, or type a command into the panel.

### Claude Code alerts

Right-click Planet and turn on **Claude Code alerts**. This registers local command hooks for permission requests, replies and failures in the current Windows user’s Claude Code settings. Start a new Claude Code session to pick up changes. This integration uses your existing Claude Code sign-in. It does not monitor Claude browser tabs.

When a permission request appears, read the tool name, current directory and full input in the scrollable details box. **Allow once** applies to this request only. **Deny** rejects it. **In Claude** leaves the decision to Claude Code. Closing the card, waiting 45 seconds or leaving Planet closed also returns control to Claude Code. Claude Code may deny requests automatically in a non-interactive session. Nothing is approved by default.

The completion card hides the response until you select **Show response**. Use **Last Claude response** in the tray menu to reopen the latest response preview. Only the first 2,000 characters are held in memory. This integration does not send Claude activity to Sarvam. Permission details can be visible on your screen, so turn off alerts when sharing sensitive work. To unregister Planet’s hooks, turn off **Claude Code alerts** before moving or uninstalling Planet. [Claude Code hook reference](https://code.claude.com/docs/en/hooks).

### Focus timer

Say “Start a 25 minute focus timer” or “Cancel my timer”. Planet supports one timer from 1 to 120 minutes. A new timer replaces the previous one. Check the countdown or stop it from the tray menu. Leave Planet running to receive the end notification.

### Everyday shortcuts

Try “Open night light settings”, “Open sound settings”, “Set system volume to forty percent”, or “Set Spotify volume to twenty percent”. Spotify needs an active audio session for per-app volume. “Search Spotify for jazz” opens Spotify search. Multiword searches use the web player to keep spaces intact.

“Search Gmail for hotel bookings” opens the first signed-in Gmail account's search page. “यूट्यूबवर Goa Beach शोध” searches YouTube for “Goa Beach”. Include “song” in the query for the music video. “Draft a WhatsApp message for Mukund saying Hi” previews the text locally before you choose to open WhatsApp. Sending is manual.

Try “Search GitHub for Python”, “Search headphones on Amazon”, “Google पर Sarvam AI सर्च करो”, or “Search decorators on docs.python.org”. Explicit domains can be searched through Google with a site filter. Sites without a direct search page, such as Myntra, are searched through Google (“myntra shoes”), and an unknown site name after “open Chrome” opens a Google search for it. Planet never guesses a web address. If it cannot match an app, review the proposed query and select Search Google. No result is automatically chosen. An explicit web search sends its query to the selected service.

Click the planet to type a command and press Enter. Try “Open Spotify”, “Open Chrome then search Google for train tickets”, or “Show time”. Supported local shortcuts work without a key. Voice and requests handled by the general planner require a Sarvam key. The meter shows microphone levels while recording. The mic is off while typing.

[Advanced feature research](docs/feature-research.md)

### Drop a sales CSV onto Planet

Drag one CSV from File Explorer onto the floating planet or its panel. Check the filename, then click the arrow beside **Build a sales report**. You can also hold **Ctrl + Win** and say “Is CSV ka dashboard bana do.” The voice path sends the spoken audio to Sarvam for transcription. Report generation uses local code and sends no CSV data to a model.

Use a comma-separated UTF-8 file up to 8 MiB. Include **Date** (YYYY-MM-DD), **City** and **Product** columns. Optional **Units** must be positive whole numbers. Each row defaults to one unit. Each report supports up to 366 distinct dates, 30 cities and 30 products.

Planet opens the new HTML report and saves it beside the CSV, adding a number if needed. The report includes all aggregated sales data even when filtered. Check folder sharing and cloud sync before using private data.

Select **Inbox summary**, **New project** or **Show tabs** to fill in a sample request. Edit the text before pressing Enter to run it. An inbox summary requires a connected Google account and sends message snippets to Sarvam. Creating a PowerPoint file on systems with an empty Office template uses the python-pptx dependency listed in requirements.txt.

Double-click **Start Planet.cmd** in the parent folder. The glowing planet floats above other windows. Drag to move it, click to toggle its panel or right-click to quit. The tray has the same menu.

Use **API key** to enter your Sarvam key once. Planet saves it in Windows Credential Manager (entry “LionAssistant/SarvamApiKey”, encrypted for your Windows account) and loads it on every start. To replace it, enter a new one the same way. To remove it, delete that entry in Control Panel › Credential Manager › Windows Credentials. SARVAM_API_KEY in the environment or a .env file still takes priority. Get a key from https://indus.sarvam.ai. Never paste a key into a chat.

Hold **Ctrl + Win** (the two keys at the bottom left) and speak after the high beep. Release to stop. Or tap them once: Planet listens hands-free and stops when you pause (tap again to stop sooner). No key is blocked: Ctrl + Win + D, Ctrl + Win + arrows and other Windows shortcuts still work, and Planet ignores those presses. The Start menu doesn't open when you let go. Ctrl + Alt + Space also works, including when an app running as administrator is in front, where Windows hides keys from Planet. The microphone needs about half a second to start, so wait for the beep before speaking. The green ring marks recording. Record for up to 120 seconds. Planet divides long recordings near quiet moments into clips under 30 seconds, transcribes them in order, then plans once. A word spanning clips can be misheard. Release before the limit. If capture fails check Windows Settings → Privacy & security → Microphone → Let desktop apps access your microphone and the default input in Sound. (Fn can't be used: on this laptop the keyboard keeps it from Windows.)

**“Hey Planet” (experimental, off by default).** Planet opens the microphone only while you use Ctrl + Win. The tray item **Hands-free “Hey Planet”** keeps the mic open so Planet can listen for the wake phrase. With Bluetooth headphones that switches them to call mode and muffles music and videos, and wake-phrase detection is unreliable. It is off unless you turn it on.

On release, safe steps run immediately. The numbered rows show each action and its result. Checkboxes let you choose pending steps before confirmation. Planet cannot verify page loads. Unknown apps prompt a question. If Windows fails during launch, earlier steps remain open and later ones are skipped.

| Say | Expected result |
|---|---|
| WhatsApp kholo | WhatsApp Web in your default browser |
| YouTube pe lo-fi music chalao | Plays the top YouTube video for lo-fi music. Without “YouTube”, “play X” uses YouTube Music |
| Google pe Sarvam AI search karo | Google results for Sarvam AI |
| Time kya hai | Local date and time in the panel |
| Mystery App kholo | A clarification question |

See app/actions/targets.py for app paths, site names, aliases and engines. Other bare domains must appear in the transcript. Planet also matches exact Windows Apps folder names, without passing command arguments. Try “open GitHub Desktop”. Say “open Chrome and then open web WhatsApp” to choose Chrome for that request.

“Spotify खोल के Billie Jean चला दे” opens desktop Spotify and requests the first matching track via its bundled spotify_cli.exe. Older installations or failed playback fall back to search. “Open Spotify” opens the app alone.

For “Chrome पर WhatsApp खोल के मेरे को text कर Hi”, save your WhatsApp number under Me in Contacts or enter it when prompted. Include the country code. Planet opens a prefilled WhatsApp Web link. Log in to WhatsApp Web in Chrome first. Review the recipient and press Send yourself. The phone and draft are included in the URL and may appear in browser history. Planet types into a window only when you ask it to type.

Audio goes to Sarvam for transcription, then text goes to Sarvam for planning. Local audio stays in memory only. SQLite stores transcripts, previews, status and timings in %LOCALAPPDATA%\LionAssistant\history.sqlite in plaintext. The session key is never logged.

## Desktop assistant commands

These work instantly, without a Sarvam key, typed or spoken:

| Say | Result |
|---|---|
| Open Recycle Bin / Downloads / This PC / File Explorer / Task Manager | Opens the Windows place |
| Open Bluetooth settings / Wi-Fi settings / Windows Update / display settings | Opens that Settings page |
| Open Discord, Teams, VS Code, Calculator… | Finds the installed app by a close name, or opens its website |
| Volume up / awaaz kam karo / set volume to 40 / mute | Changes system volume |
| Pause / play kar de song ko / agla gaana / previous song | Media keys for Spotify, YouTube and other players |
| Lock my PC / take a screenshot / show desktop / brightness 70 | Windows controls. Screenshots go to Pictures › Screenshots |
| Battery kitni hai / how much battery is left | Battery level, whether it's charging, and time left |
| Turn on dark mode / dark mode band karo / switch to light mode | Switches Windows and apps between dark and light mode |
| Search what I copied / copied text google pe search karo | Searches the text on your clipboard (Google, or YouTube if you say so) |
| Instagram खोलो और X वाली reel निकालो / open instagram and search cooking reels | Instagram search for X. Log in to Instagram in your browser first |
| Chrome खोलो, उसपे WhatsApp खोलो, उसमें Kutkut का chat box खोलो / open my chat | Opens that WhatsApp Web chat. Save the number once when asked |
| WhatsApp पर जो recent message है उसको read कर / read my unread WhatsApp messages / Rahul ka message padho | Reads the latest chat, your unread chats or that person's last message aloud. Planet reads the WhatsApp Web chat list only and never opens a chat, so no blue ticks are sent. It brings the WhatsApp tab to the front. Spoken text goes to Sarvam for speech |
| Make a folder on desktop and inside that make a txt file / desktop pe Projects naam ka folder banao / create notes.txt in Downloads | Makes the folder or file (text, Word, Excel, PowerPoint or code) and opens the file. Taken names get “ (2)”. Nothing is overwritten |
| Close Chrome / Chrome band karo | Asks the app to close. Unsaved work still prompts |
| Shut down / restart / sleep / sign out | Waits for Confirm. Shutdown and restart wait 15 seconds, and `shutdown /a` cancels them |

### Browsers, windows, keys and files

Works in Chrome, Edge, Firefox, Brave and Opera. Planet acts on the browser or window in front unless you name one.

| Say | Result |
|---|---|
| Open a new tab / naya tab kholo / close this tab / reopen closed tab | Tab keys in the browser in front |
| Close the YouTube tab / YouTube wala tab band karo | Closes every open tab whose title matches, in any browser window |
| Switch to the Gmail tab / show my tabs / close all other tabs | Finds tabs by title |
| Go back / peeche jao / refresh / scroll down / zoom in / find invoice on this page | Page controls. Scroll, zoom, find and print also work in other apps |
| Open incognito in Edge / Chrome mein incognito kholo / new window | Private or new window in that browser |
| Minimise Notepad / maximize Chrome / switch to Spotify / snap VS Code to the left | Window controls. “Minimise all other windows” keeps the one in front |
| Type hello world / press ctrl+s / copy / paste / undo / save | Types or presses keys in the window in front |
| Open my resume pdf / open the Projects folder | Finds the file or folder by name and opens it. Programs and scripts are never opened this way |
| Close it / isko band karo / minimise it | Acts on what Planet just opened: the app, the tab or the file’s window |

Planet remembers your last five requests until it quits. That is how “it” and “there” work. Planet never closes a window or tab, types, or presses keys unless you asked for it.

With a Sarvam key Planet also answers questions (“Tell me something in Korean”, “What is the capital of France?”) and writes documents. For example, “MS Word pe ek leave letter likh do” opens a new unsaved Word document with the letter. Without Word, the text is saved to Documents\Planet and opened in Notepad.

## Live mode: control the window in front

Press **Ctrl+Alt+L**, or click **Start Live** in the panel or tray. The Live bar reads controls in the foreground window using Windows accessibility and can mark them on screen. Hold **Ctrl + Win** to speak. Live sends your speech to Sarvam (saaras:v4, codemix, the same as Planet's main voice) when your key is saved, and uses local Whisper otherwise. Set `live_speech` to `local` in settings.json to keep speech on this PC. Live keeps a short rolling buffer of screen samples in memory. Direct commands run locally. Free-form goals can use Sarvam as described below. Select **End live** to stop sampling.

| Type or say | What happens |
|---|---|
| Show numbers / highlight Save | Marks controls without touching the app |
| Left, down, left, up / scroll down 2 / left 3 times | Arrow keys and scrolling run immediately |
| Click Save / Send pe click karo / press ctrl+b / type hello | Shows the target in amber and waits for **Enter** (Esc cancels). Planet takes over Enter only while an approval is showing. Approval lasts 20 seconds and covers one action. If the window changes meanwhile, the action is cancelled |
| Find invoice on this page / make the selection bold | Short built-in sequences |
| Stop / ruko, or Esc | Stops at once |

**Goals.** Live can treat an unrecognized command as a goal. Try “इसमें search box में cricket लिखो”. The Sarvam planner receives the goal and step history and writes the next few commands, one per line. Each runs the moment its line arrives, so a round can type into a box and press Enter, or make several moves in a game, from one Sarvam call. A round ends when the planner asks to look again, when the screen moves under a planned click, or after opening something. A goal can take up to 20 rounds, and stops if the screen hasn't changed for three. Try “2048 khol aur khel”. This line-by-line approach comes from [Freefall](https://github.com/walidboulanouar/freefall) (MIT). When a goal starts by opening an app or site (“instagram open kar, reel chala aur pehli reel ka genre bata”), Planet opens it first and never shares the window that was in front. “Reel chala” with Instagram opens the Reels page, where the first reel plays. Planet asks for **Enter** before sharing a window with Sarvam for this goal. Approval covers subsequent views of that window and its changing contents. Planet asks again when it moves to another window. **Esc** cancels.

Shared data can include the window title, control names and roles, text box contents and text recognized by Windows OCR. A downscaled screenshot of the window is included, and the approval request says so. This lets goals answer questions about pictures and videos. Set `agent_vision` to `off` in settings.json to share text only. Avoid approving windows with confidential information. Windows OCR uses installed language packs.

During an approved goal, ordinary clicks, typing and navigation can run automatically. Recognized sensitive actions such as Send and Delete require a separate **Enter** approval. Check the target before approving. Apps differ in which controls they expose to Windows.

Live never presses Windows shortcuts, Ctrl+Alt combinations or Print Screen. It won't type into password fields, and it types only one line at a time. **Fast** shortens the pause between steps. **Hey Planet** in the Live bar keeps the mic on for wake and stop words, and it is off until you turn it on. To plan goals with a local Ollama vision model instead of Sarvam, set PLANET_VISION to its name.

## Contacts, Gmail and Google Calendar

1. In [Google Cloud](https://console.cloud.google.com/), select or create a project and enable Gmail API and Google Calendar API. Configure Google Auth Platform branding and audience. If using external testing, add your Google account as a test user. Request gmail.readonly, gmail.send and calendar.events.owned.
2. Create an OAuth client of type **Desktop app**. Download its JSON as credentials.json in the repository root. Keep it private. Alternatively set GOOGLE_CLIENT_FILE to the absolute file path.
3. Right-click Planet → Connect Google. Complete browser consent. First use also starts sign-in automatically. Planet stores the refresh token under LionAssistant in Windows Credential Manager. To disconnect, revoke the app in Google Account permissions and remove its generic credential in Windows. Never enter your Google password into Planet.
4. Open Contacts and save nickname, full name and email. Use a test address you control for the first run. Saving the same nickname updates it.

Try “Mummy ko mail kar do ki main Sunday ko aa raha hoon.” Check the address, subject and full body. Edit changes the local draft. A draft-only request stays local to Planet and does not create a Gmail draft. A send request includes a separate send step. Wait for readout to finish before holding the shortcut again to say “haan”, “bhej do” or “yes”. You can click Confirm or Cancel instead. Closing the panel hides the pending review. Reopen it to respond.

Try “Kal subah 10 baje se kal 11 baje tak Mummy ke saath calendar meeting bana do.” Review the local times and addresses. Confirm creates the primary calendar event and invites attendees. Uncheck unwanted actions before confirming. Local draft rows stay visible so you can verify what each send step would send. Completed steps cannot be rolled back. If Google does not acknowledge a write, check Sent or Calendar before trying again.

Try “Inbox ka summary Hindi mein sunao.” Planet reads up to five unread inbox messages by default, using sender, subject and a short summary based on each Gmail snippet. Messages stay unread. Email snippets go to Sarvam for summarisation. Readouts send drafts, sender names, subjects and summaries to Sarvam for speech synthesis. Contacts, reminders, drafts, summaries and action results can appear in the local plaintext SQLite database. Keep the Windows profile private.

## Local reminders

Say “Do minute baad ticket book karne ka reminder laga do.” Verify the time and click Confirm. Quit and reopen Planet before two minutes pass. Hide the panel and wait for the Windows notification. Allow notifications in Windows and check Do Not Disturb. The tray must be running for timely delivery. Overdue reminders fire on next start. Set LION_SPEAK_REMINDERS=1 in .env to also send reminder text to Sarvam for readout when Planet is idle and online.

Use explicit AM or PM. Bare 10 means 10 AM. Relative dates use the Windows clock. Repeat the day for both calendar times. Combine up to 32 supported steps in one sentence. For example, “Chrome खोल के web WhatsApp चालू करो और मम्मी को text करो Hi” prepares a draft for Mummy. Save her WhatsApp number with country code when prompted. “Open Chrome, search for train tickets, and remind me tomorrow at 10 AM to book them” waits for confirmation before starting. If you request multiple emails, each send uses the preceding unsent draft. Use Edit to choose a draft. Arbitrary app controls, sending WhatsApp messages, and unrestricted shell commands are unavailable.

## Developer setup

Use Python 3.11+ for Windows. Install all dependencies with `python -m pip install -r requirements.txt` from the repository root. Use the same Python for pythonw.

From the repository root in PowerShell run the tests. Use the final command only if Planet is closed.

~~~powershell
python -m pytest -q
# Optional two-minute cross-process reminder check
python -m tests.restart_check
python -m app.main
~~~

Tests simulate audio, shortcut registration, HTTP responses and Windows launches. They send a Windows hotkey message and inspect the Qt panel and temporary log. Live accuracy needs a real key and microphone. `python -X utf8 tests/eval_languages.py --fresh` reruns the 100-command language check (uses Sarvam credits).
