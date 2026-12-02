#!/usr/bin/env python3
"""Download the PALM model system source from gitlab.palm-model.org file by file.

The PALM GitLab does not allow anonymous git clone (401) or release archive
downloads (406), but its file list API and raw files are open. This rebuilds
the source tree from those, keeping executable bits and symlinks.

usage: fetch_palm.py TAG DEST
"""
import json, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

HOST = "https://gitlab.palm-model.org"
PROJ = "releases%2Fpalm_model_system"
RAW = HOST + "/releases/palm_model_system/-/raw/{tag}/{path}"


def get(url, tries=6):
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except Exception as e:  # network blips / rate limits: back off and retry
            if i == tries - 1:
                raise RuntimeError(f"{url}: {e}")
            time.sleep(2 ** i)


def tree(tag):
    out, page = [], 1
    while True:
        url = (f"{HOST}/api/v4/projects/{PROJ}/repository/tree"
               f"?ref={urllib.parse.quote(tag)}&recursive=true&per_page=100&page={page}")
        items = json.loads(get(url))
        out += items
        if len(items) < 100:
            return out
        page += 1


def main():
    tag, dest = sys.argv[1], sys.argv[2]
    blobs = [x for x in tree(tag) if x["type"] == "blob"]
    if len(blobs) < 1000:
        sys.exit(f"Only {len(blobs)} files listed for {tag} - not a full PALM tree")
    links = [b for b in blobs if b["mode"] == "120000"]
    files = [b for b in blobs if b["mode"] != "120000"]
    print(f"PALM {tag}: {len(files)} files, {len(links)} symlinks")

    def fetch(b):
        data = get(RAW.format(tag=urllib.parse.quote(tag), path=urllib.parse.quote(b["path"])))
        return b, data

    with ThreadPoolExecutor(8) as ex:
        results = list(ex.map(fetch, blobs))
    for b, data in results:
        p = os.path.join(dest, b["path"])
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if b["mode"] == "120000":
            continue
        with open(p, "wb") as f:
            f.write(data)
        if b["mode"] == "100755":
            os.chmod(p, 0o755)
    for b, data in results:          # symlinks last; raw content is the link target
        if b["mode"] != "120000":
            continue
        p = os.path.join(dest, b["path"])
        if os.path.lexists(p):
            os.remove(p)
        os.symlink(data.decode().strip(), p)
    missing = [b["path"] for b in files if not os.path.isfile(os.path.join(dest, b["path"]))]
    if missing:
        sys.exit(f"{len(missing)} files missing, e.g. {missing[:5]}")
    for need in ("install", "VERSION", "packages/palm/model"):
        if not os.path.exists(os.path.join(dest, need)):
            sys.exit(f"Missing {need} after download")
    print("Downloaded to", dest, "| VERSION:", open(os.path.join(dest, "VERSION")).read().strip())


if __name__ == "__main__":
    main()
