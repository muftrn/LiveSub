# LiveSub

**Live translated subtitles for any game, on your phone.**
LiveSub reads the subtitles a game already shows, translates them, and puts them on your phone or tablet in real time. No console access, no mods, no cheats: it only looks at the picture.

> *Playing a game that has no subtitles in your language? Turn on English subtitles, put your phone next to the TV, and read them in Turkish, Portuguese, Spanish, Arabic...*

![LiveSub demo: English subtitles in a game on the left, live Turkish translation on a phone on the right](docs/demo.gif)

<sub>Recorded with the real pipeline (OCR → translation → phone page) using the built-in demo scene. Regenerate it with `python scripts/record_demo.py`.</sub>

## How it works

```
Console / PC / emulator ──► picture ──► LiveSub on your PC
                                         1. crop the subtitle area
                                         2. read the text (OCR, offline)
                                         3. wait until the line is stable
                                         4. translate (offline by default)
                                                 │  your Wi-Fi
                                                 ▼
                                Phone / tablet browser: big, readable subtitles
```

- **Nothing touches the console.** LiveSub only sees the video signal, so there is no ban risk.
- **Free and offline by default.** OCR (RapidOCR / PaddleOCR models) and translation (Helsinki-NLP OPUS-MT) run on your own CPU. No account, no API key.
- **No app to install on the phone.** Open the address it prints (or scan the QR code).
- **Fast on modest hardware.** About 1 second from subtitle on screen to translation on the phone, tested on a 2017 laptop CPU (i7-8550U) without a usable GPU.

## Quick start

### Windows, no terminal needed

1. Install [Python 3.11](https://www.python.org/downloads/) and tick **"Add python.exe to PATH"** in the installer.
2. [Download LiveSub as a ZIP](https://github.com/muftrn/LiveSub/archive/refs/heads/main.zip) and extract it.
3. Double-click **`install.bat`** (one time, takes a few minutes).
4. Double-click **`start.bat`** and pick *Try the demo* or *Start live subtitles*.

### Manual install

Requires Python 3.10+ on Windows (macOS/Linux should work but are untested).

```bash
git clone https://github.com/muftrn/LiveSub.git
cd LiveSub
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -e .
```

**Try it without a game** (opens a fake game window):

```bash
livesub demo
```

Open the printed address on your phone. The first run downloads the translation model (~300 MB, once).

**Use it with a real game:**

```bash
livesub run --from en --to tr
```

The first time, a full-screen picker opens: drag a box around where the subtitles appear and press Enter. The area is remembered; use `--reselect` to pick it again.

## Getting the game picture onto your PC

| Setup | What you need | `--source` |
|---|---|---|
| **PC game or emulator** (RPCS3, Ryujinx, PCSX2, Dolphin, ...) | Nothing extra | `screen` (default; `screen:2` for a second monitor) |
| **Console + HDMI capture card** with passthrough | Capture card (console → card → TV, card → PC via USB) | `device:0`, or show the card's preview window and use `screen` |
| **Console via OBS** | OBS showing the capture, with *Start Virtual Camera* | `device:N` (the OBS Virtual Camera index) |

> PS5: capture cards only get a picture after turning off **Settings → System → HDMI → Enable HDCP**. This is an official setting.

## Options

```
livesub run [--from en] [--to tr] [--source screen|screen:N|device:N]
            [--translator opus|argos|deepl|none] [--port 8765] [--interval 0.25] [--reselect]
livesub select     # only pick the subtitle area
livesub demo       # fake game window; --headless renders frames in memory instead
```

| Translator | Cost | Quality | Notes |
|---|---|---|---|
| `opus` (default) | Free, offline | Good | Helsinki-NLP OPUS-MT. Covers many pairs from English. |
| `deepl` | Free up to 500,000 characters/month, paid beyond | Best | Needs a DeepL API key, see below |
| `argos` | Free, offline | Fair | Lighter: `pip install -e ".[argos]"` |
| `none` | - | - | Shows the recognised text untranslated (useful for testing OCR) |

Settings are stored in `~/.livesub/config.json`.

### Better translations with DeepL (optional)

The offline model is good, but it sometimes misses the meaning of short or idiomatic lines. If you want the best quality:

1. Create a key at [deepl.com/pro-api](https://www.deepl.com/pro-api). The **DeepL API Free** plan covers 500,000 characters a month, which is many hours of dialogue. Choose a paid plan only if you need more.
2. Run once with your key. It is saved to your local config, so next time `--translator deepl` is enough:

   ```bash
   livesub run --translator deepl --deepl-key YOUR_KEY
   ```

   You can also set the `DEEPL_API_KEY` environment variable instead. LiveSub checks the key at startup and shows how much of the monthly quota is used. Repeated lines are cached and only sent once.

Your key stays on your computer and is only sent to DeepL. Subtitle text goes to DeepL's servers only when you choose this option.

## Tips

- Turn **on** the game's subtitles, and pick the largest subtitle size it offers.
- Select a tight box around the subtitle area. Avoid HUD elements like health bars.
- If your phone can't connect, allow Python through Windows Firewall for **private** networks and make sure both devices are on the same Wi-Fi.
- Turn off auto-lock on the phone while playing.

## Roadmap

- [ ] Speech recognition (Whisper) for games without subtitles
- [ ] Per-game profiles (subtitle area, glossary for character names)
- [ ] Optional overlay on the PC screen
- [ ] One-click Windows build (.exe)
- [ ] OCR models for Japanese/Chinese/Korean source text

Contributions are welcome. Open an issue with the game, the language pair, and a screenshot of the subtitle area.

## How it stays accurate

Subtitles flicker, fade in and type out letter by letter, so LiveSub:
1. skips OCR when the subtitle area has not changed,
2. finds text rows with fast image processing and reads each row in one piece (more accurate than splitting it into boxes),
3. only sends a line after it has been read the same way twice, and clears it when the area stays empty,
4. translates sentence by sentence and caches repeated lines.

## Türkçe

LiveSub, oyunun ekranda gösterdiği İngilizce altyazıyı okuyup Türkçeye çevirir ve telefonunda ya da tabletinde canlı gösterir. Konsola hiçbir şey bağlanmaz, oyun değiştirilmez. Kurulumdan sonra `livesub run --from en --to tr` komutunu çalıştır, altyazı alanını seç ve ekranda yazan adresi telefonda aç.

## License

MIT
