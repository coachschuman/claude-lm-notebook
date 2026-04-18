#!/usr/bin/env python3
"""
auth_manager.py — Manage Google authentication for NotebookLM.

Usage:
    python auth_manager.py login   Open Chrome and log in with your Google account.
    python auth_manager.py status  Check whether authentication is current.
    python auth_manager.py reset   Remove saved browser state and re-authenticate.
    python auth_manager.py clear   Remove ALL saved browser data (cookies + state).

Exit codes:
    0  Success.
    1  Failure — error message on stderr.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from utils import ensure_venv

ensure_venv()

# ---------------------------------------------------------------------------
import asyncio
import argparse
import shutil
from urllib.parse import urlparse

from utils import (
    BROWSER_STATE_DIR,
    DATA_DIR,
    AUTH_INFO_FILE,
    load_auth_info,
    save_auth_info,
    ensure_data_dirs,
    utc_now,
    NOTEBOOKLM_URL_PREFIX,
)

NOTEBOOKLM_HOME = "https://notebooklm.google.com/"
NOTEBOOKLM_HOST = "notebooklm.google.com"
GOOGLE_ACCOUNTS_HOST = "accounts.google.com"


# ---------------------------------------------------------------------------
# Login
# ---------------------------------------------------------------------------

async def _do_login(headless: bool = False):
    """
    Open Chrome, navigate to NotebookLM, and wait for the user to log in.
    Saves browser state (cookies + local storage) on completion.
    """
    from patchright.async_api import async_playwright

    ensure_data_dirs()
    state_file = BROWSER_STATE_DIR / "state.json"

    print("🌐 Opening Chrome for Google login…", flush=True)
    print(
        "   Please log in with your Google account in the browser window that opens.\n"
        "   Once you see the NotebookLM home page, come back here and press Enter.",
        flush=True,
    )

    async with async_playwright() as pw:
        launch_opts = {
            "headless": headless,
            "channel": "chrome",
            "args": [
                "--no-sandbox",
                "--disable-blink-features=AutomationControlled",
            ],
        }

        context_opts: dict = {
            "viewport": {"width": 1280, "height": 800},
            "locale": "en-US",
        }
        # Load existing state so we don't lose cookies from a previous session
        if state_file.exists():
            context_opts["storage_state"] = str(state_file)

        browser = await pw.chromium.launch(**launch_opts)
        context = await browser.new_context(**context_opts)
        page = await context.new_page()

        try:
            await page.goto(NOTEBOOKLM_HOME, wait_until="domcontentloaded", timeout=30_000)
        except Exception as exc:
            print(f"⚠️  Could not load NotebookLM: {exc}", file=sys.stderr)

        # Wait for the user to log in interactively
        input("\n👉  Press Enter AFTER you have logged in successfully… ")

        # Check whether we appear to be logged in
        await page.reload(wait_until="domcontentloaded", timeout=30_000)
        await asyncio.sleep(2)
        current_url = page.url
        current_host = urlparse(current_url).hostname or ""

        logged_in = (
            current_host == NOTEBOOKLM_HOST
            and current_host != GOOGLE_ACCOUNTS_HOST
        )

        # Save browser state regardless so the session is preserved
        await context.storage_state(path=str(state_file))
        await context.close()
        await browser.close()

    if logged_in:
        info = {
            "authenticated": True,
            "last_login": utc_now(),
        }
        save_auth_info(info)
        print("✅ Login successful! Authentication saved.")
        print(f"   Browser state stored at: {state_file}")
    else:
        print(
            "⚠️  Login may not have completed successfully.\n"
            "   If you see NotebookLM content, it should still work.\n"
            "   If not, run 'auth_manager.py reset' and try again.",
            file=sys.stderr,
        )


# ---------------------------------------------------------------------------
# Status
# ---------------------------------------------------------------------------

async def _check_status():
    """
    Open a headless browser, navigate to NotebookLM, and report auth status
    based on whether we land on the home page or are redirected to Google login.
    """
    from patchright.async_api import async_playwright

    state_file = BROWSER_STATE_DIR / "state.json"
    if not state_file.exists():
        print("⚠️  No saved browser state found.")
        print("   Run 'auth_manager.py login' to authenticate.")
        return

    print("🔍 Checking authentication status…")

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(
            headless=True,
            channel="chrome",
            args=["--no-sandbox"],
        )
        context = await browser.new_context(
            storage_state=str(state_file),
            viewport={"width": 1280, "height": 800},
        )
        page = await context.new_page()

        try:
            await page.goto(NOTEBOOKLM_HOME, wait_until="domcontentloaded", timeout=20_000)
            await asyncio.sleep(2)
            current_url = page.url
            current_host = urlparse(current_url).hostname or ""

            if current_host == GOOGLE_ACCOUNTS_HOST or "signin" in current_url.lower():
                print("❌ Not authenticated. Run 'auth_manager.py login'.")
            else:
                info = load_auth_info()
                last_login = info.get("last_login", "unknown")
                print(f"✅ Authenticated with Google.")
                print(f"   Last login: {last_login}")
        except Exception as exc:
            print(f"⚠️  Could not determine status: {exc}", file=sys.stderr)
        finally:
            await context.close()
            await browser.close()


# ---------------------------------------------------------------------------
# Reset / Clear
# ---------------------------------------------------------------------------

def _reset():
    """Remove saved browser state so the next login is fresh."""
    state_file = BROWSER_STATE_DIR / "state.json"
    removed = []

    if state_file.exists():
        state_file.unlink()
        removed.append(str(state_file))

    if AUTH_INFO_FILE.exists():
        AUTH_INFO_FILE.unlink()
        removed.append(str(AUTH_INFO_FILE))

    if removed:
        print("✅ Removed authentication state:")
        for r in removed:
            print(f"   {r}")
    else:
        print("ℹ️  No saved authentication state to remove.")

    print("Run 'auth_manager.py login' to re-authenticate.")


def _clear():
    """Remove ALL saved browser data (cookies, state, and auth info)."""
    removed = []

    if BROWSER_STATE_DIR.exists():
        shutil.rmtree(BROWSER_STATE_DIR)
        removed.append(str(BROWSER_STATE_DIR))

    if AUTH_INFO_FILE.exists():
        AUTH_INFO_FILE.unlink()
        removed.append(str(AUTH_INFO_FILE))

    if removed:
        print("✅ Cleared all browser data:")
        for r in removed:
            print(f"   {r}")
    else:
        print("ℹ️  No browser data to clear.")

    # Re-create the directory for future use
    BROWSER_STATE_DIR.mkdir(parents=True, exist_ok=True)
    print("Run 'auth_manager.py login' to authenticate again.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Manage Google authentication for NotebookLM.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_login = sub.add_parser("login", help="Open Chrome and log in with your Google account.")
    p_login.add_argument(
        "--headless",
        action="store_true",
        default=False,
        help="Run Chrome headlessly (not recommended for first login).",
    )

    sub.add_parser("status", help="Check whether authentication is current.")
    sub.add_parser("reset", help="Remove saved browser state and re-authenticate.")
    sub.add_parser("clear", help="Remove ALL saved browser data.")

    args = parser.parse_args()

    if args.command == "login":
        asyncio.run(_do_login(headless=getattr(args, "headless", False)))
    elif args.command == "status":
        asyncio.run(_check_status())
    elif args.command == "reset":
        _reset()
    elif args.command == "clear":
        _clear()
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
