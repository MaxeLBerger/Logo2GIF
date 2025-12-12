"""Background removal utilities for sprite cleaning.

This module provides functions for removing backgrounds from images,
with support for both SpriteCleaner (if available) and rembg as fallback.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _find_spritecleaner_script(spritecleaner_path: Path | None) -> Path | None:
    """Locate the SpriteCleaner remove_background.py script.
    
    Searches in multiple locations for the SpriteCleaner script:
    1. The provided path (if given)
    2. Current working directory
    3. SpriteCleaner subdirectory
    4. vendor/SpriteCleaner subdirectory
    
    Args:
        spritecleaner_path: Optional explicit path to SpriteCleaner.
    
    Returns:
        Path to the script if found, None otherwise.
    """
    candidates: list[Path] = []

    if spritecleaner_path:
        if spritecleaner_path.is_file():
            candidates.append(spritecleaner_path)
        else:
            candidates.append(spritecleaner_path / "remove_background.py")

    cwd = Path.cwd()
    candidates.extend(
        [
            cwd / "remove_background.py",
            cwd / "SpriteCleaner" / "remove_background.py",
            cwd / "vendor" / "SpriteCleaner" / "remove_background.py",
        ]
    )

    for c in candidates:
        if c.exists() and c.is_file() and c.name.lower() == "remove_background.py":
            return c
    return None


def clean_sprite(
    *, 
    input_path: Path, 
    output_path: Path, 
    model: str, 
    spritecleaner_path: Path | None
) -> None:
    """Remove background from an image.
    
    Uses SpriteCleaner if available, otherwise falls back to rembg.
    The output image will have a transparent background.
    
    Args:
        input_path: Path to the input image.
        output_path: Path where the cleaned image will be saved.
        model: Background removal model name (e.g., "u2net").
        spritecleaner_path: Optional path to SpriteCleaner installation.
    
    Raises:
        RuntimeError: If neither SpriteCleaner nor rembg is available.
        subprocess.CalledProcessError: If SpriteCleaner execution fails.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)

    script = _find_spritecleaner_script(spritecleaner_path)
    if script is not None:
        cmd = [sys.executable, str(script), "-i", str(input_path), "-o", str(output_path), "-m", model]
        subprocess.run(cmd, check=True)
        return

    try:
        from PIL import Image
        from rembg import new_session, remove
    except Exception as e:  # pragma: no cover
        raise RuntimeError(
            "Could not find SpriteCleaner remove_background.py and rembg is not importable. "
            "Install dependencies (requirements.txt) or pass --spritecleaner-path."
        ) from e

    session = new_session(model)
    with Image.open(input_path) as im:
        out = remove(im, session=session)
        out.save(output_path)
