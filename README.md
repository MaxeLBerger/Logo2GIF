> **Archiviert — abgelöst durch [assetkit](https://github.com/MaxeLBerger/assetkit).**
>
> Diese Funktion steckt jetzt in `assetkit gif`. Das Repo hier bleibt als Historie
> stehen und wird nicht mehr gepflegt.
>
> ```bash
> assetkit clean logo.png            # freistellen (war: die SpriteCleaner-Anbindung hier)
> assetkit gif logo_no_bg.png        # 60 Frames Hue-Rotation -> GIF
> ```
>
> Der Unterschied: `assetkit gif` bringt keine eigene Freistell-Kopie mehr mit, sondern
> setzt auf `assetkit clean` auf — und weigert sich bei einem Bild, das den Alpha-Preflight
> nicht besteht, statt ein GIF aus einem nicht freigestellten Logo zu bauen.

# Logo2GIF

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

Transform your logos into mesmerizing rainbow-animated GIFs! 🌈

**Logo2GIF** is a CLI tool and web application that:

1. Cleans a sprite (background removal) using SpriteCleaner (preferred) or `rembg`.
2. Generates 60 PNG frames with smooth hue rotation (rainbow).
3. Builds an animated GIF from those 60 frames.

## Features

- 🎨 **Automatic background removal** - Uses AI-powered background removal
- 🌈 **Rainbow hue rotation** - Creates smooth color-cycling animations
- 🖼️ **High-quality output** - Generates individual PNG frames and optimized GIFs
- 🌐 **Web UI** - Beautiful drag-and-drop interface for easy use
- 📦 **Batch processing** - Process multiple images via CLI
- 📜 **Job history** - Keep track of all your generated animations

## Setup (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\pip install -e .
```

## Usage

### Run full pipeline

```powershell
.\.venv\Scripts\logo2gif -i path\to\input.png -o .\out
```

Outputs:

- `out\cleaned.png`
- `out\frames\frame_000.png` ... `out\frames\frame_059.png`
- `out\out.gif`

## Web UI

Run a simple local UI to upload a PNG, adjust speed (FPS), and download the outputs:

```powershell
.\.venv\Scripts\logo2gif-web
```

Then open `http://127.0.0.1:8000`.

The UI also includes a `History` page that lists previously generated GIFs.

### Persistence (for deploy)

By default, the web UI stores outputs under `./logo2gif_data/jobs/`.

To customize this (recommended in production), set `LOGO2GIF_DATA_DIR` or pass `--data-dir`:

```powershell
$env:LOGO2GIF_DATA_DIR = "C:\\path\\to\\logo2gif_data"
.\.venv\Scripts\logo2gif-web
```

```powershell
.\.venv\Scripts\logo2gif-web --data-dir "C:\\path\\to\\logo2gif_data"
```

### If SpriteCleaner is present

If you have a local checkout of `SpriteCleaner`, point the tool at it:

```powershell
.\.venv\Scripts\logo2gif -i input.png -o .\out --spritecleaner-path ..\SpriteCleaner
```

The tool will look for `remove_background.py` inside that folder.

### Skip cleaning (debug)

```powershell
.\.venv\Scripts\logo2gif -i already_clean.png -o .\out --skip-clean
```

## Options

| Option | Description | Default |
|--------|-------------|---------|
| `--frames` | Number of PNG frames to generate | 60 |
| `--duration-ms` | GIF frame duration in milliseconds | 80 |
| `--fps` | Frames per second (alternative to `--duration-ms`) | - |
| `--loop` | GIF loop count (0 = infinite) | 0 |
| `--model` | Background removal model name | `u2net` |
| `--skip-clean` | Skip background removal | False |
| `--gif-name` | Output GIF filename | `out.gif` |

## Contributing

Contributions are welcome! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
