"""
Logo2GIF - Transform logos into rainbow animated GIFs.

A CLI tool and web application that:
1. Cleans sprites (background removal) using SpriteCleaner or rembg
2. Generates smooth hue-rotated PNG frames
3. Builds animated GIFs from the frames

Example:
    >>> from logo2gif.pipeline import run_pipeline
    >>> from pathlib import Path
    >>> outputs = run_pipeline(
    ...     input_path=Path("logo.png"),
    ...     output_dir=Path("./output"),
    ...     frames=60,
    ...     duration_ms=80,
    ...     loop=0,
    ...     model="u2net",
    ...     spritecleaner_path=None,
    ...     skip_clean=False,
    ...     gif_name="rainbow.gif",
    ... )
"""

__all__ = ["__version__"]

__version__ = "0.1.0"
