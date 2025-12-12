"""Web server entry point for Logo2GIF.

This module provides the CLI entry point for starting the web UI server.
The actual web application is defined in webapp.py.

Usage:
    logo2gif-web
    logo2gif-web --host 0.0.0.0 --port 8080
    logo2gif-web --data-dir /path/to/storage
"""

from __future__ import annotations

import argparse
import os


def build_parser() -> argparse.ArgumentParser:
    """Build and return the argument parser for the web server CLI.
    
    Returns:
        argparse.ArgumentParser: Configured argument parser with server options.
    """
    p = argparse.ArgumentParser(prog="logo2gif-web", description="Run the Logo2GIF local web UI")
    p.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    p.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000)")
    p.add_argument("--reload", action="store_true", help="Auto-reload on code changes")
    p.add_argument(
        "--data-dir",
        default=None,
        help="Folder to store generated jobs/history (overrides LOGO2GIF_DATA_DIR env var)",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    """Run the Logo2GIF web server.
    
    Starts a uvicorn server hosting the FastAPI web application.
    
    Args:
        argv: Command-line arguments. If None, uses sys.argv.
    
    Returns:
        int: Exit code (0 for success).
    """
    args = build_parser().parse_args(argv)
    if args.data_dir:
        os.environ["LOGO2GIF_DATA_DIR"] = args.data_dir
    import uvicorn

    uvicorn.run(
        "logo2gif.webapp:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0
