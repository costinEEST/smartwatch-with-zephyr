# Working on this repo

Notes and an AI mentor skill for the Hacktor Watch Zephyr workshop. The skill is
`.claude/skills/hacktor-watch-mentor/` (Codex reads it through the `.agents/skills/` link); its `SKILL.md` covers
Zephyr and watch questions. This file covers changing the repo itself.

- **Commit or push only when the user asks, each time.** A request to commit is not a request to push.
- **After changing any command in the docs**, from the skill folder: `python3 -I scripts/check_docs.py` must pass. Add
  `--levels 1,2,4` when shell or flash commands changed (level 4 needs the watch plugged in). `# → output` in a code
  block marks expected output. Details: `python3 -I scripts/section.py references/setup-log.md 18`.
- **Python scripts** in `scripts/` use only the standard library (except `books.py`, whose dependencies are declared
  inline) and run with `python3 -I`. Before committing: `uv run ruff format`, `uv run ruff check`, `uv run ty check`.
- **Don't commit** `.agents/` or `.claude/skills/hacktor-watch-mentor/agents/openai.yaml`: `convert-skill.py`
  generates them and lists them in `.git/info/exclude`. Change the original skill instead.
- **`backup/` holds copyrighted books** and is ignored by Git. Never copy their text into tracked files or send it to
  an outside service; cite pages instead.
- **setup-log.md is read one section at a time** by `scripts/section.py`, so new work goes in a new numbered `## N.`
  section, and links to it use that number.
