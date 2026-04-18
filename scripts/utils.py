"""
Shared utilities for the NotebookLM skill scripts.

This module handles:
- Virtual environment auto-setup (call ensure_venv() before any patchright imports)
- Common data paths
- Browser launch helpers
- NotebookLM interaction helpers
"""

from __future__ import annotations

import os
import sys
import json
import subprocess
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional

# Root of the skill directory (one level above this file)
SKILL_DIR = Path(__file__).parent.parent
DATA_DIR = SKILL_DIR / "data"
BROWSER_STATE_DIR = DATA_DIR / "browser_state"
LIBRARY_FILE = DATA_DIR / "library.json"
AUTH_INFO_FILE = DATA_DIR / "auth_info.json"

# NotebookLM URL prefix used to recognise notebook URLs
NOTEBOOKLM_URL_PREFIX = "https://notebooklm.google.com/notebook/"


# ---------------------------------------------------------------------------
# Virtual environment bootstrap
# ---------------------------------------------------------------------------

def _in_venv() -> bool:
    """Return True if we are already running inside a virtual environment."""
    return (
        hasattr(sys, "real_prefix")
        or (hasattr(sys, "base_prefix") and sys.base_prefix != sys.prefix)
    )


def _venv_python() -> Optional[Path]:
    """Return path to the venv Python if the venv exists, else None."""
    for candidate in [
        SKILL_DIR / ".venv" / "bin" / "python3",
        SKILL_DIR / ".venv" / "bin" / "python",
        SKILL_DIR / ".venv" / "Scripts" / "python.exe",
    ]:
        if candidate.exists():
            return candidate
    return None


def _run(cmd: list, **kwargs):
    """Run a subprocess command, raising CalledProcessError on failure."""
    print(f"  → {' '.join(str(c) for c in cmd)}", flush=True)
    subprocess.run(cmd, check=True, **kwargs)


def _setup_venv():
    """Create the virtual environment and install all dependencies."""
    venv_dir = SKILL_DIR / ".venv"

    print("🔧 Setting up NotebookLM skill environment (first-time setup)…", flush=True)

    # 1. Create the venv
    _run([sys.executable, "-m", "venv", str(venv_dir)])

    # 2. Upgrade pip
    pip = (
        venv_dir / "bin" / "pip"
        if (venv_dir / "bin" / "pip").exists()
        else venv_dir / "Scripts" / "pip.exe"
    )
    _run([str(pip), "install", "--upgrade", "pip"])

    # 3. Install requirements
    req_file = SKILL_DIR / "requirements.txt"
    if req_file.exists():
        _run([str(pip), "install", "-r", str(req_file)])
    else:
        _run([str(pip), "install", "patchright==1.55.2", "python-dotenv==1.0.0"])

    # 4. Install Chrome via patchright
    py = (
        venv_dir / "bin" / "python3"
        if (venv_dir / "bin" / "python3").exists()
        else venv_dir / "Scripts" / "python.exe"
    )
    print("🌐 Installing Chrome for browser automation…", flush=True)
    _run([str(py), "-m", "patchright", "install", "chrome"])

    print("✅ Setup complete!", flush=True)


def ensure_venv():
    """
    Ensure the script is running inside the skill's virtual environment.

    If not, create/set up the venv (if needed) and re-exec the current
    script with the venv's Python interpreter via os.execv so that all
    subsequent imports resolve correctly.

    Call this function at the **very top** of each script, before any
    patchright imports.
    """
    if _in_venv():
        return  # Already in the venv; nothing to do

    venv_py = _venv_python()
    if venv_py is None:
        # venv does not exist yet — create it
        _setup_venv()
        venv_py = _venv_python()
        if venv_py is None:
            print("❌ Failed to set up virtual environment.", file=sys.stderr)
            sys.exit(1)

    # Re-exec with the venv's Python, passing the original argv so the script
    # runs with all the same arguments inside the correct environment.
    os.execv(str(venv_py), [str(venv_py)] + sys.argv)


# ---------------------------------------------------------------------------
# Data directory helpers
# ---------------------------------------------------------------------------

