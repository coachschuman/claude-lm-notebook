#!/usr/bin/env python3
"""
notebook_manager.py — Manage your local NotebookLM notebook library.

Usage:
    python notebook_manager.py add <url> [--name NAME] [--topics T1,T2] [--description DESC]
    python notebook_manager.py list
    python notebook_manager.py find <query>
    python notebook_manager.py get  <name>
    python notebook_manager.py remove <name>
    python notebook_manager.py clear

Sub-commands:
    add     Add a notebook to the library.
    list    List all saved notebooks.
    find    Search notebooks by name or topic.
    get     Get details / URL for a notebook.
    remove  Remove a notebook from the library.
    clear   Remove all notebooks from the library.

Exit codes:
    0  Success.
    1  Failure — error message on stderr.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent))
from utils import ensure_venv

# No patchright needed here, but ensure_venv for consistency and
# so the script runs correctly when invoked outside the venv.
ensure_venv()

# ---------------------------------------------------------------------------
import argparse
import json

from utils import (
    load_library,
    save_library,
    utc_now,
    NOTEBOOKLM_URL_PREFIX,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _notebook_matches(nb: dict, query: str) -> bool:
    """Return True if *query* appears in the notebook's name, topics, or description."""
    q = query.lower()
    if q in nb.get("name", "").lower():
        return True
    if any(q in t.lower() for t in nb.get("topics", [])):
        return True
    if q in nb.get("description", "").lower():
        return True
    return False


def _find_notebook(library: dict, name_or_query: str) -> Optional[dict]:
    """Return the first notebook whose name matches *name_or_query* (exact then fuzzy)."""
    q = name_or_query.lower()
    # Exact name match first
    for nb in library.get("notebooks", []):
        if nb.get("name", "").lower() == q:
            return nb
    # Fuzzy match
    for nb in library.get("notebooks", []):
        if _notebook_matches(nb, q):
            return nb
    return None


def _print_notebook(nb: dict, index: Optional[int] = None):
    """Pretty-print a single notebook entry."""
    prefix = f"[{index}] " if index is not None else ""
    topics_str = ", ".join(nb.get("topics", [])) or "—"
    print(f"{prefix}📓 {nb['name']}")
    print(f"    URL:    {nb['url']}")
    print(f"    Topics: {topics_str}")
    if nb.get("description"):
        print(f"    Desc:   {nb['description']}")
    print(f"    Added:  {nb.get('added', '—')}")


# ---------------------------------------------------------------------------
# Sub-commands
# ---------------------------------------------------------------------------

def cmd_add(args):
    url: str = args.url

    # Validate URL
    if not url.startswith("http"):
        print(f"❌ Invalid URL: {url}", file=sys.stderr)
        sys.exit(1)

    # Derive a name from the URL if not provided
    name = args.name or ""
    if not name:
        # Use last path segment of the URL as a default name
        name = url.rstrip("/").rsplit("/", 1)[-1] or "Untitled Notebook"

    topics = [t.strip() for t in (args.topics or "").split(",") if t.strip()]
    description = args.description or ""

    library = load_library()
    notebooks = library.setdefault("notebooks", [])

    # Check for duplicate URLs
    for nb in notebooks:
        if nb["url"] == url:
            print(
                f"⚠️  A notebook with this URL already exists: '{nb['name']}'.\n"
                "Remove it first with 'remove' if you want to re-add it.",
                file=sys.stderr,
            )
            sys.exit(1)

    new_entry = {
        "name": name,
        "url": url,
        "topics": topics,
        "description": description,
        "added": utc_now(),
    }
    notebooks.append(new_entry)
    save_library(library)

    print(f"✅ Added notebook: '{name}'")
    _print_notebook(new_entry)


def cmd_list(args):
    library = load_library()
    notebooks = library.get("notebooks", [])
    if not notebooks:
        print("📚 No notebooks saved yet.")
        print("Add one with: python notebook_manager.py add <url> --name <name>")
        return

    print(f"📚 Saved notebooks ({len(notebooks)}):\n")
    for i, nb in enumerate(notebooks):
        _print_notebook(nb, index=i)
        print()


def cmd_find(args):
    query = args.query
    library = load_library()
    matches = [nb for nb in library.get("notebooks", []) if _notebook_matches(nb, query)]

    if not matches:
        print(f"🔍 No notebooks found matching '{query}'.")
        sys.exit(1)

    print(f"🔍 Found {len(matches)} notebook(s) matching '{query}':\n")
    for i, nb in enumerate(matches):
        _print_notebook(nb, index=i)
        print()


def cmd_get(args):
    library = load_library()
    nb = _find_notebook(library, args.name)
    if nb is None:
        print(f"❌ Notebook '{args.name}' not found.", file=sys.stderr)
        sys.exit(1)
    _print_notebook(nb)


def cmd_remove(args):
    library = load_library()
    notebooks = library.get("notebooks", [])
    original_len = len(notebooks)

    q = args.name.lower()
    updated = [nb for nb in notebooks if nb.get("name", "").lower() != q]

    if len(updated) == original_len:
        # Try fuzzy match
        nb = _find_notebook(library, args.name)
        if nb is None:
            print(f"❌ Notebook '{args.name}' not found.", file=sys.stderr)
            sys.exit(1)
        updated = [n for n in notebooks if n is not nb]

    library["notebooks"] = updated
    save_library(library)
    removed_count = original_len - len(updated)
    print(f"✅ Removed {removed_count} notebook(s) matching '{args.name}'.")


def cmd_clear(args):
    library = load_library()
    count = len(library.get("notebooks", []))
    library["notebooks"] = []
    save_library(library)
    print(f"✅ Cleared library ({count} notebook(s) removed).")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Manage your local NotebookLM notebook library.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # add
    p_add = sub.add_parser("add", help="Add a notebook to the library.")
    p_add.add_argument("url", help="Full NotebookLM URL.")
    p_add.add_argument("--name", default="", help="Display name for the notebook.")
    p_add.add_argument(
        "--topics",
        default="",
        help="Comma-separated list of topics (e.g. 'react,javascript,hooks').",
    )
    p_add.add_argument("--description", default="", help="Short description.")
    p_add.set_defaults(func=cmd_add)

    # list
    p_list = sub.add_parser("list", help="List all saved notebooks.")
    p_list.set_defaults(func=cmd_list)

    # find
    p_find = sub.add_parser("find", help="Search notebooks by name or topic.")
    p_find.add_argument("query", help="Search term.")
    p_find.set_defaults(func=cmd_find)

    # get
    p_get = sub.add_parser("get", help="Get details for a notebook.")
    p_get.add_argument("name", help="Notebook name or partial match.")
    p_get.set_defaults(func=cmd_get)

    # remove
    p_remove = sub.add_parser("remove", help="Remove a notebook from the library.")
    p_remove.add_argument("name", help="Notebook name.")
    p_remove.set_defaults(func=cmd_remove)

    # clear
    p_clear = sub.add_parser("clear", help="Remove ALL notebooks from the library.")
    p_clear.set_defaults(func=cmd_clear)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
