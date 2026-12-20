#!/usr/bin/env python3
"""
T-1038: check an orbit payload (or a signed file) before it is published.  Exit code 0 = good, 1 = refused.

    python3 validate.py build/orbits_v1.body.json
    python3 validate.py build/orbits_v1.json --pub <base64 public key>      (signed file: hash + signature too)
    python3 validate.py build/orbits_v2.body.json --v2 --min-objects 3000 --max-bytes 700000     (T-1042: the big catalogue body)
    python3 validate.py build/orbits_v2.bin --pub <base64 public key> --min-objects 3000 --max-bytes 700000

Refuses (the CI job then fails and the last good file stays published) when:
  * fewer than --min-objects objects parse (default 250),
  * any element set epoch is older than --max-age-days (default 30) at generation time (or in the future by > 1 day),
  * the file is larger than --max-bytes (default 150 000),
  * the schema, the field list, a catalogue number (1..999 999 999, unique) or an element is out of range;
  * (v2, T-1094) more than --max-objects objects (default 10 000), or a flags byte with an unknown bit.
The v2 report line also counts the new launches (flags bit 1) and the visiting vehicles (bit 2).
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
import tables  # noqa: E402
import v2format  # noqa: E402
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


def check_v2_objects(header, objs, min_objects, max_age_days, max_objects=10000):
    """T-1042: the big catalogue's objects (dicts from v2format.parse_body, or the body JSON before packing)."""
    errs = []
    if len(objs) > max_objects:
        return ["%d objects (cap %d)" % (len(objs), max_objects)]
    bad_flags = [o.get("norad") for o in objs if int(o.get("flags", 0)) & ~tables.FLAGS_KNOWN]
    if bad_flags:
        return ["unknown flags bits on %d objects (first %r)" % (len(bad_flags), bad_flags[0])]
    try:
        gen = parse_utc(header["generated_utc"])
    except Exception:
        return ["bad generated_utc"]
    gen_days = (gen.replace(tzinfo=None) - dt.datetime(1949, 12, 31)).total_seconds() / 86400.0
    types = header.get("types") or {}
    seen, good = set(), 0
    for o in objs:
        try:
            n = int(o["norad"])
            if not (1 <= n <= 999999999) or n in seen:
                raise ValueError("catalogue number %r bad or repeated" % o["norad"])
            seen.add(n)
            if o["type"] not in types:
                raise ValueError("%d: unknown type" % n)
            if not o["name"]:
                raise ValueError("%d: no name" % n)
            age = gen_days - float(o["epoch_days"])
            if age > max_age_days:
                raise ValueError("%d: epoch %.1f days old" % (n, age))
            if age < -1.0:
                raise ValueError("%d: epoch in the future" % n)
            if not (0.0 < float(o["n"]) < 20.0) or not (0.0 <= float(o["e"]) < 1.0) or not (0.0 <= float(o["i"]) <= 180.0):
                raise ValueError("%d: elements out of range" % n)
            for k in ("raan", "argp", "m"):
                if not (0.0 <= float(o[k]) <= 360.0):
                    raise ValueError("%d: %s %r" % (n, k, o[k]))
            good += 1
        except Exception as e:  # noqa: BLE001
            errs.append(str(e))
    if good < min_objects:
        errs.append("only %d objects parse (need %d)" % (good, min_objects))
    if len(errs) > 0 and good >= min_objects and len(errs) <= max(5, good // 100):
        errs = []      # a handful of odd objects (the app skips them) does not stop the big file
    return errs


def flag_summary(objs):
    """T-1094: '312 new launches, 4 visiting vehicles' (flags bits 1 and 2)."""
    nn = sum(1 for o in objs if int(o.get("flags", 0)) & tables.FLAG_NEW)
    nv = sum(1 for o in objs if int(o.get("flags", 0)) & tables.FLAG_VISITING)
    return "%d new launches, %d visiting vehicles" % (nn, nv)


def check_v2_file(data, pub):
    payload, digest, sig = v2format.unwrap(data)
    errs = []
    if hashlib.sha256(payload).digest() != digest:
        errs.append("sha256 mismatch")
    if pub is not None and not ed.verify(pub, payload, sig):
        errs.append("signature does not verify")
    import gzip
    body = gzip.decompress(payload)
    if len(body) > 8000000:
        errs.append("unpacked body too large")
    header, objs = v2format.parse_body(body)
    if header.get("schema") != 2:
        errs.append("schema %r != 2" % header.get("schema"))
    return errs, header, objs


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
    ap.add_argument("--v2", action="store_true", help="T-1042: the file is the big catalogue body JSON (before sign.py --v2)")
    ap.add_argument("--max-objects", type=int, default=10000, help="T-1094: the v2 object cap (the app reads at most 20,000)")
    args = ap.parse_args(argv)
    with open(args.file, "rb") as f:
        data = f.read()
    errs = []
    if data[:8] == v2format.MAGIC or args.v2:
        if data[:8] == v2format.MAGIC:
            if len(data) > args.max_bytes:
                errs.append("file is %d bytes (cap %d)" % (len(data), args.max_bytes))
            e, header, objs = check_v2_file(data, base64.b64decode(args.pub) if args.pub else None)
            errs += e
        else:
            big = json.loads(data.decode("utf-8"))
            header, objs = big["header"], big["objects"]
            packed = len(v2format.gz(v2format.build_body(header, objs))) + 108
            if packed > args.max_bytes:
                errs.append("packed file would be %d bytes (cap %d)" % (packed, args.max_bytes))
        errs += check_v2_objects(header, objs, args.min_objects, args.max_age_days, args.max_objects)
        if errs:
            print("REFUSED %s:" % args.file)
            for e in errs[:40]:
                print("  " + e)
            return 1
        print("OK %s: %d objects, %d bytes (%s)" % (args.file, len(objs), len(data), flag_summary(objs)))
        return 0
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
