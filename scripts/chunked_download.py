"""Chunked robust downloader: 20 MB HTTP Range chunks via requests.

Alternative to scripts/download_raw.py for networks that drop long-lived
connections mid-transfer. Each file is fetched as a series of short independent
HTTP Range requests, resuming a partial file at its current size and verifying
every chunk length, so an interrupted transfer costs one chunk rather than the
whole file.

Usage (from the repository root):

    python scripts/download_raw.py            # simple path: curl per file
    python scripts/chunked_download.py        # this script: ranged + resumable

Both read data/stac_manifest.json (written by scripts/fetch_manifest.py) and
write the same 24 files into data/raw/, so they are interchangeable and can be
used to finish each other's partial downloads.

Optionally takes a TSV file of "url<TAB>dest" lines as argv[1] to restrict the
job list -- useful for splitting the work across two parallel runs. With no
argument the whole manifest is downloaded.
"""
import json
import os
import sys
import time
import requests

CHUNK = 20 * 1024 * 1024

from claim_config import BASE  # repository root unless CLAIM_DIR is set
DATA = f"{BASE}/data"
RAW = f"{DATA}/raw"
os.makedirs(RAW, exist_ok=True)

BANDS = [("B04", "B04_red_10m"), ("B08", "B08_nir_10m"), ("SCL", "SCL_20m")]


def jobs_from_manifest():
    """(url, dest) for every band file in the STAC manifest."""
    with open(f"{DATA}/stac_manifest.json", encoding="utf-8") as f:
        manifest = json.load(f)
    out = []
    for rec in manifest:
        tile = rec["mgrs_tile"].replace("MGRS-", "")
        for band, key in BANDS:
            out.append((rec["assets"][key],
                        f"{RAW}/{rec['date']}_{tile}_{band}.tif"))
    return out


def jobs_from_tsv(path):
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                url, dest = line.split("\t")
                out.append((url, dest))
    return out


JOBS = jobs_from_tsv(sys.argv[1]) if len(sys.argv) > 1 else jobs_from_manifest()

def emit(msg):
    print(msg, flush=True)

def complete(dest):
    if not os.path.exists(dest):
        return False
    s = os.path.getsize(dest)
    return s > 1_000_000 if "_SCL.tif" in dest else s > 200_000_000

s = requests.Session()
s.trust_env = True

def remote_size(url):
    # The 1-byte Range GET comes FIRST because some networks and proxies stall
    # HEAD requests entirely while ranged GETs still succeed. Timeouts are
    # generous: time-to-first-byte can exceed 60 s on a slow link.
    try:  # 1-byte Range GET, parse Content-Range "bytes 0-0/<total>"
        r = s.get(url, headers={"Range": "bytes=0-0"}, timeout=150, stream=True)
        cr = r.headers.get("Content-Range", "")
        if "/" in cr:
            return int(cr.rsplit("/", 1)[1])
        cl = r.headers.get("Content-Length")
        if cl and r.status_code == 200:
            return int(cl)
    except Exception:
        pass
    try:
        h = s.head(url, timeout=60, allow_redirects=True)
        cl = h.headers.get("Content-Length")
        if cl:
            return int(cl)
    except Exception:
        pass
    return 0

emit(f"{len(JOBS)} files to fetch -> {RAW}")
for url, dest in JOBS:
    total = remote_size(url)
    local = os.path.getsize(dest) if os.path.exists(dest) else 0
    if not total:
        # Never download blind: without the remote size we cannot know the end
        # of the file, and appending past EOF would corrupt good files.
        emit(f"size unknown, skipping (proxy?): {os.path.basename(dest)}")
        continue
    if local == total:
        emit(f"exists: {os.path.basename(dest)}")
        continue
    if total and local > total:
        emit(f"oversize local file, truncating: {os.path.basename(dest)}")
        open(dest, "wb").close()
        local = 0
    if local > 0:
        emit(f"resuming: {os.path.basename(dest)} at {local/1e6:.0f}MB of {total/1e6:.0f}MB")
    ok = True
    with open(dest, "ab") as f:
        pos = local
        while not total or pos < total:
            end = pos + CHUNK - 1
            if total:
                end = min(end, total - 1)
            for attempt in range(12):
                try:
                    r = s.get(url, headers={"Range": f"bytes={pos}-{end}"},
                              timeout=300, stream=True)
                    if r.status_code not in (200, 206):
                        raise RuntimeError(f"HTTP {r.status_code}")
                    data = r.content
                    if r.status_code == 200:
                        # Whole-body response. When pos == 0 the file is new/empty,
                        # so writing it is correct. When pos > 0 the server ignored
                        # the Range request: NEVER append a full body to a partial
                        # file (that corrupts it into partial + full). Restart the
                        # file in write mode instead.
                        if total and len(data) != total:
                            raise RuntimeError(f"short full-body {len(data)}/{total}")
                        if pos > 0:
                            f.close()
                            with open(dest, "wb") as fw:
                                fw.write(data)
                                fw.flush()
                            emit(f"server ignored Range, restarted from scratch: "
                                 f"{os.path.basename(dest)}")
                        else:
                            f.write(data)
                            f.flush()
                        pos = len(data)
                        break  # whole body received, nothing more to fetch
                    # status 206: partial content, chunk length must match
                    if total and len(data) != end - pos + 1:
                        raise RuntimeError(f"short chunk {len(data)}")
                    f.write(data); f.flush()
                    pos += len(data)
                    break
                except Exception as e:
                    if attempt == 11:
                        emit(f"CHUNK FAILED {dest} @ {pos}: {e}")
                        ok = False
                    time.sleep(3 * (attempt + 1))
            if not ok:
                break
            if r.status_code == 200:
                break  # whole body received; loop guard is redundant now
    if ok:
        emit(f"done: {os.path.basename(dest)} {os.path.getsize(dest)/1e6:.0f}MB")
    else:
        emit(f"INCOMPLETE: {dest}")
emit("chunked download finished")
