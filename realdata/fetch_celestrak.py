#!/usr/bin/env python3
"""
T-1038 real-world satellites, phase 1: build the orbit payload from CelesTrak GP data (OMM, CSV).

Standard library only (Python 3.8+). Respects the CelesTrak usage policy (https://celestrak.org/usage-policy.php):
  * a generic User-Agent, no personal data ("SpaceDomainDataBuilder/1.0");
  * at most ONE request per source query (a GROUP or an INTDES launch) per run;
  * never more than once per 2 hours: every response is cached on disk and a cache younger than 2 h is used
    instead of the network (--max-age-h can only make that LONGER, never shorter);
  * stops at the first non-200 answer (403 = blocked, 5xx = wait at least 15 min) and never retries in a loop.

Output: the UNSIGNED payload (orbits body).  sign.py adds the SHA-256 / Ed25519 trailer.

    python3 fetch_celestrak.py --out build/orbits_v1.body.json
    python3 validate.py build/orbits_v1.body.json
    REALDATA_SIGNING_KEY=... python3 sign.py build/orbits_v1.body.json build/orbits_v1.json

Orbital data: U.S. Space Force / USSPACECOM basic SSA data, distributed by CelesTrak (T.S. Kelso).
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
USER_AGENT = "SpaceDomainDataBuilder/1.0"
BASE_URL = "https://celestrak.org/NORAD/elements/gp.php"
MIN_CACHE_AGE_S = 2 * 3600          # CelesTrak updates GP data every 2 h: never ask more often
SCHEMA = 1
FIELDS = ["norad", "name", "type", "epoch", "n", "e", "i", "raan", "argp", "m", "bstar", "ndot", "nddot", "elset", "rev", "cls", "desc"]


class FetchError(Exception):
    pass


def cache_path(cache_dir, query, value):
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in value.lower())
    return os.path.join(cache_dir, "%s_%s.csv" % (query.lower(), safe))


def fetch_source(query, value, cache_dir, max_age_s=MIN_CACHE_AGE_S, offline=False, log=print):
    """One CSV answer for GROUP=... / INTDES=..., from the cache when it is younger than max_age_s."""
    if query not in ("GROUP", "INTDES"):
        raise FetchError("unsupported query " + query)
    os.makedirs(cache_dir, exist_ok=True)
    path = cache_path(cache_dir, query, value)
    max_age_s = max(max_age_s, MIN_CACHE_AGE_S)
    if os.path.exists(path):
        age = time.time() - os.path.getmtime(path)
        if age < max_age_s or offline:
            log("cache  %s=%s (%.0f min old)" % (query, value, age / 60.0))
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
    if offline:
        raise FetchError("offline and no cache for %s=%s" % (query, value))
    url = "%s?%s=%s&FORMAT=csv" % (BASE_URL, query, urllib.request.quote(value))
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
    log("fetch  " + url)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            if r.status != 200:
                raise FetchError("HTTP %d for %s" % (r.status, url))
            text = r.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        hint = " (blocked: stop and check the usage policy)" if e.code == 403 else (" (server busy: wait at least 15 min)" if e.code >= 500 else "")
        raise FetchError("HTTP %d for %s%s" % (e.code, url, hint))
    except urllib.error.URLError as e:
        raise FetchError("network error for %s: %s" % (url, e))
    if not text.startswith("OBJECT_NAME"):
        # CelesTrak answers "No GP data found" (or an HTML notice) with status 200 for unknown queries
        raise FetchError("unexpected answer for %s: %r" % (url, text[:80]))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)
    return text


def parse_csv(text):
    rows = {}
    for r in csv.DictReader(io.StringIO(text)):
        try:
            rows[int(r["NORAD_CAT_ID"])] = r
        except (KeyError, ValueError):
            continue
    return rows


def num(s, default=0.0):
    try:
        return float(s)
    except (TypeError, ValueError):
        return default


def compact(x, digits):
    """Round, then drop a trailing '.0' so the JSON stays small."""
    v = round(x, digits)
    return int(v) if v == int(v) and abs(v) < 1e15 else v


def row_to_object(norad, row, entry, types):
    epoch = row["EPOCH"].strip()
    if not epoch.endswith("Z"):
        epoch += "Z"
    t = entry.get("type", "satellite")
    if t not in types:
        raise FetchError("catalog entry %d has unknown type %s" % (norad, t))
    return [
        norad,
        entry.get("name") or row["OBJECT_NAME"].strip(),
        t,
        epoch,
        compact(num(row["MEAN_MOTION"]), 8),
        compact(num(row["ECCENTRICITY"]), 7),
        compact(num(row["INCLINATION"]), 4),
        compact(num(row["RA_OF_ASC_NODE"]), 4),
        compact(num(row["ARG_OF_PERICENTER"]), 4),
        compact(num(row["MEAN_ANOMALY"]), 4),
        float("%.5e" % num(row["BSTAR"])) if num(row["BSTAR"]) != 0 else 0,
        float("%.5e" % num(row["MEAN_MOTION_DOT"])) if num(row["MEAN_MOTION_DOT"]) != 0 else 0,
        float("%.5e" % num(row["MEAN_MOTION_DDOT"])) if num(row["MEAN_MOTION_DDOT"]) != 0 else 0,
        int(num(row.get("ELEMENT_SET_NO"), 0)),
        int(num(row.get("REV_AT_EPOCH"), 0)),
        (row.get("CLASSIFICATION_TYPE") or "U").strip()[:1] or "U",
        entry.get("desc", ""),
    ]


def load_catalog(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build(catalog, cache_dir, max_age_s=MIN_CACHE_AGE_S, offline=False, log=print, now=None):
    rows = {}
    for src in catalog["sources"]:
        text = fetch_source(src["query"], src["value"], cache_dir, max_age_s, offline, log)
        got = parse_csv(text)
        log("        %d objects" % len(got))
        for k, v in got.items():
            rows.setdefault(k, v)
    types = catalog["types"]
    objects, missing = [], []
    for entry in catalog["objects"]:
        norad = int(entry["norad"])
        row = rows.get(norad)
        if row is None:
            missing.append(norad)
            continue
        objects.append(row_to_object(norad, row, entry, types))
    now = now or dt.datetime.now(dt.timezone.utc)
    body = {
        "schema": SCHEMA,
        "generated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": catalog["credit"],
        "count": len(objects),
        "types": types,
        "fields": FIELDS,
        "objects": objects,
    }
    return body, missing


def dumps_body(body):
    """The canonical compact text of a body (sign.py appends the trailer to exactly these bytes)."""
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--catalog", default=os.path.join(HERE, "catalog.json"))
    ap.add_argument("--cache", default=os.path.join(HERE, ".cache"))
    ap.add_argument("--out", default=os.path.join(HERE, "build", "orbits_v1.body.json"))
    ap.add_argument("--max-age-h", type=float, default=2.0, help="use cached answers younger than this (never below 2 h)")
    ap.add_argument("--offline", action="store_true", help="use only the cache")
    args = ap.parse_args(argv)
    catalog = load_catalog(args.catalog)
    try:
        body, missing = build(catalog, args.cache, args.max_age_h * 3600.0, args.offline)
    except FetchError as e:
        print("ERROR: " + str(e), file=sys.stderr)
        return 2
    if missing:
        print("note: %d catalog objects not in the data (decayed or renamed): %s" % (len(missing), ", ".join(str(m) for m in missing[:20])), file=sys.stderr)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(dumps_body(body))
    print("wrote %s: %d objects, %d bytes" % (args.out, body["count"], os.path.getsize(args.out)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
