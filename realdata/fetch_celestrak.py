#!/usr/bin/env python3
"""
T-1038 real-world satellites, phase 1: build the orbit payload from CelesTrak GP data (OMM, CSV).

Standard library only (Python 3.8+). Respects the CelesTrak usage policy (https://celestrak.org/usage-policy.php):
  * a generic User-Agent, no personal data ("SpaceDomainDataBuilder/1.0");
  * at most ONE request per source query (a GROUP or an INTDES launch) per run;
  * never more than once per 2 hours: every response is cached on disk and a cache younger than 2 h is used
    instead of the network (--max-age-h can only make that LONGER, never shorter);
  * stops at the first non-200 answer (403 = blocked, 5xx = wait at least 15 min) and never retries in a loop.

T-1094 (D-1094): with --out-v2 every run also asks for CelesTrak's new-launch group (catalog big.recent.group = GROUP=last-30-days:
every object of the launches of the last 30 days) - one more request, same cache rule - so a new launch (a visiting vehicle, a new station
module, a spaceplane, its rocket body) is a dot in the next file, at most 3 hours after CelesTrak lists it. Those objects get flags bit 1 (value 2;
value 4, bit 2, for visiting vehicles by tables.VISITING) and are drawn right after the priority groups, with caps per constellation and for debris.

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

import tables
import v2format

HERE = os.path.dirname(os.path.abspath(__file__))
USER_AGENT = "SpaceDomainDataBuilder/1.0"
BASE_URL = "https://celestrak.org/NORAD/elements/gp.php"
MIN_CACHE_AGE_S = 2 * 3600          # CelesTrak updates GP data every 2 h: never ask more often
SCHEMA = 1                          # orbits_v1.json stays schema 1 (T-1042 adds only trailing items and extra keys)
FIELDS = ["norad", "name", "type", "epoch", "n", "e", "i", "raan", "argp", "m", "bstar", "ndot", "nddot", "elset", "rev", "cls", "desc"]
# T-1042: appended to every v1 object array AFTER the 17 FIELDS ("fields" stays the same 17 names, so app builds from T-1038 read the file unchanged:
# they check the field list and ignore extra array items); new builds read them through "extra_fields".
EXTRA_FIELDS = ["owner", "launch", "op"]


class FetchError(Exception):
    pass


def cache_path(cache_dir, query, value):
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in value.lower())
    return os.path.join(cache_dir, "%s_%s.csv" % (query.lower(), safe))


def fetch_source(query, value, cache_dir, max_age_s=MIN_CACHE_AGE_S, offline=False, log=print):
    """One CSV answer for GROUP=... / INTDES=... (or the SATCAT file: query "SATCAT", value = its URL), from the cache when it is younger than max_age_s."""
    if query not in ("GROUP", "INTDES", "SATCAT"):
        raise FetchError("unsupported query " + query)
    os.makedirs(cache_dir, exist_ok=True)
    path = cache_path(cache_dir, query, "all" if query == "SATCAT" else value)
    max_age_s = max(max_age_s, MIN_CACHE_AGE_S)
    if os.path.exists(path):
        age = time.time() - os.path.getmtime(path)
        if age < max_age_s or offline:
            log("cache  %s=%s (%.0f min old)" % (query, value, age / 60.0))
            with open(path, "r", encoding="utf-8") as f:
                return f.read()
    if offline:
        raise FetchError("offline and no cache for %s=%s" % (query, value))
    url = value if query == "SATCAT" else "%s?%s=%s&FORMAT=csv" % (BASE_URL, query, urllib.request.quote(value))
    if not url.startswith("https://celestrak.org/"):
        raise FetchError("refusing a non-CelesTrak address " + url)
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


def row_to_object(norad, row, entry, types, sat=None):
    epoch = row["EPOCH"].strip()
    if not epoch.endswith("Z"):
        epoch += "Z"
    t = entry.get("type", "satellite")
    if t not in types:
        raise FetchError("catalog entry %d has unknown type %s" % (norad, t))
    owner, year, _ = satcat_info(sat)
    op = entry.get("op") or tables.classify(row.get("OBJECT_NAME", ""), (sat or {}).get("OBJECT_TYPE", ""))[0]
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
        owner,
        year,
        op,
    ]


def satcat_info(sat):
    """(owner code, launch year, SATCAT object type) of a SATCAT row (None: unknown)."""
    if not sat:
        return "UNK", 0, ""
    owner = (sat.get("OWNER") or "UNK").strip() or "UNK"
    ld = (sat.get("LAUNCH_DATE") or "").strip()
    year = int(ld[:4]) if len(ld) >= 4 and ld[:4].isdigit() else 0
    return owner, year, (sat.get("OBJECT_TYPE") or "").strip()


def load_catalog(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def fetch_satcat(catalog, cache_dir, offline=False, log=print):
    """The SATCAT rows by catalogue number (one request; cached at least 24 h by default, never under 2 h). Empty when the catalogue has no 'big' block."""
    big = catalog.get("big") or {}
    sc = big.get("satcat")
    if not sc:
        return {}
    text = fetch_source("SATCAT", sc["url"], cache_dir, max(MIN_CACHE_AGE_S, float(sc.get("max_age_h", 24)) * 3600.0), offline, log)
    out = parse_csv(text)
    log("        %d SATCAT records" % len(out))
    return out


def recent_group(catalog):
    """T-1094: the CelesTrak group of new launches (big.recent.group, "last-30-days"), or None."""
    rc = (catalog.get("big") or {}).get("recent") or {}
    return rc.get("group") or None


def fetch_all(catalog, cache_dir, max_age_s, offline, log, with_big):
    """GP rows by number, the first group each number was seen in (the classifier uses it), and (T-1094) the numbers in the new-launch group.

    The new-launch group (big.recent.group, e.g. GROUP=last-30-days) is ONE more request per run, under the same cache rule as every group. Its rows are
    added like any source's, but it never becomes an object's classifier group (a new Starlink stays in its "active" family), and it is fetched last so
    the groups above keep their order."""
    rows, group_of, recent = {}, {}, set()
    srcs = list(catalog["sources"]) + (list((catalog.get("big") or {}).get("sources", [])) if with_big else [])
    rg = recent_group(catalog) if with_big else None
    if rg:
        srcs.append({"query": "GROUP", "value": rg, "_recent": True})
    for src in srcs:
        text = fetch_source(src["query"], src["value"], cache_dir, max_age_s, offline, log)
        got = parse_csv(text)
        log("        %d objects" % len(got))
        for k, v in got.items():
            rows.setdefault(k, v)
            if src.get("_recent"):
                recent.add(k)
            elif src["query"] == "GROUP":
                group_of.setdefault(k, src["value"])
    return rows, group_of, recent


def types_v2(catalog):
    t = dict(tables.TYPES_V2)
    for k, v in catalog["types"].items():
        if k not in t:
            t[k] = v
    return t


def build(catalog, cache_dir, max_age_s=MIN_CACHE_AGE_S, offline=False, log=print, now=None, satcat=None, fetched=None):
    rows = (fetched if fetched is not None else fetch_all(catalog, cache_dir, max_age_s, offline, log, False))[0]
    satcat = satcat or {}
    types = catalog["types"]
    objects, missing = [], []
    for entry in catalog["objects"]:
        norad = int(entry["norad"])
        row = rows.get(norad)
        if row is None:
            missing.append(norad)
            continue
        objects.append(row_to_object(norad, row, entry, types, satcat.get(norad)))
    now = now or dt.datetime.now(dt.timezone.utc)
    body = {
        "schema": SCHEMA,
        "generated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": catalog["credit"],
        "count": len(objects),
        "types": types,
        "fields": FIELDS,
        "extra_fields": EXTRA_FIELDS,
        "owners": owners_table({o[17] for o in objects}),
        "objects": objects,
    }
    return body, missing


def owners_table(codes):
    return {c: tables.owner_name(c, 2000) for c in sorted(codes)}


def _sample_even(lst, cap):
    """Every k-th of a list sorted by plane (inclination, RAAN), so a capped constellation keeps its shape."""
    if len(lst) <= cap:
        return lst
    lst = sorted(lst, key=lambda o: (round(o["i"], 1), o["raan"], o["norad"]))
    step = len(lst) / float(cap)
    return [lst[int(k * step)] for k in range(cap)]


def _interleave(lists):
    """Merge lists so any prefix holds each list in proportion to its size (the app's adaptive cap keeps a fair mix)."""
    keyed = []
    for li, lst in enumerate(lists):
        n = len(lst)
        for j, o in enumerate(lst):
            keyed.append(((j + 0.5) / n, li, o))
    keyed.sort(key=lambda t: (t[0], t[1]))
    return [t[2] for t in keyed]


def intdes_year(row):
    """T-1094: the launch year from the GP row's international designator ("2026-123A"), for objects too new for the daily SATCAT file (0 = none)."""
    oid = (row.get("OBJECT_ID") or "").strip()
    return int(oid[:4]) if len(oid) >= 5 and oid[:4].isdigit() and oid[4] == "-" else 0


def big_object(norad, row, sat, group, entry=None, recent=False):
    name = (entry or {}).get("name") or row["OBJECT_NAME"].strip()
    owner, year, st = satcat_info(sat)
    if year == 0:
        year = intdes_year(row)
    op, typ, fam = tables.classify(row["OBJECT_NAME"], st, group, owner)
    if entry:
        typ = entry.get("type", typ)
        op = entry.get("op") or op
    desc = (entry or {}).get("desc") or tables.generic_desc(op, typ)
    epoch = row["EPOCH"].strip().rstrip("Z") + "Z"
    return {
        "norad": norad, "name": name, "type": typ, "epoch_days": v2format.epoch_days(epoch),
        "n": num(row["MEAN_MOTION"]), "e": num(row["ECCENTRICITY"]), "i": num(row["INCLINATION"]), "raan": num(row["RA_OF_ASC_NODE"]),
        "argp": num(row["ARG_OF_PERICENTER"]), "m": num(row["MEAN_ANOMALY"]), "bstar": num(row["BSTAR"]),
        "ndot": num(row["MEAN_MOTION_DOT"]), "nddot": num(row["MEAN_MOTION_DDOT"]),
        "owner": owner, "launch": year, "op": op, "desc": desc, "_fam": fam, "_group": group,
        "flags": (tables.FLAG_CURATED if entry else 0) | (tables.FLAG_NEW if recent else 0) | (tables.FLAG_VISITING if tables.is_visiting(row["OBJECT_NAME"]) else 0),
    }


def build_big(catalog, rows, group_of, satcat, now=None, log=print, recent=None):
    """The big catalogue (v2 body as JSON: {"header", "objects"}), in drawing-priority order:
    the 300 hand-picked objects, then every station / navigation / weather / science / bright object, then (T-1094) the NEW LAUNCHES
    (CelesTrak's last-30-days group: payloads, visiting vehicles, rocket bodies, a few debris pieces; capped per constellation, flags bit 1 = value 2),
    then the rest interleaved (other active satellites, capped constellation samples, debris samples)."""
    big = catalog["big"]
    recent = recent or set()
    rc = big.get("recent") or {}
    caps = big.get("family_caps", {})
    deb_cap = int(big.get("debris_cap_per_group", 150))
    max_n = int(big.get("max_objects", 10000))
    pri = big.get("priority_groups", [])
    entries = {int(e["norad"]): e for e in catalog["objects"]}
    done = set()
    tier0 = []
    for e in catalog["objects"]:
        n = int(e["norad"])
        if n in rows:
            tier0.append(big_object(n, rows[n], satcat.get(n), group_of.get(n, ""), e, n in recent))
            done.add(n)
    tier1, other, fams, debris = [], [], {}, {}
    new_tier, new_fam, new_deb, new_cut = [], {}, 0, 0
    fam_cap_new = int(rc.get("cap_per_family", 40))
    deb_cap_new = int(rc.get("debris_cap", 40))
    max_new = int(rc.get("max_objects", 800))
    for n in sorted(rows):
        if n in done:
            continue
        o = big_object(n, rows[n], satcat.get(n), group_of.get(n, ""), None, n in recent)
        if not (0.0 < o["n"] < 20.0) or not (0.0 <= o["e"] < 1.0):
            continue
        g = o["_group"]
        if n in recent and g not in pri:
            # T-1094: a new launch is drawn early (never cut by the cap of the file), with fair caps so one 28-satellite constellation launch or a
            # fresh break-up does not crowd the rest out; what is over a cap still goes to its usual list below
            f = o["_fam"]
            ok = len(new_tier) < max_new
            if ok and o["type"] == "debris":
                ok = new_deb < deb_cap_new
                new_deb += 1 if ok else 0
            elif ok and f is not None:
                ok = new_fam.get(f, 0) < fam_cap_new
                new_fam[f] = new_fam.get(f, 0) + (1 if ok else 0)
            if ok:
                new_tier.append(o)
                continue
            new_cut += 1
            if o["type"] == "debris":
                continue      # fresh debris over its cap is left out (it belongs to no debris group of ours)
        if g.endswith("-debris"):
            debris.setdefault(g, []).append(o)
        elif g in pri and o["_fam"] is None:
            tier1.append(o)
        elif o["_fam"] is not None:
            fams.setdefault(o["_fam"], []).append(o)
        else:
            other.append(o)
    tier1.sort(key=lambda o: (pri.index(o["_group"]), o["norad"]))
    new_tier.sort(key=lambda o: (0 if o["flags"] & tables.FLAG_VISITING else 1, {"station": 0, "rocketbody": 2, "debris": 3}.get(o["type"], 1), -o["norad"]))
    if recent:
        log("        new launches %4d drawn early of %4d in %s (%d visiting vehicles; %d over a cap: debris left out, the rest in the usual lists)" % (
            len(new_tier), len(recent), rc.get("group", "?"), sum(1 for o in new_tier if o["flags"] & tables.FLAG_VISITING), new_cut))
    lists = [other]
    for f in sorted(fams):
        lst = _sample_even(fams[f], int(caps.get(f, 300)))
        log("        family %-10s %5d of %5d" % (f, len(lst), len(fams[f])))
        lists.append(lst)
    for g in sorted(debris):
        lst = _sample_even(debris[g], deb_cap)
        log("        debris %-20s %4d of %5d" % (g, len(lst), len(debris[g])))
        lists.append(lst)
    rest = _interleave([l for l in lists if l])
    objs = (tier0 + tier1 + new_tier + rest)[:max_n]
    for o in objs:
        o.pop("_fam", None)
        o.pop("_group", None)
    now = now or dt.datetime.now(dt.timezone.utc)
    header = {
        "schema": 2,
        "generated_utc": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": catalog["credit"],
        "types": types_v2(catalog),
        "owners": owners_table({o["owner"] for o in objs}),
        "owners_note": "CIS = USSR for objects launched before 1992, Russia after",
    }
    return {"header": header, "objects": objs}


def dumps_body(body):
    """The canonical compact text of a body (sign.py appends the trailer to exactly these bytes)."""
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--catalog", default=os.path.join(HERE, "catalog.json"))
    ap.add_argument("--cache", default=os.path.join(HERE, ".cache"))
    ap.add_argument("--out", default=os.path.join(HERE, "build", "orbits_v1.body.json"))
    ap.add_argument("--out-v2", default=None, help="T-1042: also write the big catalogue body (JSON; sign.py --v2 packs and signs it)")
    ap.add_argument("--max-age-h", type=float, default=2.0, help="use cached answers younger than this (never below 2 h)")
    ap.add_argument("--offline", action="store_true", help="use only the cache")
    args = ap.parse_args(argv)
    catalog = load_catalog(args.catalog)
    try:
        fetched = fetch_all(catalog, args.cache, args.max_age_h * 3600.0, args.offline, print, bool(args.out_v2))
        satcat = fetch_satcat(catalog, args.cache, args.offline)
        body, missing = build(catalog, args.cache, args.max_age_h * 3600.0, args.offline, satcat=satcat, fetched=fetched)
        big = build_big(catalog, fetched[0], fetched[1], satcat, recent=fetched[2]) if args.out_v2 else None
    except FetchError as e:
        print("ERROR: " + str(e), file=sys.stderr)
        return 2
    if missing:
        print("note: %d catalog objects not in the data (decayed or renamed): %s" % (len(missing), ", ".join(str(m) for m in missing[:20])), file=sys.stderr)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        f.write(dumps_body(body))
    print("wrote %s: %d objects, %d bytes" % (args.out, body["count"], os.path.getsize(args.out)))
    if big is not None:
        os.makedirs(os.path.dirname(os.path.abspath(args.out_v2)), exist_ok=True)
        with open(args.out_v2, "w", encoding="utf-8") as f:
            f.write(json.dumps(big, ensure_ascii=False, separators=(",", ":")))
        nnew = sum(1 for o in big["objects"] if o["flags"] & tables.FLAG_NEW)
        nvis = sum(1 for o in big["objects"] if o["flags"] & tables.FLAG_VISITING)
        print("wrote %s: %d objects (big catalogue body; %d new launches, %d visiting vehicles)" % (args.out_v2, len(big["objects"]), nnew, nvis))
    return 0


if __name__ == "__main__":
    sys.exit(main())