def ensure_data_dirs():
    """Create data directories if they do not exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    BROWSER_STATE_DIR.mkdir(parents=True, exist_ok=True)


def load_library() -> dict:
    """Load the notebook library from disk. Returns empty library if missing."""
    if LIBRARY_FILE.exists():
        try:
            with LIBRARY_FILE.open("r", encoding="utf-8") as fh:
                return json.load(fh)
        except (json.JSONDecodeError, OSError):
            pass
    return {"notebooks": []}


def save_library(library: dict):
    """Persist the notebook library to disk."""
    ensure_data_dirs()
    with LIBRARY_FILE.open("w", encoding="utf-8") as fh:
        json.dump(library, fh, indent=2, ensure_ascii=False)


def load_auth_info() -> dict:
    """Load authentication info from disk."""
    if AUTH_INFO_FILE.exists():
        try:
            with AUTH_INFO_FILE.open("r", encoding="utf-8") as fh:
                return json.load(fh)
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def save_auth_info(info: dict):
    """Persist authentication info to disk."""
    ensure_data_dirs()
    with AUTH_INFO_FILE.open("w", encoding="utf-8") as fh:
        json.dump(info, fh, indent=2, ensure_ascii=False)


def browser_state_path() -> Optional[str]:
    """Return path to the saved browser state JSON if it exists, else None."""
    state = BROWSER_STATE_DIR / "state.json"
    return str(state) if state.exists() else None


def utc_now() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return datetime.now(tz=timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Browser launch helpers (used by ask_question and auth_manager)
# ---------------------------------------------------------------------------

def build_context_options(headless: bool = False) -> dict:
    """Return keyword arguments for playwright.chromium.launch_persistent_context."""
    opts: dict = {
        "headless": headless,
        "channel": "chrome",
        "viewport": {"width": 1280, "height": 800},
        "locale": "en-US",
        "args": [
            "--no-sandbox",
            "--disable-blink-features=AutomationControlled",
        ],
    }
    state = browser_state_path()
    if state:
        opts["storage_state"] = state
    return opts


# ---------------------------------------------------------------------------
# NotebookLM interaction helpers
# ---------------------------------------------------------------------------

# CSS/XPath selectors tried in order; the first one that matches wins.
CHAT_INPUT_SELECTORS = [
    "textarea[placeholder]",
    "textarea",
    "[role='textbox']",
    "[contenteditable='true']",
]

SEND_BUTTON_SELECTORS = [
    "button[aria-label*='Send' i]",
    "button[aria-label*='Submit' i]",
    "button[type='submit']",
    "[data-testid='send-button']",
]

RESPONSE_SELECTORS = [
    "[data-testid='model-response']",
    "[data-testid='chat-response']",
    ".response-message",
    ".model-response",
    ".chat-response",
    ".message-bubble",
]

LOADING_SELECTORS = [
    "[aria-label*='loading' i]",
    ".loading-indicator",
    "[aria-busy='true']",
    ".typing-indicator",
    "mat-progress-spinner",
    "mat-progress-bar",
]

STOP_BUTTON_SELECTORS = [
    "button[aria-label*='stop' i]",
    "button[aria-label*='cancel' i]",
    "[data-testid='stop-button']",
]


async def find_element(page, selectors: list, timeout: int = 5000):
    """Try each selector in order; return the first element found or None."""
    for selector in selectors:
        try:
            el = await page.wait_for_selector(selector, timeout=timeout)
            if el:
                return el
        except Exception:
            continue
    return None


async def human_type(page, text: str, delay_min: float = 0.03, delay_max: float = 0.10):
    """Type *text* into the focused element with realistic per-character delays."""
    import asyncio
    import random

    for char in text:
        await page.keyboard.type(char)
        await asyncio.sleep(random.uniform(delay_min, delay_max))


async def wait_for_response_complete(page, timeout: int = 90_000):
    """
    Wait until NotebookLM has finished generating a response.

    Strategy 1 — stop/cancel button lifecycle:
      Wait for the button to appear (generation started) then disappear (done).

    Strategy 2 — loading indicator lifecycle:
      Same lifecycle approach with loading spinners.

    Strategy 3 — fixed wait fallback.
    """
    import asyncio

    for selector_group in [STOP_BUTTON_SELECTORS, LOADING_SELECTORS]:
        selector = ", ".join(selector_group)
        try:
            await page.wait_for_selector(selector, timeout=8_000)
            await page.wait_for_selector(selector, state="hidden", timeout=timeout)
            await asyncio.sleep(1.5)  # allow final render
            return
        except Exception:
            continue

    # Fallback: fixed wait
    await asyncio.sleep(12)


async def extract_latest_response(page) -> Optional[str]:
    """
    Extract the text of the most recent NotebookLM response message.

    Tries specific data-testid / class selectors first, then falls back to
    extracting the last substantial text block from the chat container.
    """
    for selector in RESPONSE_SELECTORS:
        elements = await page.query_selector_all(selector)
        if elements:
            last = elements[-1]
            text = await last.inner_text()
            text = text.strip()
            if text:
                return text

    # Fallback: grab the chat area and parse the last block
    for area_selector in [
        "[role='log']",
        ".chat-messages",
        ".messages-container",
        ".chat-container",
        "main",
    ]:
        area = await page.query_selector(area_selector)
        if area:
            raw = await area.inner_text()
            # Split into paragraphs and take the last non-empty one
            blocks = [b.strip() for b in raw.split("\n\n") if b.strip()]
            if blocks:
                return blocks[-1]

    return None
