"""FastAPI web application for Logo2GIF.

This module defines the web UI and API endpoints for uploading images,
generating rainbow GIFs, and downloading results.

The application provides:
- Upload page with drag-and-drop support
- Real-time GIF generation
- Job history and result viewing
- Download endpoints for GIF, cleaned PNG, and frame archives
"""

from __future__ import annotations

import json
import os
import shutil
import time
import uuid
import zipfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from .pipeline import run_pipeline


# =============================================================================
# Constants
# =============================================================================

MAX_UPLOAD_BYTES = 25 * 1024 * 1024  # 25MB max file upload size
DEFAULT_HISTORY_LIMIT = 60  # Number of jobs to show in history


# =============================================================================
# Application Setup
# =============================================================================

app = FastAPI(title="Logo2GIF")


# =============================================================================
# Job Storage Utilities
# =============================================================================


def _jobs_root() -> Path:
    """Get the root directory for job storage.
    
    Uses LOGO2GIF_DATA_DIR environment variable if set,
    otherwise defaults to ./logo2gif_data/jobs.
    
    Returns:
        Path to the jobs directory (created if needed).
    """
    configured = os.environ.get("LOGO2GIF_DATA_DIR")
    if configured:
        base = Path(configured)
    else:
        # Default to a local writable folder (better than OS temp for deployments).
        base = Path.cwd() / "logo2gif_data"
    root = base / "jobs"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _history_path() -> Path:
    """Get the path to the history JSONL file."""
    return _jobs_root() / "history.jsonl"


def _job_dir(job_id: str) -> Path:
    """Get the directory for a specific job.
    
    Args:
        job_id: Hex string job identifier.
    
    Returns:
        Path to the job's directory.
    
    Raises:
        HTTPException: If job_id is invalid (not hex).
    """
    if not job_id or any(c not in "0123456789abcdef" for c in job_id.lower()):
        raise HTTPException(status_code=404, detail="Job not found")
    return _jobs_root() / job_id


def _manifest_path(job_id: str) -> Path:
    """Get the path to a job's manifest JSON file."""
    return _job_dir(job_id) / "manifest.json"


def _write_manifest(job_id: str, data: dict) -> None:
    """Write job metadata to manifest file."""
    p = _manifest_path(job_id)
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _read_manifest(job_id: str) -> dict:
    """Read job metadata from manifest file.
    
    Raises:
        HTTPException: If job not found or manifest is corrupt.
    """
    p = _manifest_path(job_id)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Job not found")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Corrupt job manifest: {e}")


def _append_history(entry: dict) -> None:
    """Append an entry to the history log file."""
    p = _history_path()
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _list_jobs(limit: int = DEFAULT_HISTORY_LIMIT) -> list[dict]:
    """List recent jobs, sorted by creation time (newest first).
    
    Args:
        limit: Maximum number of jobs to return.
    
    Returns:
        List of job manifest dictionaries.
    """
    root = _jobs_root()
    manifests: list[tuple[float, dict]] = []
    for d in root.iterdir():
        if not d.is_dir():
            continue
        mp = d / "manifest.json"
        if not mp.exists():
            continue
        try:
            m = json.loads(mp.read_text(encoding="utf-8"))
        except Exception:
            continue
        created_ts = float(m.get("created_at_ts") or 0.0)
        if created_ts <= 0:
            try:
                created_ts = mp.stat().st_mtime
            except Exception:
                created_ts = 0.0
        manifests.append((created_ts, m))

    manifests.sort(key=lambda x: x[0], reverse=True)
    return [m for _, m in manifests[: max(1, int(limit))]]


def _zip_frames(*, frames_dir: Path, zip_path: Path) -> None:
    """Create a ZIP archive of all frame PNG files.
    
    Args:
        frames_dir: Directory containing frame_*.png files.
        zip_path: Path where the ZIP file will be created.
    
    Raises:
        FileNotFoundError: If frames_dir doesn't exist.
    """
    if not frames_dir.exists():
        raise FileNotFoundError(f"Frames dir not found: {frames_dir}")
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(frames_dir.glob("*.png")):
            zf.write(p, arcname=p.name)


