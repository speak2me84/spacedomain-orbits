#!/usr/bin/env python3
"""
T-1038: check an orbit payload (or a signed file) before it is published.  Exit code 0 = good, 1 = refused.

    python3 validate.py build/orbits_v1.body.json
    python3 validate.py build/orbits_v1.json --pub <base64 public key>      (signed file: hash + signature too)

Refuses (the CI job then fails and the last good file stays published) when:
  * fewer than --min-objects objects parse (default 250),
  * any element set epoch is older than --max-age-days (default 30) at generation time (or in the future by > 1 day),
  * the file is larger than --max-bytes (default 150 000),
  * the schema, the field list, a catalogue number (1..999 999 999, unique) or an element is out of range.
"""
import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ed25519_pure as ed  # noqa: E402
import signing  # noqa: E402
from fetch_celestrak import FIELDS, SCHEMA  # noqa: E402


def parse_utc(s):
    s = s.strip().rstrip("Z")
    if "." in s:
        main, frac = s.split(".", 1)
        frac = (frac + "000000")[:6]
        s = main + "." + frac
        fmt = "%Y-%m-%dT%H:%M:%S.%f"
    else:
        fmt = "%Y-%m-%dT%H:%M:%S"
    return dt.datetime.strptime(s, fmt).replace(tzinfo=dt.timezone.utc)


def check_body(body, min_objects=250, max_age_days=30.0):
    errs = []
    if body.get("schema") != SCHEMA:
        errs.append("schema %r != %d" % (body.get("schema"), SCHEMA))
    if body.get("fields") != FIELDS:
        errs.append("field list differs")
    try:
        gen = parse_utc(body["generated_utc"])
    except Exception:
        errs.append("bad generated_utc")
        return errs
    objs = body.get("objects") or []
    types = body.get("types") or {}
    if body.get("count") != len(objs):
        errs.append("count %r != %d objects" % (body.get("count"), len(objs)))
    seen = set()
    good = 0
    for o in objs:
        try:
            rec = dict(zip(FIELDS, o))
            n = int(rec["norad"])
            if not (1 <= n <= 999999999) or n in seen:
                raise ValueError("catalogue number %r bad or repeated" % rec["norad"])
            seen.add(n)
            if rec["type"] not in types:
                raise ValueError("%d: unknown type" % n)
            if not rec["name"]:
                raise ValueError("%d: no name" % n)
            age = (gen - parse_utc(rec["epoch"])).total_seconds() / 86400.0
            if age > max_age_days:
                raise ValueError("%d: epoch %.1f days old" % (n, age))
            if age < -1.0:
                raise ValueError("%d: epoch in the future" % n)
            if not (0.0 < float(rec["n"]) < 20.0):
                raise ValueError("%d: mean motion %r" % (n, rec["n"]))
            if not (0.0 <= float(rec["e"]) < 1.0):
                raise ValueError("%d: eccentricity %r" % (n, rec["e"]))
            if not (0.0 <= float(rec["i"]) <= 180.0):
                raise ValueError("%d: inclination %r" % (n, rec["i"]))
            for k in ("raan", "argp", "m"):
                if not (0.0 <= float(rec[k]) <= 360.0):
                    raise ValueError("%d: %s %r" % (n, k, rec[k]))
            float(rec["bstar"])
            good += 1
        except Exception as e:  # noqa: BLE001
            errs.append(str(e))
    if good < min_objects:
        errs.append("only %d objects parse (need %d)" % (good, min_objects))
    return errs


def check_signed(data, pub):
    payload, digest, sig = signing.unwrap(data)
    errs = []
    if hashlib.sha256(payload).hexdigest() != digest:
        errs.append("sha256 mismatch")
    if not ed.verify(pub, payload, sig):
        errs.append("signature does not verify")
    return errs, json.loads(payload.decode("utf-8"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--pub", help="base64 public key: the file is a signed file")
    ap.add_argument("--min-objects", type=int, default=250)
    ap.add_argument("--max-age-days", type=float, default=30.0)
    ap.add_argument("--max-bytes", type=int, default=150000)
    args = ap.parse_args(argv)
    with open(args.file, "rb") as f:
        data = f.read()
    errs = []
    if len(data) > args.max_bytes:
        errs.append("file is %d bytes (cap %d)" % (len(data), args.max_bytes))
    if args.pub:
        e, body = check_signed(data, base64.b64decode(args.pub))
        errs += e
    else:
        body = json.loads(data.decode("utf-8"))
    errs += check_body(body, args.min_objects, args.max_age_days)
    if errs:
        print("REFUSED %s:" % args.file)
        for e in errs[:40]:
            print("  " + e)
        return 1
    print("OK %s: %d objects, %d bytes" % (args.file, body["count"], len(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
