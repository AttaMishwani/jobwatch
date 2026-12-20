# Job Watch

Collects Pakistan government job posts every 3 hours, shows them in a phone app and sends phone alerts through ntfy.

- `watch.py` reads the sites in `sources.json` and writes `docs/jobs.json`.
- `docs/` is the phone app, served by GitHub Pages.
- `run_pc.ps1` checks NADRA, NCCIA and Sindh Police from a PC, because those sites block GitHub's servers.

Alerts cover law enforcement, NADRA and cyber posts, plus anything in Karachi or Sindh. Everything else only shows in the app.
