#!/usr/bin/env python3
"""Create, update and publish Zenodo records for the RDC 2026 contributions.

  python3 zenodo/draft.py draft zenodo/talk.json      create or update the draft, upload missing files
  python3 zenodo/draft.py publish zenodo/talk.json    publish, then ask the community to include it

The token is read from ~/.config/zenodo/token (scopes deposit:write and
deposit:actions). The record id of each draft is kept in zenodo/state.json,
so a second run updates the same draft. A metadata file is the body of a
Zenodo record plus two keys of its own: "_files" (paths relative to the
metadata file, or [path, name on Zenodo]) and "_community" (community slug).

The files in zenodo/files/ are not in git. The talk files are rendered from
zenodo/deck-zenodo.qmd, a copy of talk/ledger/deck.qmd without the two photos
that show people: copy it into talk/ledger/, render it and print the PDF as
described in talk/README.md. The workshop zip is `git archive` of
gitforsci-rdc/website at its tag v0.1.0.
"""
import json
import pathlib
import sys
import urllib.error
import urllib.request

API = "https://zenodo.org/api"
HERE = pathlib.Path(__file__).resolve().parent
STATE = HERE / "state.json"
TOKEN = (pathlib.Path.home() / ".config/zenodo/token").read_text().strip()


def call(method, url, body=None, data=None, length=None):
    headers = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.inveniordm.v1+json"}
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    elif data is not None:
        headers["Content-Type"] = "application/octet-stream"
        headers["Content-Length"] = str(length)
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req) as res:
            text = res.read().decode()
    except urllib.error.HTTPError as err:
        sys.exit(f"{method} {url}\n{err.code} {err.read().decode()[:2000]}")
    return json.loads(text) if text else {}


def load(path):
    meta = json.loads(pathlib.Path(path).read_text())
    files = [f if isinstance(f, list) else [f, pathlib.Path(f).name] for f in meta.pop("_files", [])]
    community = meta.pop("_community", None)
    return meta, files, community


def state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def draft(path):
    meta, files, _ = load(path)
    key = pathlib.Path(path).stem
    st = state()
    if key in st:
        rec = call("PUT", f"{API}/records/{st[key]}/draft", body=meta)
    else:
        rec = call("POST", f"{API}/records", body=meta)
        st[key] = rec["id"]
        STATE.write_text(json.dumps(st, indent=2) + "\n")
    rid = rec["id"]
    for err in rec.get("errors", []):
        print("metadata problem:", err)
    have = {e["key"] for e in call("GET", f"{API}/records/{rid}/draft/files").get("entries", [])}
    for src, name in files:
        if name in have:
            print("already there:", name)
            continue
        src = (pathlib.Path(path).resolve().parent / src).resolve()
        call("POST", f"{API}/records/{rid}/draft/files", body=[{"key": name}])
        with open(src, "rb") as fh:
            call("PUT", f"{API}/records/{rid}/draft/files/{name}/content", data=fh, length=src.stat().st_size)
        call("POST", f"{API}/records/{rid}/draft/files/{name}/commit")
        print("uploaded:", name)
    print(f"draft: https://zenodo.org/uploads/{rid}")


def publish(path):
    _, _, community = load(path)
    rid = state()[pathlib.Path(path).stem]
    rec = call("POST", f"{API}/records/{rid}/draft/actions/publish")
    print("published:", rec["links"]["self_html"], rec["pids"]["doi"]["identifier"])
    if community:
        call("POST", f"{API}/records/{rid}/communities", body={"communities": [{"id": community}]})
        print("inclusion requested:", community)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("draft", "publish"):
        sys.exit(__doc__)
    {"draft": draft, "publish": publish}[sys.argv[1]](sys.argv[2])
