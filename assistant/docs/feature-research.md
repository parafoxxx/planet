# Planet • Advanced features

## 1. Live transcription and corrections

[Sarvam's streaming guide](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/realtime-streaming) describes Saaras v4 interim and final transcripts and configurable voice activity detection. Show interim words in a muted style while the hotkey is held, then offer a correction field on release. Keep the current REST path for fallback. Plan only after all final segments arrive. A dropped stream must never submit a partial request. Test Hindi-English code switching, pauses and long names.

## 2. More control inside Windows apps

[Microsoft UI Automation](https://learn.microsoft.com/en-us/windows/win32/winauto/uiauto-uiautomationoverview) exposes controls from participating applications. [Control patterns](https://learn.microsoft.com/en-us/windows/win32/winauto/ui-automation-specification) describe supported operations. Start with an explicit list of app-specific actions, such as selecting a browser tab or focusing an app's search box. Verify the target process, window and control before acting. Stop on ambiguity or a missing control. Avoid reading passwords, blindly typing into focused windows or invoking Send. Some custom interfaces expose little accessible information and need a supported API.

## 3. Pinned routines

[PowerToys Command Palette](https://learn.microsoft.com/windows/powertoys/command-palette/overview) combines a small keyboard-first interface and pinned entries. Planet could save a validated plan as “Study mode”, opening VS Code, Chrome and a Spotify search. Store action data only. Resolve contacts and relative times again on each use and preserve the normal confirmation rules. Let users pin routines explicitly so private history never appears by default.

## 4. Desktop polish

[Microsoft's Windows geometry guidance](https://learn.microsoft.com/en-us/windows/apps/design/signature-experiences/geometry) informed the nested rounded controls and consistent gutters. The current widget includes typed entry and a level meter driven by microphone samples. Further work could add a high-contrast theme, a compact mode, and a reduced-motion preference.

These are research directions. Live interim text, general in-app controls and saved routines are not enabled.
