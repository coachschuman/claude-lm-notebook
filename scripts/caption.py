"""Generate an Instagram caption from the PDF text via the Claude API.

Single Claude call, so prompt caching isn't useful here. Uses Haiku by default
for cost; override via config.caption.model.
"""

from __future__ import annotations

import os

from anthropic import Anthropic

SYSTEM = (
    "You write tight, scroll-stopping Instagram captions for educational "
    "carousel posts generated from NotebookLM research digests. "
    "Voice: curious, direct, no hype, no emojis unless the topic invites one. "
    "Structure the caption as:\n"
    "1. A one-line hook (under 90 chars) that teases the core insight.\n"
    "2. A blank line.\n"
    "3. 2-4 short lines (each under 120 chars) summarizing the key takeaways.\n"
    "4. A blank line.\n"
    "5. A single line of hashtags, space-separated, all lowercase.\n"
    "Never invent facts. Stay grounded in the supplied text."
)


def generate_caption(title: str, pdf_text: str, cfg: dict) -> str:
    model = cfg["caption"]["model"]
    max_chars = cfg["caption"]["max_chars"]
    hashtag_count = cfg["caption"]["hashtag_count"]

    # Trim the PDF text to keep the call cheap and focused.
    snippet = pdf_text.strip()
    if len(snippet) > 12000:
        snippet = snippet[:12000]

    user_msg = (
        f"Title: {title}\n\n"
        f"Source text (from a NotebookLM PDF):\n---\n{snippet}\n---\n\n"
        f"Write the caption. Include exactly {hashtag_count} hashtags. "
        f"Keep the entire caption under {max_chars} characters. "
        "Do not prefix with 'Caption:' or similar. Output only the caption text."
    )

    client = Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    resp = client.messages.create(
        model=model,
        max_tokens=1024,
        system=SYSTEM,
        messages=[{"role": "user", "content": user_msg}],
    )

    parts = [block.text for block in resp.content if getattr(block, "type", None) == "text"]
    caption = "".join(parts).strip()
    if len(caption) > max_chars:
        caption = caption[: max_chars - 1].rstrip() + "\u2026"
    return caption
