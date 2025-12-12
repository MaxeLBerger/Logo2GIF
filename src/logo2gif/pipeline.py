"""Core pipeline for Logo2GIF processing.

This module contains the main processing pipeline that:
1. Cleans the input image (background removal)
2. Generates hue-rotated rainbow frames
3. Combines frames into an animated GIF
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .rainbow import generate_rainbow_frames
from .spritecleaner import clean_sprite


@dataclass(frozen=True)
class PipelineOutputs:
    """Container for pipeline output file paths.
    
    Attributes:
        cleaned_png: Path to the cleaned (background-removed) PNG.
        frames_dir: Path to the directory containing individual frames.
        gif_path: Path to the final animated GIF.
    """
    cleaned_png: Path
    frames_dir: Path
    gif_path: Path


def run_pipeline(
    *,
    input_path: Path,
    output_dir: Path,
    frames: int,
    duration_ms: int,
    loop: int,
    model: str,
    spritecleaner_path: Path | None,
    skip_clean: bool,
    gif_name: str,
) -> PipelineOutputs:
    """Run the complete Logo2GIF processing pipeline.
    
    This function orchestrates the entire conversion process:
    1. Validates input parameters
    2. Optionally removes background from the input image
    3. Generates hue-rotated frames for rainbow effect
    4. Combines frames into an animated GIF
    
    Args:
        input_path: Path to the input PNG image.
        output_dir: Directory where outputs will be saved.
        frames: Number of frames to generate (controls smoothness).
        duration_ms: Duration of each frame in milliseconds.
        loop: GIF loop count (0 = infinite loop).
        model: Background removal model name (e.g., "u2net").
        spritecleaner_path: Optional path to SpriteCleaner installation.
        skip_clean: If True, skip background removal step.
        gif_name: Filename for the output GIF.
    
    Returns:
        PipelineOutputs: Paths to all generated output files.
    
    Raises:
        ValueError: If frames <= 0, duration_ms < 0, or loop < 0.
        FileNotFoundError: If input_path doesn't exist.
        RuntimeError: If no frames were generated.
    """
    if frames <= 0:
        raise ValueError("--frames must be > 0")
    if duration_ms < 0:
        raise ValueError("--duration-ms must be >= 0")
    if loop < 0:
        raise ValueError("--loop must be >= 0")

    if not input_path.exists():
        raise FileNotFoundError(f"Input not found: {input_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    cleaned_path = output_dir / "cleaned.png"
    frames_dir = output_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    gif_path = output_dir / gif_name

    if skip_clean:
        with Image.open(input_path) as im:
            im.convert("RGBA").save(cleaned_path)
        cleaned_source = cleaned_path
    else:
        clean_sprite(
            input_path=input_path,
            output_path=cleaned_path,
            model=model,
            spritecleaner_path=spritecleaner_path,
        )
        cleaned_source = cleaned_path

    with Image.open(cleaned_source) as im:
        im_rgba = im.convert("RGBA")
        frame_paths = generate_rainbow_frames(
            image=im_rgba,
            output_dir=frames_dir,
            frames=frames,
        )

    # GIF
    images: list[Image.Image] = []
    for p in frame_paths:
        with Image.open(p) as fr:
            images.append(fr.convert("RGBA"))

    if not images:
        raise RuntimeError("No frames generated")

    images[0].save(
        gif_path,
        save_all=True,
        append_images=images[1:],
        duration=duration_ms,
        loop=loop,
        disposal=2,
        optimize=False,
    )

    return PipelineOutputs(cleaned_png=cleaned_path, frames_dir=frames_dir, gif_path=gif_path)
