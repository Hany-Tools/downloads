"""Builds index.json from this repo's releases.

Every release made by a program repo carries a release.json asset (name, version, zip, sha256, ...).
This script reads all of them and writes one index.json: per program its latest version (and the latest
preview, if newer), plus every version. It also copies components.json (large files programs need, with
their official download links and checksums) into the "components" list. Hany Tools Launcher and the
download page read only this file.

    python tools/make_index.py <out folder>      (GH_TOKEN and GITHUB_REPOSITORY in the environment)
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone

REPO = os.environ.get("GITHUB_REPOSITORY", "Hany-Tools/downloads")
TOKEN = os.environ.get("GH_TOKEN", "")


def get(url, accept="application/vnd.github+json"):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": "hany-tools-index"})
    if TOKEN:
        req.add_header("Authorization", "Bearer " + TOKEN)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def releases():
    page = 1
    while True:
        batch = json.loads(get(f"https://api.github.com/repos/{REPO}/releases?per_page=100&page={page}"))
        if not batch:
            return
        yield from batch
        page += 1


def version_key(v):
    m = re.match(r"^(\d+)\.(\d+)\.(\d+)(?:-(.+))?$", v)
    if not m:
        return (-1, -1, -1, 0, "")
    major, minor, patch, pre = m.groups()
    # a final version sorts after its previews: 1.2.0-beta < 1.2.0
    return (int(major), int(minor), int(patch), 0 if pre else 1, pre or "")


def load_components():
    """components.json: each entry gets its total size; the launcher installs from 'sources' and checks 'files'."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "components.json")
    with open(path, encoding="utf-8") as f:
        items = json.load(f)["components"]
    for c in items:
        c["size"] = sum(f["size"] for f in c["files"])
    return items


def main(out_dir):
    found = {}
    for rel in releases():
        if rel.get("draft"):
            continue
        assets = {a["name"]: a for a in rel.get("assets", [])}
        if "release.json" not in assets:
            continue  # not made by a program repo (e.g. a hand-made release): ignore
        info = json.loads(get(assets["release.json"]["url"], "application/octet-stream"))
        z = assets.get(info["zip"]["name"])
        if not z:
            print(f"skipped {rel['tag_name']}: its zip is missing", file=sys.stderr)
            continue
        entry = {
            "version": info["version"],
            "prerelease": bool(info.get("prerelease")),
            "tag": rel["tag_name"],
            "published": rel.get("published_at"),
            "notes": rel.get("body") or "",
            "page": rel["html_url"],
            "zip": {"name": z["name"], "url": z["browser_download_url"],
                    "sha256": info["zip"]["sha256"], "size": z["size"]},
        }
        p = found.setdefault(info["key"], {"versions": []})
        # program details come from its newest release
        if not p.get("_newest") or version_key(info["version"]) > version_key(p["_newest"]):
            p["_newest"] = info["version"]
            for k in ("kind", "key", "name", "summary", "summary_ar", "exe", "requires"):
                p[k] = info.get(k)
        p["versions"].append(entry)

    programs, components = [], []
    for key in sorted(found):
        p = found[key]
        p.pop("_newest", None)
        p["versions"].sort(key=lambda e: version_key(e["version"]), reverse=True)
        finals = [e for e in p["versions"] if not e["prerelease"]]
        p["latest"] = finals[0] if finals else None
        newest = p["versions"][0]
        p["preview"] = newest if newest["prerelease"] and (not finals or version_key(newest["version"]) > version_key(finals[0]["version"])) else None
        (components if p.get("kind") == "component" else programs).append(p)

    known = {c["key"] for c in components}
    components += [c for c in load_components() if c["key"] not in known]
    components.sort(key=lambda c: c["key"])

    index = {
        "schema": 1,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repo": REPO,
        "programs": programs,
        "components": components,
    }
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    print(f"index.json: {len(programs)} programs, {len(components)} components")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "_site")
