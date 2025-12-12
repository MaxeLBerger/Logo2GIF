# Contributing to Logo2GIF

Thank you for your interest in contributing to Logo2GIF! This document provides guidelines and instructions for contributing.

## Getting Started

### Prerequisites

- Python 3.10 or higher
- Git

### Development Setup

1. Clone the repository:
   `powershell
   git clone https://github.com/MaximilianHaak/Logo2GIF.git
   cd Logo2GIF
   `

2. Create and activate a virtual environment:
   `powershell
   python -m venv .venv
   .\.venv\Scripts\activate
   `

3. Install dependencies:
   `powershell
   pip install --upgrade pip
   pip install -r requirements.txt
   pip install -e .
   `

4. Run the CLI:
   `powershell
   logo2gif -i sample_input.png -o ./output
   `

5. Run the web UI:
   `powershell
   logo2gif-web
   `

## Code Style

- Follow [PEP 8](https://pep8.org/) style guidelines
- Use type hints for all function signatures
- Add docstrings to all public functions and classes
- Use rom __future__ import annotations for modern type hints

## Making Changes

1. Create a new branch for your feature or fix:
   `powershell
   git checkout -b feature/your-feature-name
   `

2. Make your changes and ensure all code is properly documented

3. Test your changes locally

4. Commit your changes with clear, descriptive messages:
   `powershell
   git commit -m "Add feature: description of changes"
   `

5. Push to your branch and create a Pull Request

## Project Structure

`
Logo2GIF/
 src/logo2gif/        # Main package
    __init__.py      # Package metadata
    cli.py           # Command-line interface
    pipeline.py      # Core processing pipeline
    rainbow.py       # Hue rotation utilities
    spritecleaner.py # Background removal
    web.py           # Web server entry point
    webapp.py        # FastAPI application
 scripts/             # Utility scripts
 pyproject.toml       # Project configuration
 requirements.txt     # Dependencies
 README.md            # Documentation
`

## Reporting Issues

When reporting issues, please include:
- A clear description of the problem
- Steps to reproduce the issue
- Expected vs actual behavior
- Python version and operating system
- Any relevant error messages or logs

## License

By contributing to Logo2GIF, you agree that your contributions will be licensed under the MIT License.