# =============================================================================
# HTML Utilities
# =============================================================================


def _fmt_int(v: int) -> str:
    """Format an integer with space-separated thousands."""
    return f"{v:,}".replace(",", " ")


def _escape_html(value: str) -> str:
    """Escape special HTML characters to prevent XSS."""
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _html_page(*, title: str, body: str) -> str:
    """Wrap body content in the full HTML page template.
    
    Args:
        title: Page title for the browser tab.
        body: HTML content to place in the page body.
    
    Returns:
        Complete HTML page as a string.
    """
    page = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>__LOGO2GIF_TITLE__</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
  <style>
    :root {
      --bg: #0a0a0f;
      --surface: rgba(255,255,255,0.03);
      --surface-hover: rgba(255,255,255,0.06);
      --border: rgba(255,255,255,0.08);
      --border-hover: rgba(255,255,255,0.15);
      --text: #f5f5f7;
      --text-muted: rgba(255,255,255,0.6);
      --text-dim: rgba(255,255,255,0.4);
      --accent: #6366f1;
      --accent-light: #818cf8;
      --accent-glow: rgba(99,102,241,0.4);
      --success: #22c55e;
      --error: #ef4444;
      --gradient-1: linear-gradient(135deg, #6366f1 0%, #a855f7 50%, #ec4899 100%);
      --gradient-2: linear-gradient(135deg, #3b82f6 0%, #8b5cf6 100%);
    }

    * {
      margin: 0;
      padding: 0;
      box-sizing: border-box;
    }

    body {
      font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
      background: var(--bg);
      color: var(--text);
      min-height: 100vh;
      overflow-x: hidden;
    }

    /* Animated background */
    .bg-effects {
      position: fixed;
      inset: 0;
      z-index: 0;
      overflow: hidden;
      pointer-events: none;
    }
    .bg-effects::before {
      content: '';
      position: absolute;
      top: -50%;
      left: -50%;
      width: 200%;
      height: 200%;
      background: radial-gradient(circle at 20% 20%, rgba(99,102,241,0.15) 0%, transparent 40%),
                  radial-gradient(circle at 80% 80%, rgba(168,85,247,0.12) 0%, transparent 40%),
                  radial-gradient(circle at 40% 70%, rgba(236,72,153,0.08) 0%, transparent 30%);
      animation: bgMove 20s ease-in-out infinite;
    }
    @keyframes bgMove {
      0%, 100% { transform: translate(0, 0) rotate(0deg); }
      25% { transform: translate(2%, 1%) rotate(1deg); }
      50% { transform: translate(-1%, 2%) rotate(-1deg); }
      75% { transform: translate(1%, -1%) rotate(0.5deg); }
    }

    /* Grid pattern overlay */
    .bg-grid {
      position: fixed;
      inset: 0;
      z-index: 0;
      background-image: 
        linear-gradient(rgba(255,255,255,0.02) 1px, transparent 1px),
        linear-gradient(90deg, rgba(255,255,255,0.02) 1px, transparent 1px);
      background-size: 60px 60px;
      pointer-events: none;
    }

    .wrap {
      position: relative;
      z-index: 1;
      max-width: 1000px;
      margin: 0 auto;
      padding: 40px 24px 80px;
    }

    /* Header */
    .header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 48px;
      animation: fadeInDown 0.6s ease-out;
    }
    @keyframes fadeInDown {
      from { opacity: 0; transform: translateY(-20px); }
      to { opacity: 1; transform: translateY(0); }
    }

    .logo {
      display: flex;
      align-items: center;
      gap: 12px;
    }
    .logo-icon {
      width: 42px;
      height: 42px;
      background: var(--gradient-1);
      border-radius: 12px;
      display: grid;
      place-items: center;
      font-size: 20px;
      box-shadow: 0 4px 20px var(--accent-glow);
      animation: pulse 3s ease-in-out infinite;
    }
    @keyframes pulse {
      0%, 100% { box-shadow: 0 4px 20px var(--accent-glow); }
      50% { box-shadow: 0 4px 30px var(--accent-glow), 0 0 40px rgba(99,102,241,0.2); }
    }
    .logo h1 {
      font-size: 24px;
      font-weight: 700;
      letter-spacing: -0.02em;
      background: var(--gradient-1);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      background-clip: text;
    }

    .nav-link {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 10px 18px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      color: var(--text-muted);
      text-decoration: none;
      font-size: 14px;
      font-weight: 500;
      transition: all 0.2s ease;
    }
    .nav-link:hover {
      background: var(--surface-hover);
      border-color: var(--border-hover);
      color: var(--text);
      transform: translateY(-1px);
    }

    /* Subtitle */
    .subtitle {
      text-align: center;
      margin-bottom: 48px;
      animation: fadeIn 0.8s ease-out 0.2s both;
    }
    @keyframes fadeIn {
      from { opacity: 0; }
      to { opacity: 1; }
    }
    .subtitle p {
      color: var(--text-muted);
      font-size: 16px;
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 12px;
      flex-wrap: wrap;
    }
    .subtitle .step {
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    .subtitle .arrow {
      color: var(--accent-light);
      font-size: 18px;
    }

    /* Main grid */
    .main-grid {
      display: grid;
      grid-template-columns: 1.1fr 0.9fr;
      gap: 24px;
      animation: fadeInUp 0.8s ease-out 0.3s both;
    }
    @keyframes fadeInUp {
      from { opacity: 0; transform: translateY(30px); }
      to { opacity: 1; transform: translateY(0); }
    }
    @media (max-width: 800px) {
      .main-grid { grid-template-columns: 1fr; }
    }

    /* Card */
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 20px;
      padding: 28px;
      backdrop-filter: blur(20px);
      transition: all 0.3s ease;
    }
    .card:hover {
      border-color: var(--border-hover);
      box-shadow: 0 8px 40px rgba(0,0,0,0.3);
    }

    /* Drop zone */
    .dropzone {
      position: relative;
      border: 2px dashed var(--border);
      border-radius: 16px;
      padding: 48px 24px;
      text-align: center;
      cursor: pointer;
      transition: all 0.3s ease;
      background: linear-gradient(135deg, rgba(99,102,241,0.03) 0%, rgba(168,85,247,0.03) 100%);
      overflow: hidden;
    }
    .dropzone::before {
      content: '';
      position: absolute;
      inset: 0;
      background: var(--gradient-1);
      opacity: 0;
      transition: opacity 0.3s ease;
    }
    .dropzone:hover, .dropzone.drag {
      border-color: var(--accent);
      transform: translateY(-2px);
    }
    .dropzone:hover::before, .dropzone.drag::before {
      opacity: 0.05;
    }
    .dropzone-content {
      position: relative;
      z-index: 1;
    }
    .dropzone-icon {
      width: 64px;
      height: 64px;
      margin: 0 auto 16px;
      background: var(--gradient-2);
      border-radius: 16px;
      display: grid;
      place-items: center;
      font-size: 28px;
      animation: float 3s ease-in-out infinite;
    }
    @keyframes float {
      0%, 100% { transform: translateY(0); }
      50% { transform: translateY(-8px); }
    }
    .dropzone h3 {
      font-size: 16px;
      font-weight: 600;
      margin-bottom: 6px;
    }
    .dropzone p {
      color: var(--text-dim);
      font-size: 14px;
    }
    .file-name {
      margin-top: 12px;
      padding: 8px 14px;
      background: rgba(99,102,241,0.1);
      border-radius: 8px;
      font-size: 13px;
      color: var(--accent-light);
      display: none;
    }
    .file-name.show { display: inline-block; }

    /* Form controls */
    .controls {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 16px;
      margin-top: 24px;
    }
    @media (max-width: 500px) {
      .controls { grid-template-columns: 1fr; }
    }
    .control-group label {
      display: block;
      font-size: 12px;
      font-weight: 500;
      color: var(--text-muted);
      margin-bottom: 8px;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }
    .control-group input[type="number"] {
      width: 100%;
      padding: 12px 14px;
      background: rgba(0,0,0,0.3);
      border: 1px solid var(--border);
      border-radius: 10px;
      color: var(--text);
      font-size: 15px;
      font-family: inherit;
      transition: all 0.2s ease;
    }
    .control-group input[type="number"]:focus {
      outline: none;
      border-color: var(--accent);
      box-shadow: 0 0 0 3px var(--accent-glow);
    }

    /* Checkbox */
    .checkbox-wrap {
      display: flex;
      align-items: center;
      gap: 10px;
      margin-top: 20px;
      padding: 12px 16px;
      background: rgba(0,0,0,0.2);
      border-radius: 10px;
      cursor: pointer;
      transition: background 0.2s ease;
    }
    .checkbox-wrap:hover {
      background: rgba(0,0,0,0.3);
    }
    .checkbox-wrap input[type="checkbox"] {
      width: 18px;
      height: 18px;
      accent-color: var(--accent);
    }
    .checkbox-wrap span {
      font-size: 14px;
      color: var(--text-muted);
    }

    /* Submit button */
    .submit-btn {
      width: 100%;
      margin-top: 24px;
      padding: 16px 24px;
      background: var(--gradient-1);
      border: none;
      border-radius: 12px;
      color: white;
      font-size: 16px;
      font-weight: 600;
      font-family: inherit;
      cursor: pointer;
      position: relative;
      overflow: hidden;
      transition: all 0.3s ease;
    }
    .submit-btn::before {
      content: '';
      position: absolute;
      inset: 0;
      background: linear-gradient(90deg, transparent, rgba(255,255,255,0.2), transparent);
      transform: translateX(-100%);
      transition: transform 0.5s ease;
    }
    .submit-btn:hover::before {
      transform: translateX(100%);
    }
    .submit-btn:hover {
      transform: translateY(-2px);
      box-shadow: 0 8px 30px var(--accent-glow);
    }
    .submit-btn:active {
      transform: translateY(0);
    }
    .submit-btn:disabled {
      opacity: 0.6;
      cursor: not-allowed;
      transform: none;
    }
    .submit-btn:disabled::before {
      animation: shimmer 1.5s infinite;
    }
    @keyframes shimmer {
      0% { transform: translateX(-100%); }
      100% { transform: translateX(100%); }
    }

    /* Preview card */
    .preview-card {
      display: flex;
      flex-direction: column;
    }
    .preview-card h3 {
      font-size: 14px;
      font-weight: 600;
      color: var(--text-muted);
      margin-bottom: 16px;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }
    .preview-area {
      flex: 1;
      min-height: 280px;
      background: rgba(0,0,0,0.3);
      border-radius: 16px;
      display: grid;
      place-items: center;
      overflow: hidden;
      position: relative;
    }
    .preview-area img {
      width: 100%;
      height: 100%;
      object-fit: contain;
    }
    .preview-placeholder {
      text-align: center;
      color: var(--text-dim);
    }
    .preview-placeholder .icon {
      font-size: 48px;
      margin-bottom: 12px;
      opacity: 0.5;
    }
    .preview-placeholder p {
      font-size: 14px;
    }

    /* Tips */
    .tips {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 16px;
    }
    .tip {
      padding: 8px 12px;
      background: rgba(99,102,241,0.1);
      border: 1px solid rgba(99,102,241,0.2);
      border-radius: 8px;
      font-size: 12px;
      color: var(--accent-light);
    }

    /* Error */
    .error-msg {
      padding: 14px 18px;
      background: rgba(239,68,68,0.1);
      border: 1px solid rgba(239,68,68,0.3);
      border-radius: 12px;
      color: #fca5a5;
      margin-bottom: 24px;
      animation: shake 0.5s ease;
    }
    @keyframes shake {
      0%, 100% { transform: translateX(0); }
      20%, 60% { transform: translateX(-8px); }
      40%, 80% { transform: translateX(8px); }
    }

    /* Results page */
    .results-header {
      text-align: center;
      margin-bottom: 40px;
    }
    .results-header .success-icon {
      width: 72px;
      height: 72px;
      margin: 0 auto 20px;
      background: linear-gradient(135deg, #22c55e 0%, #10b981 100%);
      border-radius: 50%;
      display: grid;
      place-items: center;
      font-size: 36px;
      animation: scaleIn 0.5s ease-out;
    }
    @keyframes scaleIn {
      from { transform: scale(0); opacity: 0; }
      to { transform: scale(1); opacity: 1; }
    }
    .results-header h2 {
      font-size: 28px;
      font-weight: 700;
      margin-bottom: 8px;
    }

    .download-grid {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 16px;
      margin-bottom: 32px;
    }
    @media (max-width: 600px) {
      .download-grid { grid-template-columns: 1fr; }
    }
    .download-btn {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 10px;
      padding: 24px 16px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      text-decoration: none;
      color: var(--text);
      transition: all 0.3s ease;
    }
    .download-btn:hover {
      background: var(--surface-hover);
      border-color: var(--accent);
      transform: translateY(-4px);
      box-shadow: 0 12px 40px rgba(99,102,241,0.2);
    }
    .download-btn .icon {
      font-size: 32px;
    }
    .download-btn span {
      font-weight: 600;
      font-size: 14px;
    }

    .result-preview {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 20px;
      padding: 24px;
      text-align: center;
    }
    .result-preview img {
      max-width: 100%;
      max-height: 400px;
      border-radius: 12px;
    }

    /* History page */
    .history-grid {
      display: flex;
      flex-direction: column;
      gap: 16px;
    }
    .history-item {
      display: grid;
      grid-template-columns: 120px 1fr auto;
      gap: 20px;
      align-items: center;
      padding: 16px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      transition: all 0.3s ease;
    }
    .history-item:hover {
      border-color: var(--border-hover);
      transform: translateX(4px);
    }
    @media (max-width: 600px) {
      .history-item { grid-template-columns: 80px 1fr; gap: 12px; }
      .history-item .actions { grid-column: 1 / -1; }
    }
    .history-thumb {
      width: 100%;
      aspect-ratio: 1;
      object-fit: cover;
      border-radius: 10px;
      background: rgba(0,0,0,0.3);
    }
    .history-info h4 {
      font-size: 15px;
      font-weight: 600;
      margin-bottom: 6px;
    }
    .history-meta {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .history-meta .tag {
      padding: 4px 10px;
      background: rgba(99,102,241,0.1);
      border-radius: 6px;
      font-size: 12px;
      color: var(--accent-light);
    }
    .history-actions {
      display: flex;
      gap: 8px;
    }
    .history-actions a {
      padding: 8px 14px;
      background: var(--surface-hover);
      border: 1px solid var(--border);
      border-radius: 8px;
      color: var(--text-muted);
      text-decoration: none;
      font-size: 13px;
      font-weight: 500;
      transition: all 0.2s ease;
    }
    .history-actions a:hover {
      background: var(--accent);
      border-color: var(--accent);
      color: white;
    }

    /* Empty state */
    .empty-state {
      text-align: center;
      padding: 80px 20px;
    }
    .empty-state .icon {
      font-size: 64px;
      margin-bottom: 20px;
      opacity: 0.4;
    }
    .empty-state h3 {
      font-size: 20px;
      margin-bottom: 8px;
      color: var(--text-muted);
    }
    .empty-state p {
      color: var(--text-dim);
    }

    /* Footer outputs hint */
    .outputs-hint {
      margin-top: 20px;
      padding: 14px 18px;
      background: rgba(99,102,241,0.08);
      border: 1px solid rgba(99,102,241,0.15);
      border-radius: 10px;
      font-size: 13px;
      color: var(--text-muted);
      text-align: center;
    }
    .outputs-hint strong {
      color: var(--accent-light);
    }
  </style>
</head>
<body>
  <div class="bg-effects"></div>
  <div class="bg-grid"></div>
  <div class="wrap">__LOGO2GIF_BODY__</div>
  <script>
    (function() {
      const drop = document.getElementById('dropzone');
      if (!drop) return;
      const fileInput = document.getElementById('file');
      const fileName = document.getElementById('fileName');
      const form = document.getElementById('form');
      const btn = document.getElementById('submit');

      const updateFileName = () => {
        const f = fileInput.files && fileInput.files[0];
        if (f) {
          fileName.textContent = f.name;
          fileName.classList.add('show');
        } else {
          fileName.classList.remove('show');
        }
      };

      drop.addEventListener('click', () => fileInput.click());
      fileInput.addEventListener('change', updateFileName);

      ['dragenter', 'dragover'].forEach(evt => {
        drop.addEventListener(evt, e => {
          e.preventDefault();
          e.stopPropagation();
          drop.classList.add('drag');
        });
      });
      ['dragleave', 'drop'].forEach(evt => {
        drop.addEventListener(evt, e => {
          e.preventDefault();
          e.stopPropagation();
          drop.classList.remove('drag');
        });
      });
      drop.addEventListener('drop', e => {
        const dt = e.dataTransfer;
        if (dt && dt.files && dt.files.length) {
          fileInput.files = dt.files;
          updateFileName();
        }
      });

      if (form) {
        form.addEventListener('submit', () => {
          btn.disabled = true;
          btn.textContent = 'Generating magic...';
        });
      }
    })();
  </script>
</body>
</html>"""

    return page.replace("__LOGO2GIF_TITLE__", _escape_html(title)).replace("__LOGO2GIF_BODY__", body)


# =============================================================================
# API Routes
# =============================================================================


@app.get("/", response_class=HTMLResponse)
def index(error: str | None = None) -> str:
    """Render the main upload page.
    
    Args:
        error: Optional error message to display.
    """
    err_html = ""
    if error:
        err_html = f'<div class="error-msg">{_escape_html(error)}</div>'

    body = f"""
<nav class="top-bar">
  <a href="/" class="logo">
    <span class="logo-icon">🌈</span>
    <span class="logo-text">Logo2GIF</span>
  </a>
  <div class="nav-links">
    <a href="/history" class="nav-link">History</a>
  </div>
</nav>

<header class="hero">
  <h1 class="hero-title">Transform Your Logo</h1>
  <p class="hero-sub">Upload a PNG → auto-remove background → generate rainbow animation → download GIF</p>
</header>

{err_html}

<div class="main-grid">
  <div class="card">
    <form id="form" action="/run" method="post" enctype="multipart/form-data">
      <input id="file" type="file" name="file" accept="image/png" required hidden />
      <div id="dropzone" class="dropzone" role="button" tabindex="0">
        <div class="dropzone-content">
          <div class="dropzone-icon">📁</div>
          <h3>Drop your PNG here</h3>
          <p>or click to browse files</p>
          <div id="fileName" class="file-name"></div>
        </div>
      </div>

      <div class="controls">
        <div class="control-group">
          <label>FPS (Speed)</label>
          <input id="fps" type="number" name="fps" min="0.1" step="0.1" value="8" required />
        </div>
        <div class="control-group">
          <label>Frames</label>
          <input type="number" name="frames" min="1" step="1" value="60" required />
        </div>
        <div class="control-group">
          <label>Loop (0 = ∞)</label>
          <input type="number" name="loop" min="0" step="1" value="0" required />
        </div>
      </div>

      <label class="checkbox-wrap">
        <input type="checkbox" name="skip_clean" value="true" />
        <span>Skip background removal (use image as-is)</span>
      </label>

      <button id="submit" type="submit" class="submit-btn">
        ✨ Generate Rainbow GIF
      </button>
    </form>

    <div class="outputs-hint">
      <strong>Output files:</strong> cleaned.png · 60 frames · animated GIF
    </div>
  </div>

  <div class="card preview-card">
    <h3>Preview</h3>
    <div class="preview-area">
      <div class="preview-placeholder">
        <div class="icon">🎨</div>
        <p>Your rainbow GIF will appear here</p>
      </div>
    </div>
    <div class="tips">
      <span class="tip">💡 Try 6-10 FPS for slower animation</span>
      <span class="tip">🔄 60 frames = smooth hue rotation</span>
    </div>
  </div>
</div>
"""
    return _html_page(title="Logo2GIF - Rainbow Animation Generator", body=body)


@app.get("/history", response_class=HTMLResponse)
def history() -> str:
    """Render the job history page showing previously generated GIFs."""
    items = _list_jobs(limit=DEFAULT_HISTORY_LIMIT)

    nav = """
<nav class="top-bar">
  <a href="/" class="logo">
    <span class="logo-icon">🌈</span>
    <span class="logo-text">Logo2GIF</span>
  </a>
  <div class="nav-links">
    <a href="/" class="nav-link">New Upload</a>
  </div>
</nav>

<header class="hero">
  <h1 class="hero-title">Generation History</h1>
  <p class="hero-sub">All your previously generated rainbow GIFs</p>
</header>
"""

    if not items:
        body = nav + """
<div class="empty-state">
  <div class="icon">📭</div>
  <h3>No history yet</h3>
  <p>Generate your first rainbow GIF to see it here!</p>
</div>
"""
        return _html_page(title="Logo2GIF - History", body=body)

    cards = []
    for m in items:
        job_id = str(m.get("job_id") or "")
        if not job_id:
            continue
        gif_url = f"/download/{job_id}/gif"
        job_url = f"/job/{job_id}"
        name = _escape_html(str(m.get("input_name") or "(upload)"))
        fps = m.get("fps")
        frames = m.get("frames")
        created = _escape_html(str(m.get("created_at") or ""))

        cards.append(f"""
<div class="history-item">
  <img src="{gif_url}" alt="preview" class="history-thumb" />
  <div class="history-info">
    <h4>{name}</h4>
    <div class="history-meta">
      <span class="tag">📅 {created}</span>
      <span class="tag">⚡ {fps} fps</span>
      <span class="tag">🎞️ {frames} frames</span>
    </div>
  </div>
  <div class="history-actions">
    <a href="{job_url}">View</a>
    <a href="{gif_url}">Download</a>
  </div>
</div>
""")

    body = nav + f"""
<div class="history-grid">
{''.join(cards)}
</div>
"""
    return _html_page(title="Logo2GIF - History", body=body)


@app.get("/job/{job_id}", response_class=HTMLResponse)
def job_page(job_id: str) -> str:
    """Render the results page for a specific job.
    
    Shows the generated GIF preview and download links for all outputs.
    """
    m = _read_manifest(job_id)
    gif_url = f"/download/{job_id}/gif"
    cleaned_url = f"/download/{job_id}/cleaned"
    frames_url = f"/download/{job_id}/frames"
    fps = m.get("fps")
    frames_count = m.get("frames")
    loop = m.get("loop")
    input_name = _escape_html(str(m.get("input_name") or "upload.png"))

    body = f"""
<nav class="top-bar">
  <a href="/" class="logo">
    <span class="logo-icon">🌈</span>
    <span class="logo-text">Logo2GIF</span>
  </a>
  <div class="nav-links">
    <a href="/" class="nav-link">New Upload</a>
    <a href="/history" class="nav-link">History</a>
  </div>
</nav>

<div class="results-header">
  <div class="success-icon">✨</div>
  <h2>Generation Complete!</h2>
  <p class="hero-sub">{input_name} → Rainbow GIF</p>
</div>

<div class="download-grid">
  <a href="{gif_url}" class="download-btn">
    <span class="icon">🎬</span>
    <span>Animated GIF</span>
  </a>
  <a href="{cleaned_url}" class="download-btn">
    <span class="icon">🖼️</span>
    <span>Cleaned PNG</span>
  </a>
  <a href="{frames_url}" class="download-btn">
    <span class="icon">📦</span>
    <span>All Frames (ZIP)</span>
  </a>
</div>

<div class="result-preview">
  <img src="{gif_url}" alt="Generated rainbow GIF" />
</div>

<div class="tips" style="justify-content: center; margin-top: 24px;">
  <span class="tip">⚡ {fps} FPS</span>
  <span class="tip">🎞️ {frames_count} frames</span>
  <span class="tip">🔄 Loop: {loop if loop else '∞'}</span>
</div>
"""
    return _html_page(title="Logo2GIF - Results", body=body)


@app.post("/run")
async def run(
    file: UploadFile = File(...),
    fps: float = Form(8.0),
    frames: int = Form(60),
    loop: int = Form(0),
    skip_clean: bool = Form(False),
) -> RedirectResponse:
    """Process an uploaded image and generate a rainbow GIF.
    
    Validates inputs, saves the upload, runs the pipeline, and redirects
    to the job results page on success.
    """
    if fps <= 0:
        return RedirectResponse(url="/?error=fps%20must%20be%20%3E%200", status_code=303)
    if frames <= 0:
        return RedirectResponse(url="/?error=frames%20must%20be%20%3E%200", status_code=303)
    if loop < 0:
        return RedirectResponse(url="/?error=loop%20must%20be%20%3E%3D%200", status_code=303)

    job_id = uuid.uuid4().hex
    job_dir = _job_dir(job_id)
    job_dir.mkdir(parents=True, exist_ok=True)

    safe_name = Path(file.filename or "input.png").name
    input_path = job_dir / safe_name

    written = 0
    with input_path.open("wb") as f:
        while True:
            chunk = file.file.read(1024 * 1024)
            if not chunk:
                break
            written += len(chunk)
            if written > MAX_UPLOAD_BYTES:
                try:
                    input_path.unlink(missing_ok=True)
                except Exception:
                    pass
                return RedirectResponse(url="/?error=file%20too%20large%20(max%2025MB)", status_code=303)
            f.write(chunk)

    duration_ms = int(round(1000.0 / float(fps)))

    start = time.time()
    outputs = await run_in_threadpool(
        run_pipeline,
        input_path=input_path,
        output_dir=job_dir,
        frames=frames,
        duration_ms=duration_ms,
        loop=loop,
        model="u2net",
        spritecleaner_path=None,
        skip_clean=skip_clean,
        gif_name="out.gif",
    )

    frames_zip = job_dir / "frames.zip"
    _zip_frames(frames_dir=outputs.frames_dir, zip_path=frames_zip)

    created_ts = time.time()
    created_iso = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(created_ts))
    _write_manifest(
        job_id,
        {
            "job_id": job_id,
            "input_name": safe_name,
            "input_bytes": written,
        "created_at": created_iso,
        "created_at_ts": created_ts,
            "fps": fps,
            "frames": frames,
            "loop": loop,
            "skip_clean": bool(skip_clean),
            "duration_ms": duration_ms,
            "elapsed_s": round(time.time() - start, 3),
            "files": {
                "gif": "out.gif",
                "cleaned": "cleaned.png",
                "frames_zip": "frames.zip",
            },
        },
    )

    _append_history(
        {
            "job_id": job_id,
            "created_at": created_iso,
            "created_at_ts": created_ts,
            "input_name": safe_name,
            "fps": fps,
            "frames": frames,
            "loop": loop,
        }
    )

    return RedirectResponse(url=f"/job/{job_id}", status_code=303)


@app.get("/favicon.ico")
def favicon() -> Response:
    """Return empty response for favicon requests."""
    return Response(status_code=204)


def _job_file(job_id: str, filename: str) -> Path:
    """Get the path to a specific file within a job directory."""
    filename = Path(filename).name
    p = _job_dir(job_id) / filename
    if not p.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return p


@app.get("/download/{job_id}/gif")
def download_gif(job_id: str) -> FileResponse:
    """Download the generated animated GIF."""
    _read_manifest(job_id)
    p = _job_file(job_id, "out.gif")
    return FileResponse(path=p, media_type="image/gif", filename="out.gif")


@app.get("/download/{job_id}/cleaned")
def download_cleaned(job_id: str) -> FileResponse:
    """Download the cleaned (background-removed) PNG."""
    _read_manifest(job_id)
    p = _job_file(job_id, "cleaned.png")
    return FileResponse(path=p, media_type="image/png", filename="cleaned.png")


@app.get("/download/{job_id}/frames")
def download_frames(job_id: str) -> FileResponse:
    """Download a ZIP archive of all frame PNGs."""
    _read_manifest(job_id)
    p = _job_file(job_id, "frames.zip")
    return FileResponse(path=p, media_type="application/zip", filename="frames.zip")
