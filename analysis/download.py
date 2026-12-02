"""Download only the four public Kaggle tables used here, pinned to version 257."""
import argparse
import csv
import hashlib
import json
import shutil
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

PERIODS = [str(y) for y in range(2016, 2026)] + [f"2026{m:02d}" for m in range(1, 10)]
TABLES = ["main_metadata", "picks_bans", "teams", "radiant_gold_adv"]
ROOT = Path(__file__).resolve().parents[1]
VERSION = 257
SLUG = "dota-2-pro-league-matches-2023"


def retrieve(dest, period, name, archive=None):
    path = dest / period / (name + ".csv")
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    if not path.exists() and archive is not None:
        with zipfile.ZipFile(archive) as z, z.open(f"{period}/{name}.csv") as src, part.open("wb") as out:
            shutil.copyfileobj(src, out)
        part.replace(path)
    if not path.exists():
        args = dict(ownerSlug="bwandowando", datasetSlug=SLUG, datasetVersionNumber=VERSION,
                    fileName=f"{period}/{name}.csv")
        request = Request("https://api.kaggle.com/v1/datasets.DatasetApiService/DownloadDataset",
                          data=json.dumps(args).encode(), headers={"Content-Type": "application/json", "User-Agent": "kaggle-api-v1.7.4"})
        for attempt in range(3):
            try:
                with urlopen(request, timeout=100) as response, part.open("wb") as out:
                    shutil.copyfileobj(response, out)
                    size = response.headers.get("Content-Length")
                if size and part.stat().st_size != int(size):
                    raise OSError(f"Incomplete download of {path.name}")
                with part.open(encoding="utf-8-sig", newline="") as stream:
                    if "match_id" not in next(csv.reader(stream)):
                        raise ValueError(f"Unexpected table header in {period}/{name}")
                part.replace(path)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)
    with path.open("rb") as stream:
        return f"{period}/{name}.csv", hashlib.file_digest(stream, "sha256").hexdigest()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("destination", type=Path, nargs="?", default=ROOT / "work/raw")
    ap.add_argument("--archive", type=Path, help="Extract the 76 required files from a local v257 archive")
    args = ap.parse_args()
    with ThreadPoolExecutor(6) as pool:
        jobs = [pool.submit(retrieve, args.destination, p, t, args.archive) for p in PERIODS for t in TABLES]
        rows = [job.result() for job in jobs]
    recorded = ROOT / "analysis" / "source-files.sha256"
    checksums = "".join(f"{digest}  {key}\n" for key, digest in sorted(rows))
    if recorded.exists() and checksums != recorded.read_text(encoding="ascii"):
        raise ValueError("Downloaded files differ from the published source manifest")
    (args.destination / "source-files.sha256").write_text(checksums, encoding="ascii")
    print(f"Verified {len(rows)} source tables from Kaggle v{VERSION}.")
