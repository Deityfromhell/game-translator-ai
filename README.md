# 🎮 Game Translator AI

A transparent translation overlay that reads the text on your game screen (dialogue, quest text, menus) and
**instantly translates it into the language you choose**. The overlay passes clicks through to the game, so it
never gets in the way.

## Features
- **29 languages**: pick the game's language and the language to translate into (English, Turkish, Japanese,
  Korean, Chinese, Russian...)
- **Screen selection**: with several monitors, choose which one to translate (on Windows a single window works too)
- **Auto mode (default)**: no box to select. It finds the text on screen by itself and writes the translation
  right over it. It notices the dialogue box and locks onto it, and skips HUD text like health bars and scores
- **Box mode (optional)**: translates only the region you select (the lightest option)
- **Windows OCR**: uses Windows' own text reader when available; much faster and lighter than Tesseract
- **Translation engines**: Google Translate (free) or Claude AI (Haiku: fast / Sonnet: most natural)
- **Quality translation**: OCR line breaks are joined into sentences, and Claude sees the previous lines as
  context (names stay consistent)
- **Per-game glossary**: decide how character, place and item names are translated
- **Performance profiles**: Low (weak PC) / Medium / High / Custom
- OCR is skipped when the screen hasn't changed and Tesseract is limited to one core, so the game's FPS doesn't drop
- Global hotkeys; settings are stored in `config.json`

## Installation (Windows)
The easiest way is the installer on the [Releases](../../releases) page: Python and Tesseract are bundled.

To run from source:
1. Install Python 3.10+.
2. Install **Tesseract OCR**: https://github.com/UB-Mannheim/tesseract/wiki
   Tick the languages you need during setup (e.g. Japanese, Turkish).
   To add a language later, put `xxx.traineddata` from https://github.com/tesseract-ocr/tessdata_fast into
   `C:\Program Files\Tesseract-OCR\tessdata`.
3. If Tesseract is not on PATH, set it in `config.json`:
   `"tesseract_path": "C:\\Program Files\\Tesseract-OCR\\tesseract.exe"`
4. Packages: `pip install -r requirements.txt`
5. Run: `python main.py`

To use Claude, get an API key from https://console.anthropic.com and enter it in the panel.

## Usage
1. Choose the game's language, the target language and the screen.
2. Press **Start**. That's it: new text is read and its translation appears on top of it.
3. If you like, use **Select box** to translate only one region (box mode).

### Why doesn't auto mode slow the game down?
| Trick | What it does |
|---|---|
| Change map | The screen is split into a small grid; only the parts that **changed** are read. If nothing changed, OCR doesn't run at all |
| Animation suppression | Constantly moving areas (3D scene, effects, video) never trigger a read on their own |
| Dialogue lock | A region whose text changes several times in the same place counts as the dialogue box; it is read quickly, the rest of the screen only every few seconds |
| Pixel stability | It waits for typewriter effects to finish; half sentences aren't translated and the same text isn't read twice |
| Windows OCR | The built-in OCR of Windows 10/11 is very fast and uses almost no CPU |

On the fake game screen in the tests (moving background + changing dialogue) the pixels sent to OCR stayed around
**12%** of reading the whole screen every frame.

**Windows OCR language packs:** English is preinstalled on most Windows systems. For another language such as
Japanese, go to Settings > Time & language > Language & region > add the language (with Optical character
recognition). Without the pack the app switches to Tesseract automatically.

**Note:** Translation labels are hidden from screen capture (so the app doesn't read its own translation back).
That is why they don't show up in streaming apps like OBS. If you want them on stream, use box mode or turn off
"Write the translation over the original text".

| Hotkey | Action |
|---|---|
| Ctrl+Shift+B | Select box (switches to box mode) |
| Ctrl+Shift+P | Pause / resume |
| Ctrl+Shift+H | Hide / show overlay |
| Ctrl+Shift+Q | Quit |

## Per-game glossary
In the panel, use **Glossary → 📖 Edit** to keep a list for each game (e.g. `Tarnished → Lekeli`,
`Erdtree → Erdtree`). When a game is selected:
- **Claude** always translates the terms found in the text exactly as you wrote them.
- With **Google Translate** the terms are protected before translation and replaced with your translations afterwards.

If you leave the translation empty or write the same word, the term stays untranslated. Glossaries are stored in
`config.json`.

## Performance settings
| Setting | What it does | For weak PCs |
|---|---|---|
| Scan interval | How often (ms) the screen is read | 1500 ms |
| OCR upscaling | The image is enlarged before OCR (better quality for small text) | 1.0x |
| Stability | How many scans the text must stay the same before translating (waits for text animations) | 1 |
| Change threshold | OCR is skipped if the screen changed less than this | 6 |
| OCR CPU cores | Cores Tesseract may use | 1 |

## Tips
- The overlay works best when the game runs in **borderless windowed (fullscreen windowed)** mode; some games
  hide overlays in exclusive fullscreen.
- In some games you may need to run the app as administrator for global hotkeys.

## Files
`main.py` control panel · `overlay.py` translation windows · `selector.py` block selector ·
`ocr_engine.py` OCR + block clustering · `auto_mode.py` auto mode (change map, dialogue lock) ·
`win_ocr.py` Windows OCR · `translator.py` translation engines · `worker.py` background loop ·
`capture.py` screen capture · `languages.py` languages and profiles · `glossary.py` / `glossary_dialog.py` glossary ·
`theme.py` UI theme · `settings.py` config

## Building the Windows .exe and installer

### Option 1: GitHub Actions (recommended, nothing to install)
1. On GitHub, open **Releases → Draft a new release**, type a tag like `v1.1.0` (or `V1.1.0`) and publish.
2. GitHub builds on Windows, bundles Tesseract and the OCR models of all 29 languages, and attaches these to the
   release:
   - `GameTranslatorAI-Setup-1.1.0.exe` (setup wizard with a desktop shortcut)
   - `GameTranslatorAI-Portable-1.1.0.zip` (runs without installing)
3. To try a build without a release: Actions tab → "Windows build" → **Run workflow**. The files appear under
   that run's "Artifacts".

### Option 2: On your own Windows PC
```powershell
choco install tesseract innosetup -y
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```
The output is in `dist\installer\` and `dist\`.

### Notes
- Users don't need to install Python or Tesseract; everything is in the package.
- When running as an .exe, settings are stored in `%APPDATA%\GameTranslatorAI\config.json`. Settings from the
  first (Turkish-named) 1.0.0 build are imported automatically on first start.
- To change the version, update `VERSION` in `settings.py` and the tag.
- Windows SmartScreen may show an "Unknown publisher" warning for unsigned .exe files; open it with
  "More info → Run anyway". Removing the warning completely requires a code signing certificate.
- For itch.io, upload the installer .exe or the portable zip from Releases.

## Roadmap
- [x] Game window / monitor selection
- [x] Real-time screen capture
- [x] OCR text extraction (Tesseract, smart block clustering)
- [x] Desktop control panel
- [x] AI translation (Claude) + free Google Translate
- [x] Translation context memory (Claude sees recent lines, names stay consistent)
- [x] Translation cache
- [x] Real-time translation overlay on top of the game
- [x] Multiple source and target languages (29 languages)
- [x] Windows .exe, setup wizard and automatic Release
- [x] Auto mode: finds text without a box, translates in place, Windows OCR
- [x] Per-game glossary ("original → translation" list per game)

## Legacy prototype
The Tkinter + EasyOCR prototype from the first version of the repo lives in `legacy/` (its history is kept).
The new app replaces it; `legacy/` is not part of the package.

## License
See the `LICENSE` file.
