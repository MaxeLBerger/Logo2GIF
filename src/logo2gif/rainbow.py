"""Rainbow hue rotation utilities for image processing.

This module provides functions for generating rainbow-effect frames
by rotating the hue of an image through the color spectrum.
Uses efficient NumPy-based HSV color space transformations.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image


def _rgb_to_hsv(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Convert RGB color values to HSV.
    
    Args:
        rgb: NumPy array of shape (..., 3) with RGB values in [0, 1].
    
    Returns:
        Tuple of (H, S, V) arrays, each with values in [0, 1].
    """
    r = rgb[..., 0]
    g = rgb[..., 1]
    b = rgb[..., 2]

    maxc = np.maximum(np.maximum(r, g), b)
    minc = np.minimum(np.minimum(r, g), b)
    v = maxc

    delta = maxc - minc
    s = np.where(maxc == 0, 0.0, delta / np.where(maxc == 0, 1.0, maxc))

    h = np.zeros_like(maxc)
    mask = delta != 0
    rc = (maxc - r) / np.where(mask, delta, 1.0)
    gc = (maxc - g) / np.where(mask, delta, 1.0)
    bc = (maxc - b) / np.where(mask, delta, 1.0)

    h = np.where(mask & (r == maxc), (bc - gc), h)
    h = np.where(mask & (g == maxc), 2.0 + (rc - bc), h)
    h = np.where(mask & (b == maxc), 4.0 + (gc - rc), h)
    h = (h / 6.0) % 1.0

    return h, s, v


def _hsv_to_rgb(h: np.ndarray, s: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Convert HSV color values to RGB.
    
    Args:
        h: Hue array with values in [0, 1].
        s: Saturation array with values in [0, 1].
        v: Value array with values in [0, 1].
    
    Returns:
        NumPy array of shape (..., 3) with RGB values in [0, 1].
    """
    h6 = h * 6.0
    i = np.floor(h6).astype(np.int32)
    f = h6 - i

    p = v * (1.0 - s)
    q = v * (1.0 - f * s)
    t = v * (1.0 - (1.0 - f) * s)

    i = i % 6

    r = np.select([i == 0, i == 1, i == 2, i == 3, i == 4, i == 5], [v, q, p, p, t, v])
    g = np.select([i == 0, i == 1, i == 2, i == 3, i == 4, i == 5], [t, v, v, q, p, p])
    b = np.select([i == 0, i == 1, i == 2, i == 3, i == 4, i == 5], [p, p, t, v, v, q])

    return np.stack([r, g, b], axis=-1)


def hue_rotate_rgba(image: Image.Image, *, hue_shift: float) -> Image.Image:
    """Rotate the hue of an RGBA image.
    
    Shifts all colors in the image by the specified amount while preserving
    saturation, value, and alpha channel.
    
    Args:
        image: PIL Image to process (will be converted to RGBA if needed).
        hue_shift: Amount to shift hue, in [0, 1] where 1 = full rotation.
    
    Returns:
        New PIL Image with rotated hue.
    """
    if image.mode != "RGBA":
        image = image.convert("RGBA")

    arr = np.asarray(image).astype(np.float32) / 255.0
    rgb = arr[..., :3]
    alpha = arr[..., 3:4]

    h, s, v = _rgb_to_hsv(rgb)
    h = (h + float(hue_shift)) % 1.0
    rgb2 = _hsv_to_rgb(h, s, v)

    out = np.concatenate([rgb2, alpha], axis=-1)
    out_u8 = np.clip(out * 255.0 + 0.5, 0, 255).astype(np.uint8)
    return Image.fromarray(out_u8, mode="RGBA")


def generate_rainbow_frames(*, image: Image.Image, output_dir: Path, frames: int) -> list[Path]:
    """Generate a sequence of hue-rotated frames for rainbow animation.
    
    Creates `frames` images, each with a progressively shifted hue to create
    a smooth rainbow cycle when animated.
    
    Args:
        image: Source PIL Image to use as base for all frames.
        output_dir: Directory where frame PNGs will be saved.
        frames: Number of frames to generate (higher = smoother animation).
    
    Returns:
        List of Paths to the generated frame files (frame_000.png, etc.).
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []

    for i in range(frames):
        shift = i / float(frames)
        frame = hue_rotate_rgba(image, hue_shift=shift)
        out_path = output_dir / f"frame_{i:03d}.png"
        frame.save(out_path)
        paths.append(out_path)

    return paths
