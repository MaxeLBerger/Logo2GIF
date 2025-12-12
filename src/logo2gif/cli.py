"""Command-line interface for Logo2GIF.

This module provides the CLI entry point for the logo2gif command,
allowing users to convert logos to rainbow-animated GIFs from the terminal.

Usage:
    logo2gif -i input.png -o ./output
    logo2gif -i input.png -o ./output --fps 12 --frames 120
"""

from __future__ import annotations

import argparse
from pathlib import Path

from .pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    """Build and return the argument parser for the CLI.
    
    Returns:
        argparse.ArgumentParser: Configured argument parser with all CLI options.
    """
    parser = argparse.ArgumentParser(
        prog="logo2gif",
        description=(
            "Clean a sprite (background removal), generate hue-rotated PNG frames, and export a GIF."
        ),
    )

    parser.add_argument("-i", "--input", required=True, help="Input PNG path")
    parser.add_argument(
        "-o",
        "--output",
        required=True,
        help="Output folder (will contain cleaned.png, frames/, and out.gif)",
    )

    parser.add_argument(
        "--frames",
        type=int,
        default=60,
        help="Number of PNG frames to generate (default: 60)",
    )
    parser.add_argument(
        "--duration-ms",
        type=int,
        default=80,
        help="GIF frame duration in milliseconds (default: 80)",
    )
    parser.add_argument(
        "--fps",
        type=float,
        default=None,
        help="Alternative to --duration-ms. Frames per second for the GIF (e.g. 12.5).",
    )
    parser.add_argument(
        "--loop",
        type=int,
        default=0,
        help="GIF loop count, 0 = infinite (default: 0)",
    )
    parser.add_argument(
        "--model",
        default="u2net",
        help="SpriteCleaner/rembg model (default: u2net)",
    )
    parser.add_argument(
        "--spritecleaner-path",
        default=None,
        help="Path to SpriteCleaner folder or remove_background.py (optional)",
    )
    parser.add_argument(
        "--skip-clean",
        action="store_true",
        help="Skip background removal; treat input as already cleaned",
    )
    parser.add_argument(
        "--gif-name",
        default="out.gif",
        help="Output GIF filename within output folder (default: out.gif)",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the Logo2GIF CLI.
    
    Args:
        argv: Command-line arguments. If None, uses sys.argv.
    
    Returns:
        int: Exit code (0 for success).
    
    Raises:
        SystemExit: If --fps is <= 0.
        FileNotFoundError: If input file doesn't exist.
        ValueError: If frame/duration/loop values are invalid.
    """
    parser = build_parser()
    args = parser.parse_args(argv)

    input_path = Path(args.input)
    output_dir = Path(args.output)
    spritecleaner_path = Path(args.spritecleaner_path) if args.spritecleaner_path else None

    duration_ms = args.duration_ms
    if args.fps is not None:
        if args.fps <= 0:
            raise SystemExit("--fps must be > 0")
        duration_ms = int(round(1000.0 / float(args.fps)))

    run_pipeline(
        input_path=input_path,
        output_dir=output_dir,
        frames=args.frames,
        duration_ms=duration_ms,
        loop=args.loop,
        model=args.model,
        spritecleaner_path=spritecleaner_path,
        skip_clean=args.skip_clean,
        gif_name=args.gif_name,
    )
    return 0
