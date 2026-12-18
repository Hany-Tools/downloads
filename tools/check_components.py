"""Checks components.json against the real downloads.

Downloads every source, checks its size / SHA-256 when they are given, unpacks what a zip source
'take's, and checks every resulting file against the 'files' list (size + SHA-256). Every file in
'files' must be produced by exactly one source. Nothing is kept: files are hashed while they stream
and zips go to a temporary folder.

    python tools/check_components.py [components.json] [--only key,key]

A source marked "private" is read through the GitHub API with GH_TOKEN (a token that can read
Hany-Tools/components); without such a token it is reported as skipped, and its files are not checked.
Exit code 1 if anything does not match.
"""
import hashlib
import json
import os
import re
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

TOKEN = os.environ.get("GH_TOKEN", "")
CHUNK = 1 << 22


def open_url(url, private):
    headers = {"User-Agent": "hany-tools-components-check"}
    if private:
        m = re.match(r"https://github\.com/([^/]+/[^/]+)/releases/download/([^/]+)/(.+)$", url)
        if not m or not TOKEN:
            return None
        repo, tag, name = m.groups()
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/tags/{tag}",
                                     headers={**headers, "Authorization": "Bearer " + TOKEN,
                                              "Accept": "application/vnd.github+json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                rel = json.load(r)
        except urllib.error.HTTPError:
            return None     # this token cannot see the private repo
        asset = next((a for a in rel.get("assets", []) if a["name"] == name), None)
        if not asset:
            raise RuntimeError(f"{name} is not in release {tag} of {repo}")
        url = asset["url"]
        headers.update({"Authorization": "Bearer " + TOKEN, "Accept": "application/octet-stream"})
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120)


def stream(resp, out=None):
    """Reads a response to the end; returns (size, sha256); writes to 'out' when given."""
    h, n = hashlib.sha256(), 0
    while True:
        b = resp.read(CHUNK)
        if not b:
            return n, h.hexdigest()
        h.update(b)
        n += len(b)
        if out:
            out.write(b)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    only = None
    if "--only" in sys.argv:
        only = set(sys.argv[sys.argv.index("--only") + 1].split(","))
        args = [a for a in args if a != sys.argv[sys.argv.index("--only") + 1]]
    path = args[0] if args else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "components.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    bad = 0

    def fail(msg):
        nonlocal bad
        bad += 1
        print("  FAIL  " + msg)

    keys = [c["key"] for c in data["components"]]
    if len(keys) != len(set(keys)):
        fail("duplicate component keys")

    for c in data["components"]:
        if only and c["key"] not in only:
            continue
        print(f"{c['key']} {c['version']}")
        if c.get("managed_by"):
            print(f"  ok    downloaded by {c['managed_by']} itself, nothing to check here")
            continue
        want = {f["path"]: f for f in c["files"]}
        got, skipped = {}, set()

        def produced(dest, size, sha):
            if dest in got:
                fail(f"{dest} comes from two sources")
            got[dest] = (size, sha)

        for s in c["sources"]:
            private = bool(s.get("private"))
            dests = [s["to"]] if s["type"] == "file" else list(s["take"].values())
            resp = open_url(s["url"], private)
            if resp is None:
                print(f"  skip  {s['url']} (private: needs a GH_TOKEN that can read it)")
                skipped.update(dests)
                continue
            with resp:
                if s["type"] == "file":
                    size, sha = stream(resp)
                    produced(s["to"], size, sha)
                    continue
                with tempfile.TemporaryDirectory() as tmp:
                    zp = os.path.join(tmp, "source.zip")
                    with open(zp, "wb") as out:
                        size, sha = stream(resp, out)
                    if "size" in s and size != s["size"]:
                        fail(f"{s['url']}: {size} bytes, expected {s['size']}")
                    if "sha256" in s and sha != s["sha256"]:
                        fail(f"{s['url']}: sha256 {sha}, expected {s['sha256']}")
                    with zipfile.ZipFile(zp) as z:
                        names = {i.filename: i for i in z.infolist()}
                        for inner, dest in s["take"].items():
                            # an entry may sit under one top folder (e.g. jellyfin-ffmpeg_x/ffmpeg.exe)
                            hit = inner if inner in names else next(
                                (n for n in names if n.endswith("/" + inner) and n.count("/") == inner.count("/") + 1), None)
                            if not hit:
                                fail(f"{inner} is not in {s['url']}")
                                continue
                            with z.open(hit) as e:
                                produced(dest, *stream(e))
            print(f"  ok    read {s['url']}")

        for dest, f in want.items():
            if dest in skipped:
                continue
            if dest not in got:
                fail(f"{dest}: no source gives it")
                continue
            size, sha = got[dest]
            if (size, sha) != (f["size"], f["sha256"]):
                fail(f"{dest}: {size} bytes sha256 {sha}, expected {f['size']} {f['sha256']}")
            else:
                print(f"  ok    {dest}")
        for dest in got:
            if dest not in want:
                fail(f"{dest} is produced but not listed in 'files'")

    print("ALL OK" if not bad else f"{bad} problem(s)")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
