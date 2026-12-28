# Hany Tools downloads

Download page: **https://hany-tools-downloads.vercel.app/**

This repository holds only the released programs (in [Releases](https://github.com/Hany-Tools/downloads/releases)) and the download page. There is no source code here.

## How it works

- Each program has its own private repository. Tagging a version there (for example `v1.2.0`) builds the program and adds a release here named `<program>-v<version>`, with the zip and a `release.json` that describes it.
- Every new, changed or removed release (and every push to `main`) rebuilds [`index.json`](https://hany-tools-downloads.vercel.app/index.json) and deploys it with the page in `site/` to Vercel (`.github/workflows/deploy.yml`, `tools/make_index.py`, `vercel.json`).
- Hany Tools Launcher reads `index.json` to find updates.

Released versions are never replaced: a fix always gets a new version number.

`site/off.html` + `api/off.mjs` are the phone page of Hany Auto Shutdown ("Shut down from my phone"): the relay only passes notes on that are sealed with a secret known to the phone and the PC.
