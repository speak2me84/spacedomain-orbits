#!/usr/bin/env python3
"""
T-1038: sign the orbit payload.  The private key is NEVER in the repo: it comes from the environment variable
REALDATA_SIGNING_KEY (base64 of the 32-byte Ed25519 seed; GitHub: a repository secret).

    REALDATA_SIGNING_KEY=<base64> python3 sign.py build/orbits_v1.body.json build/orbits_v1.json [--test]
    REALDATA_SIGNING_KEY=<base64> python3 sign.py --v2 build/orbits_v2.body.json build/orbits_v2.bin [--test]     (T-1042: the big compact file)

Writes the signed file and, next to it, the detached signature of the whole file (<out minus .json>.sig, base64).
--test marks the file as signed with a TEST key (the app accepts test-signed files only from its own bundle).
"""
import argparse
import base64
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ed25519_pure as ed  # noqa: E402
import signing  # noqa: E402
import v2format  # noqa: E402


def load_seed(env="REALDATA_SIGNING_KEY"):
    v = os.environ.get(env, "").strip()
    if not v:
        raise SystemExit("ERROR: %s is not set (base64 of the 32-byte private key; see README.md)" % env)
    seed = base64.b64decode(v)
    if len(seed) != 32:
        raise SystemExit("ERROR: %s must decode to 32 bytes, got %d" % (env, len(seed)))
    return seed


def sign_body(body, seed, test=False):
    pub = ed.public_key(seed)
    payload = signing.make_payload(body, pub, test)
    sig = ed.sign(seed, payload)
    full = signing.wrap(payload, sig)
    detached = base64.b64encode(ed.sign(seed, full))
    return full, detached, pub


def sign_v2(big, seed, test=False):
    """T-1042: pack the big body (header + objects) with key_id / test in its header, gzip it, sign the gzip bytes. Returns (file bytes, detached sig, pub)."""
    pub = ed.public_key(seed)
    header = dict(big["header"])
    header["key_id"] = signing.key_id(pub)
    header["test"] = bool(test)
    payload = v2format.gz(v2format.build_body(header, big["objects"]))
    full = v2format.wrap(payload, ed.sign(seed, payload))
    return full, base64.b64encode(ed.sign(seed, full)), pub


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("body")
    ap.add_argument("out")
    ap.add_argument("--test", action="store_true", help="mark as signed with a test key")
    ap.add_argument("--v2", action="store_true", help="T-1042: the body is the big catalogue (fetch_celestrak.py --out-v2); write orbits_v2.bin")
    args = ap.parse_args(argv)
    with open(args.body, "r", encoding="utf-8") as f:
        body = json.load(f)
    seed = load_seed()
    if args.v2:
        full, detached, pub = sign_v2(body, seed, args.test)
        payload, digest, sig = v2format.unwrap(full)
        assert ed.verify(pub, payload, sig) and hashlib.sha256(payload).digest() == digest
    else:
        full, detached, pub = sign_body(body, seed, args.test)
        payload, digest, sig = signing.unwrap(full)
        assert ed.verify(pub, payload, sig) and hashlib.sha256(payload).hexdigest() == digest
    with open(args.out, "wb") as f:
        f.write(full)
    base = args.out
    for ext in (".json", ".bin"):
        if base.endswith(ext):
            base = base[:-len(ext)]
    sig_path = base + ".sig"
    with open(sig_path, "wb") as f:
        f.write(detached + b"\n")
    print("signed %s (%d bytes, key %s%s), detached %s" % (args.out, len(full), signing.key_id(pub), ", TEST" if args.test else "", sig_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
