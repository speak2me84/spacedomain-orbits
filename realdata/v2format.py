"""
T-1042: the compact signed file orbits_v2.bin (the big catalogue, 6,000-10,000 objects). Shared by sign.py, validate.py,
the tests and the app (RealOrbitsFileV2.cs). Little-endian throughout.

    file    = MAGIC (8 bytes "SDORBV2\\n") + u32 payload length + payload + SHA-256(payload) (32) + Ed25519(payload) (64)
    payload = gzip (mtime 0, level 9) of the BODY:

    BODY    = "SDOB" + u16 version (2) + u32 header length + header JSON (UTF-8) + columns (n = header["count"]):
              i32 norad (delta coded: the first absolute, then the difference to the one before)
              f64 epoch (days since 1949-12-31 00:00 UTC, the SGP4 "epoch days")    f64 mean motion (rev/day)
              f32 e, i, raan, argp, m (deg), bstar, ndot, nddot   (one column each)
              u8 type index (header["type_keys"])   u16 owner index (header["owner_codes"])   u16 launch year (0 = unknown)
              u16 operator index (header["ops"]; 0 = "")   u16 description index (header["descs"]; 0 = "": the type's text)
              u8 flags (bit 0 = hand-picked object of the 300 list; T-1094: bit 1 = new launch, last 30 days; bit 2 = visiting vehicle)
              names: u8 length + UTF-8 bytes, per object

The signature covers the gzip bytes, so the app checks the hash and the signature BEFORE it unpacks anything.
"""
import gzip
import hashlib
import io
import json
import struct

MAGIC = b"SDORBV2\n"
BODY_MAGIC = b"SDOB"
VERSION = 2
FIELDS_V2 = ["norad", "name", "type", "epoch_days", "n", "e", "i", "raan", "argp", "m", "bstar", "ndot", "nddot",
             "owner", "launch", "op", "desc", "flags"]
COLS_F32 = ["e", "i", "raan", "argp", "m", "bstar", "ndot", "nddot"]


def epoch_days(iso):
    """'2026-12-19T09:12:58.042368Z' -> days since 1949-12-31 00:00 UTC (as Sgp4's epoch days)."""
    import datetime as dt
    s = iso.strip().rstrip("Z")
    if "." in s:
        a, f = s.split(".", 1)
        s = a + "." + (f + "000000")[:6]
        t = dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%f")
    else:
        t = dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S")
    return (t - dt.datetime(1949, 12, 31)).total_seconds() / 86400.0


def build_body(header, objects):
    """header: dict (schema, generated_utc, source, types, owners, ...); objects: list of dicts with FIELDS_V2 keys
    (epoch_days float, owner code str, op str, desc str). Returns the body bytes."""
    h = dict(header)
    type_keys = list(h["types"].keys())
    owner_codes = sorted({o["owner"] for o in objects})
    ops = [""] + sorted({o["op"] for o in objects if o["op"]})
    descs = [""] + sorted({o["desc"] for o in objects if o["desc"]})
    h["type_keys"], h["owner_codes"], h["ops"], h["descs"] = type_keys, owner_codes, ops, descs
    h["count"] = len(objects)
    h["fields"] = FIELDS_V2
    ti = {k: i for i, k in enumerate(type_keys)}
    oi = {k: i for i, k in enumerate(owner_codes)}
    pi = {k: i for i, k in enumerate(ops)}
    di = {k: i for i, k in enumerate(descs)}
    hj = json.dumps(h, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    b = io.BytesIO()
    b.write(BODY_MAGIC)
    b.write(struct.pack("<HI", VERSION, len(hj)))
    b.write(hj)
    prev = 0
    for o in objects:
        b.write(struct.pack("<i", o["norad"] - prev))
        prev = o["norad"]
    for o in objects:
        b.write(struct.pack("<d", o["epoch_days"]))
    for o in objects:
        b.write(struct.pack("<d", o["n"]))
    for c in COLS_F32:
        for o in objects:
            b.write(struct.pack("<f", o[c]))
    for o in objects:
        b.write(struct.pack("<B", ti[o["type"]]))
    for o in objects:
        b.write(struct.pack("<H", oi[o["owner"]]))
    for o in objects:
        b.write(struct.pack("<H", max(0, min(65535, int(o["launch"] or 0)))))
    for o in objects:
        b.write(struct.pack("<H", pi.get(o["op"], 0)))
    for o in objects:
        b.write(struct.pack("<H", di.get(o["desc"], 0)))
    for o in objects:
        b.write(struct.pack("<B", int(o.get("flags", 0)) & 0xFF))
    for o in objects:
        nb = o["name"].encode("utf-8")[:255]
        b.write(struct.pack("<B", len(nb)))
        b.write(nb)
    return b.getvalue()


def parse_body(data):
    """The inverse of build_body: (header dict, list of object dicts). Raises ValueError on a malformed body."""
    if data[:4] != BODY_MAGIC:
        raise ValueError("body magic")
    ver, hl = struct.unpack_from("<HI", data, 4)
    if ver != VERSION:
        raise ValueError("body version %d" % ver)
    p = 10
    h = json.loads(data[p:p + hl].decode("utf-8"))
    p += hl
    n = int(h["count"])
    if n < 0 or n > 200000:
        raise ValueError("count")

    def col(fmt, size):
        nonlocal p
        vals = list(struct.unpack_from("<%d%s" % (n, fmt), data, p))
        p += n * size
        return vals
    nor = col("i", 4)
    acc = 0
    for k in range(n):
        acc += nor[k]
        nor[k] = acc
    ep = col("d", 8)
    mm = col("d", 8)
    f32 = {c: col("f", 4) for c in COLS_F32}
    ty, ow, la, op, de, fl = col("B", 1), col("H", 2), col("H", 2), col("H", 2), col("H", 2), col("B", 1)
    names = []
    for k in range(n):
        ln = data[p]
        names.append(data[p + 1:p + 1 + ln].decode("utf-8"))
        p += 1 + ln
    if p != len(data):
        raise ValueError("trailing bytes")
    objs = []
    for k in range(n):
        o = {"norad": nor[k], "name": names[k], "type": h["type_keys"][ty[k]], "epoch_days": ep[k], "n": mm[k],
             "owner": h["owner_codes"][ow[k]], "launch": la[k], "op": h["ops"][op[k]], "desc": h["descs"][de[k]], "flags": fl[k]}
        for c in COLS_F32:
            o[c] = f32[c][k]
        objs.append(o)
    return h, objs


def gz(body):
    out = io.BytesIO()
    with gzip.GzipFile(fileobj=out, mode="wb", compresslevel=9, mtime=0) as g:
        g.write(body)
    return out.getvalue()


def wrap(payload, sig):
    return MAGIC + struct.pack("<I", len(payload)) + payload + hashlib.sha256(payload).digest() + sig


def unwrap(data):
    """(payload, sha256 bytes, sig bytes) or raises ValueError."""
    if data[:8] != MAGIC or len(data) < 8 + 4 + 96:
        raise ValueError("not an orbits_v2 file")
    (ln,) = struct.unpack_from("<I", data, 8)
    if 12 + ln + 96 != len(data):
        raise ValueError("bad length")
    payload = data[12:12 + ln]
    return payload, data[12 + ln:12 + ln + 32], data[12 + ln + 32:]
