"""Tracks which Drive PDFs have already been posted.

state/posted.json is committed back to the branch by the workflow after each
successful post, which also serves as the audit log.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

STATE_PATH = os.path.join("state", "posted.json")


@dataclass
class PostRecord:
    drive_id: str
    name: str
    posted_at: str
    slides_dir: str
    slide_count: int
    modified_time: str = ""


@dataclass
class State:
    posted: list[dict] = field(default_factory=list)

    @property
    def posted_ids(self) -> set[str]:
        return {p["drive_id"] for p in self.posted}


def load() -> State:
    if not os.path.exists(STATE_PATH):
        return State()
    with open(STATE_PATH) as fh:
        data = json.load(fh)
    return State(posted=data.get("posted", []))


def save(state: State) -> None:
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w") as fh:
        json.dump({"posted": state.posted}, fh, indent=2)
        fh.write("\n")


def append(state: State, record: PostRecord) -> None:
    state.posted.append(
        {
            "drive_id": record.drive_id,
            "name": record.name,
            "posted_at": record.posted_at,
            "slides_dir": record.slides_dir,
            "slide_count": record.slide_count,
            "modified_time": record.modified_time,
        }
    )
