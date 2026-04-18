#!/usr/bin/env python3
"""
ask_question.py — Query a Google NotebookLM notebook and print the answer.

Usage:
    python ask_question.py <notebook_url_or_name> "<question>" [--headless]

Arguments:
    notebook_url_or_name  Full NotebookLM URL  OR  a name saved in the library.
    question              The question to ask.

Options:
    --headless            Run Chrome without showing a window (default: visible).

Exit codes:
    0  Success — answer printed to stdout.
    1  Failure — error message printed to stderr.
"""

# Bootstrap: ensure we run inside the skill's virtual environment.
# Must be called before any patchright imports.
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).parent))
from utils import ensure_venv

ensure_venv()

# ---------------------------------------------------------------------------
# Imports (safe after ensure_venv re-exec)
# ---------------------------------------------------------------------------

import asyncio
import argparse

from utils import (
    NOTEBOOKLM_URL_PREFIX,
    load_library,
    browser_state_path,
    ensure_data_dirs,
    BROWSER_STATE_DIR,
    CHAT_INPUT_SELECTORS,
    SEND_BUTTON_SELECTORS,
    find_element,
    human_type,
    wait_for_response_complete,
    extract_latest_response,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def resolve_notebook_url(url_or_name: str) -> str:
    """
    Return the NotebookLM URL for the given argument.

    If the argument already looks like a NotebookLM URL it is returned as-is.
    Otherwise the notebook library is searched for a matching name or topic.
    """
    if url_or_name.startswith(NOTEBOOKLM_URL_PREFIX) or url_or_name.startswith("http"):
        return url_or_name

    library = load_library()
    query = url_or_name.lower()
    for nb in library.get("notebooks", []):
        if query in nb.get("name", "").lower():
            return nb["url"]
        if any(query in t.lower() for t in nb.get("topics", [])):
            return nb["url"]

    print(
        f"❌ Notebook '{url_or_name}' not found in library.\n"
        "Use 'notebook_manager.py add' to add it, or provide a full URL.",
        file=sys.stderr,
    )
    sys.exit(1)


# ---------------------------------------------------------------------------
# Core async function
# ---------------------------------------------------------------------------

async def ask(notebook_url: str, question: str, headless: bool = False) -> Optional[str]:
    """Open NotebookLM, ask *question*, and return the answer text."""
    from patchright.async_api import async_playwright

    ensure_data_dirs()
    state_file = BROWSER_STATE_DIR / "state.json"

    async with async_playwright() as pw:
        launch_opts = {
            "headless": headless,
            "channel": "chrome",
            "args": [
                "--no-sandbox",
                "--disable-blink-features=AutomationControlled",
            ],
        }

        browser = await pw.chromium.launch(**launch_opts)

        context_opts: dict = {
            "viewport": {"width": 1280, "height": 800},
            "locale": "en-US",
        }
        if state_file.exists():
            context_opts["storage_state"] = str(state_file)

        context = await browser.new_context(**context_opts)
        page = await context.new_page()

        try:
            # ------------------------------------------------------------------
            # Navigate to the notebook
            # ------------------------------------------------------------------
            print(f"🌐 Opening notebook: {notebook_url}", file=sys.stderr)
            await page.goto(notebook_url, wait_until="domcontentloaded", timeout=30_000)
            await asyncio.sleep(2)

            # Detect redirect to Google login
            current_url = page.url
            current_host = urlparse(current_url).hostname or ""
            if (
                current_host == "accounts.google.com"
                or "signin" in current_url.lower()
                or "login" in current_url.lower()
            ):
                print(
                    "❌ Authentication required.\n"
                    "Please run:  python scripts/auth_manager.py login",
                    file=sys.stderr,
                )
                return None

            # Wait for the notebook to be interactive
            await asyncio.sleep(3)

            # ------------------------------------------------------------------
            # Find the chat input
            # ------------------------------------------------------------------
            print("🔍 Looking for chat input…", file=sys.stderr)
            chat_input = await find_element(page, CHAT_INPUT_SELECTORS, timeout=15_000)
            if chat_input is None:
                print(
                    "❌ Could not find the chat input on the NotebookLM page.\n"
                    "The NotebookLM UI may have changed, or you may not be logged in.",
                    file=sys.stderr,
                )
                return None

            # ------------------------------------------------------------------
            # Type the question
            # ------------------------------------------------------------------
            print(f"✏️  Typing question: {question}", file=sys.stderr)
            await chat_input.click()
            await asyncio.sleep(0.4)
            await human_type(page, question)
            await asyncio.sleep(0.5)

            # ------------------------------------------------------------------
            # Submit (try send button, fall back to Enter key)
            # ------------------------------------------------------------------
            send_btn = await find_element(page, SEND_BUTTON_SELECTORS, timeout=2_000)
            if send_btn:
                await send_btn.click()
            else:
                await page.keyboard.press("Enter")

            # ------------------------------------------------------------------
            # Wait for response
            # ------------------------------------------------------------------
            print("⏳ Waiting for NotebookLM to respond…", file=sys.stderr)
            await wait_for_response_complete(page, timeout=90_000)

            # ------------------------------------------------------------------
            # Extract the response
            # ------------------------------------------------------------------
            answer = await extract_latest_response(page)
            return answer

        finally:
            # Always save updated browser state (cookies, etc.)
            try:
                await context.storage_state(path=str(state_file))
            except Exception:
                pass
            await context.close()
            await browser.close()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Ask a question to a Google NotebookLM notebook.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "notebook",
        help="NotebookLM URL or name saved in your library.",
    )
    parser.add_argument(
        "question",
        help="The question to ask.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        default=False,
        help="Run Chrome without opening a visible window.",
    )
    args = parser.parse_args()

    url = resolve_notebook_url(args.notebook)
    answer = asyncio.run(ask(url, args.question, headless=args.headless))

    if answer:
        print(answer)
        print()
        print("---")
        print(
            "Is that ALL you need to know? Consider asking follow-up questions "
            "to get more detail, edge cases, or related information."
        )
        sys.exit(0)
    else:
        print("❌ Failed to get an answer from NotebookLM.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
