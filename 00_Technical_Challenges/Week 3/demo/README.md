# Demo viewer

Shows a saved intake run as a chat, for demos. One script, no dependencies, no server.

```bash
uv run python demo/build.py 20261214-corin-in1-1 --open   # one run
uv run python demo/build.py --all --open                  # every non-legacy run, plus an index page
```

Pages are written to `demo/out/<run_id>.html` (not committed; rebuild them). Each page is a single
self-contained file: open it in any browser, offline, or send the file to someone.

On the page:

- **Play / Pause** replays the conversation message by message, with a typing indicator. **Slow / Normal / Fast** sets the pace.
- **Next →** (or → / space) shows one more message; ← steps back. Good for talking through a run live.
- **Show all** shows the whole conversation.
- URL options: `?replay` opens empty, ready to play; `?play` starts playing at once. No option shows everything.

What it reads: `runs/<run_id>/manifest.json` and `events.jsonl`, plus the child's first name, date of birth and grade
from `data/records/<child>.json`. The safety stop's reply is marked "Safety pause". It does not touch the agent or the run files.
All cases are synthetic, and each page says so in its footer.
