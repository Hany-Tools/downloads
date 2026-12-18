# Hany Tools downloads

Download page: **https://hany-tools.github.io/downloads/**

This repository holds only the released programs (in [Releases](https://github.com/Hany-Tools/downloads/releases)) and the download page. There is no source code here.

## How it works

- Each program has its own private repository. Tagging a version there (for example `v1.2.0`) builds the program and adds a release here named `<program>-v<version>`, with the zip and a `release.json` that describes it.
- Every new, changed or removed release rebuilds [`index.json`](https://hany-tools.github.io/downloads/index.json) and the download page (`.github/workflows/site.yml`, `tools/make_index.py`).
- Hany Tools Launcher reads `index.json` to find updates.

Released versions are never replaced: a fix always gets a new version number.
