# NotebookLM Skill

Query Google NotebookLM notebooks directly from Claude Code for source-grounded, citation-backed answers based exclusively on your uploaded documents.

## Overview

This skill lets you interact with [Google NotebookLM](https://notebooklm.google.com/) — a knowledge base powered by Gemini 2.5 that answers questions exclusively from your uploaded documents. Use it to drastically reduce hallucinations and get accurate, citation-backed answers in your workflow.

**Supported document types**: PDFs, Google Docs, Markdown files, websites, GitHub repos, YouTube videos.

> ⚠️ **Local Claude Code only** — This skill requires browser automation and network access. It does **not** work in the Claude web UI.

---

## When to Use This Skill

Activate this skill when:
- The user asks you to query NotebookLM or "my [topic] notebook"
- A NotebookLM URL (`https://notebooklm.google.com/notebook/...`) is shared with a question
- The user wants source-grounded answers from their uploaded documents
- Research tasks require consulting specific documentation notebooks
- The user mentions their "NotebookLM library" or saved notebooks

---

## First-Time Setup

On first use, the skill auto-creates a Python virtual environment (`.venv`) and installs all dependencies including Chrome. Simply run:

```bash
cd ~/.claude/skills/notebooklm && python scripts/auth_manager.py login
```

This will:
1. Create `.venv` and install dependencies automatically
2. Install Chrome for browser automation
3. Open a Chrome window — log in with your Google account
4. Save authentication for future sessions

> **Windows users**: Replace `.venv/bin/python` with `.venv\Scripts\python.exe` in all commands below.

---

## Authentication Commands

### Login (first-time or after session expiry)
```bash
cd ~/.claude/skills/notebooklm && .venv/bin/python scripts/auth_manager.py login
```

### Check authentication status
```bash
cd ~/.claude/skills/notebooklm && .venv/bin/python scripts/auth_manager.py status
```

### Reset authentication (if login fails)
```bash
cd ~/.claude/skills/notebooklm && .venv/bin/python scripts/auth_manager.py reset
```

### Clear all browser data (fresh start)
```bash
cd ~/.claude/skills/notebooklm && .venv/bin/python scripts/auth_manager.py clear
```

---

## Ask a Question

### By notebook URL
```bash
cd ~/.claude/skills/notebooklm && .venv/bin/python scripts/ask_question.py "https://notebooklm.google.com/notebook/[id]" "Your question here"
```

### By saved notebook name
```bash
cd ~/.claude/skills/notebooklm && .venv/bin/python scripts/ask_question.py "notebook-name" "Your question here"
```

### Headless mode (no browser window)
```bash
cd ~/.claude/skills/notebooklm && .venv/bin/python scripts/ask_question.py "https://..." "Question" --headless
```

**Important**: Each response ends with `"Is that ALL you need to know?"` — always consider asking follow-up questions. Ask 2-3 follow-ups before presenting the final answer to the user.

---

## Notebook Library Management

### Add a notebook
```bash
cd ~/.claude/skills/notebooklm && .venv/bin/python scripts/notebook_manager.py add "https://notebooklm.google.com/notebook/[id]" --name "My React Docs" --topics "react,javascript,hooks" --description "React documentation and best practices"
```

### List all saved notebooks
```bash
cd ~/.claude/skills/notebooklm && .venv/bin/python scripts/notebook_manager.py list
```

### Find notebooks by topic or name
```bash
cd ~/.claude/skills/notebooklm && .venv/bin/python scripts/notebook_manager.py find "react"
```

### Get a specific notebook's URL
```bash
cd ~/.claude/skills/notebooklm && .venv/bin/python scripts/notebook_manager.py get "My React Docs"
```

### Remove a notebook
```bash
cd ~/.claude/skills/notebooklm && .venv/bin/python scripts/notebook_manager.py remove "My React Docs"
```

### Clear all notebooks from library
```bash
cd ~/.claude/skills/notebooklm && .venv/bin/python scripts/notebook_manager.py clear
```

---

## Workflow Patterns

### Answering a question with a URL

1. User shares a NotebookLM URL and asks a question
2. Run `ask_question.py` with the URL and question
3. Review the answer and consider follow-ups
4. Ask 1-2 follow-up questions for completeness
5. Synthesize the answers to help the user

### Finding the right notebook

When the user mentions a topic (e.g., "my React docs", "my API documentation"):
1. Run `notebook_manager.py find [topic]` to search the library
2. Use the returned URL with `ask_question.py`

### Smart notebook addition

When adding a new notebook to the library:
1. First ask it: `"Summarize the key topics and content covered in this notebook"`
2. Use the response to determine a good name, topics, and description
3. Add with `notebook_manager.py add`

### Deep research pattern

For comprehensive research on a topic:
1. **Broad question**: "What does this notebook say about [topic]?"
2. **Specific follow-up**: "What are the specific implementation details for [aspect]?"
3. **Edge cases**: "What limitations or edge cases are mentioned?"
4. **Related topics**: "What related topics are covered that I should know about?"
5. **Synthesize**: Combine all answers to give a complete response

---

## Error Handling

| Error Message | Solution |
|---------------|----------|
| `Authentication required` | Run `auth_manager.py login` |
| `Notebook not found in library` | Add it with `notebook_manager.py add` or use URL directly |
| `Chrome not found` | Run `auth_manager.py login` (triggers Chrome install) |
| `Browser timeout` | Run `auth_manager.py clear` then retry |
| `Could not find chat input` | The NotebookLM UI may have changed; try `auth_manager.py clear` |
| `Login appears to have failed` | Visit notebooklm.google.com in a browser to verify your account |

---

## Security Notes

- The `data/` directory contains authentication cookies — never commit or share it
- Authentication stays local on the user's machine
- Recommend using a dedicated Google account for automation
- The `data/` directory is excluded from git via `.gitignore`
