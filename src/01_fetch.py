"""Step 1: download the data.

Saves every answer from the UN Comtrade public API exactly as it arrives, and lists
each file in MANIFEST.csv with its address, time, size and sha256 hash. Files that
are already saved are skipped, so a run that stopped can be continued.

Run:  python -I -X utf8 src/01_fetch.py data/raw
"""
import csv
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://comtradeapi.un.org/public/v1/"
CODE_LISTS = "https://comtradeapi.un.org/files/v1/app/reference/"
WAIT_SECONDS = 3.5  # the free API refuses faster calls (HTTP 429)
ROW_LIMIT = 500     # the free API never returns more rows than this in one call

COLOMBIA, SOUTH_AFRICA, ISRAEL = 170, 710, 376
EXPORTERS = (COLOMBIA, SOUTH_AFRICA)
RUSSIA, KAZAKHSTAN, AUSTRALIA, NETHERLANDS, CHINA = 643, 398, 36, 528, 156
YEARS = range(2019, 2026)
FIRST_MONTH = 201901
COAL = "2701"               # customs (HS) code for coal of every kind
BITUMINOUS_COAL = "270112"  # one part of 2701

MANIFEST_COLUMNS = ["file", "url", "fetched_at_utc", "bytes", "sha256"]


def main(raw_folder):
    raw = Path(raw_folder)
    raw.mkdir(parents=True, exist_ok=True)
    manifest = read_manifest(raw)

    # Names for the country codes, and the list of periods each country has reported.
    save_all(raw, manifest, reference_files())

    # The smaller pulls first, then the main dataset.
    save_all(raw, manifest, yearly_exports("B_yearly", COAL))
    save_all(raw, manifest, exports_to_israel())
    save_all(raw, manifest, israel_imports())
    save_all(raw, manifest, yearly_exports("E_yearly_270112", BITUMINOUS_COAL))
    save_all(raw, manifest, monthly_exports(raw))
    print(f"Done: {len(manifest)} files in {raw / 'MANIFEST.csv'}")


# --- What to download: each function gives (file name, address) pairs -------------------

def reference_files():
    yield "reference/Reporters.json", CODE_LISTS + "Reporters.json"
    yield "reference/partnerAreas.json", CODE_LISTS + "partnerAreas.json"
    for country in (*EXPORTERS, ISRAEL, RUSSIA, KAZAKHSTAN, AUSTRALIA, NETHERLANDS, CHINA):
        for freq in ("A", "M"):  # A = yearly, M = monthly
            yield (f"reference/available_{freq}_{country}.json",
                   f"{API}getDa/C/{freq}/HS?reporterCode={country}")


def monthly_exports(raw):
    """Pull A, the main dataset: coal to every destination, month by month."""
    for country in EXPORTERS:
        for month in available_months(raw, country):
            yield (f"A_monthly/{country}_{month}.json",
                   preview("M", period=month, cmdCode=COAL, flowCode="X", reporterCode=country))


def yearly_exports(folder, product):
    """Pulls B and E: the same two countries by year, to check the months."""
    for country in EXPORTERS:
        for year in YEARS:
            yield (f"{folder}/{country}_{year}.json",
                   preview("A", period=year, cmdCode=product, flowCode="X", reporterCode=country))


def exports_to_israel():
    """Pull C: every country that reported coal exports to Israel."""
    for year in YEARS:
        yield (f"C_to_israel/A_{year}.json",
               preview("A", period=year, partnerCode=ISRAEL, cmdCode=COAL, flowCode="X"))
    for month in months_between(202309, 202603):
        yield (f"C_to_israel/M_{month}.json",
               preview("M", period=month, partnerCode=ISRAEL, cmdCode=COAL, flowCode="X"))


def israel_imports():
    """Pull D: the coal imports that Israel itself reported."""
    for year in YEARS:
        yield (f"D_israel_imports/{year}.json",
               preview("A", reporterCode=ISRAEL, period=year, cmdCode=COAL, flowCode="M"))


# --- Helpers ----------------------------------------------------------------------------

def preview(freq, **query):
    return f"{API}preview/C/{freq}/HS?" + "&".join(f"{k}={v}" for k, v in query.items())


def available_months(raw, country):
    answer = json.loads((raw / f"reference/available_M_{country}.json").read_bytes())
    return sorted({row["period"] for row in answer["data"] if row["period"] >= FIRST_MONTH})


def months_between(first, last):
    return [y * 100 + m for y in range(first // 100, last // 100 + 1) for m in range(1, 13)
            if first <= y * 100 + m <= last]


def read_manifest(raw):
    path = raw / "MANIFEST.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as file:
        return {row["file"]: row for row in csv.DictReader(file)}


def write_manifest(raw, manifest):
    with (raw / "MANIFEST.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, MANIFEST_COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(manifest[name] for name in sorted(manifest))


def save_all(raw, manifest, downloads):
    for name, url in downloads:
        path = raw / name
        if name in manifest and path.exists() and sha256(path.read_bytes()) == manifest[name]["sha256"]:
            continue
        body = download(url)
        rows = count_rows(url, body)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        manifest[name] = {
            "file": name, "url": url, "bytes": len(body), "sha256": sha256(body),
            "fetched_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        write_manifest(raw, manifest)
        print(f"{name}: {rows} rows, {len(body)} bytes", flush=True)
        time.sleep(WAIT_SECONDS)


def download(url):
    """Get one address. If the API says 'too many calls', wait a minute and try once more."""
    try:
        return urllib.request.urlopen(url, timeout=90).read()
    except urllib.error.HTTPError as problem:
        if problem.code != 429:
            raise
    print("Too many calls (HTTP 429). Waiting 60 seconds, then one more try.", flush=True)
    time.sleep(60)
    return urllib.request.urlopen(url, timeout=90).read()


def count_rows(url, body):
    """Stop if the answer is an error message or may have been cut at the row limit."""
    answer = json.loads(body.decode("utf-8-sig"))
    if answer.get("error"):
        sys.exit(f"The API answered with an error: {answer['error']}\n{url}")
    rows = len(answer["results"] if "results" in answer else answer["data"])
    if "/preview/" in url and rows >= ROW_LIMIT:
        sys.exit(f"{rows} rows, so the answer may be cut off\n{url}")
    return rows


def sha256(body):
    return hashlib.sha256(body).hexdigest()


if __name__ == "__main__":
    main(sys.argv[1])
