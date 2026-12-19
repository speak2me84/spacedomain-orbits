#!/usr/bin/env python3
"""
T-1038: sign the orbit payload.  The private key is NEVER in the repo: it comes from the environment variable
REALDATA_SIGNING_KEY (base64 of the 32-byte Ed25519 seed; GitHub: a repository secret).

    REALDATA_SIGNING_KEY=<base64> python3 sign.py build/orbits_v1.body.json build/orbits_v1.json [--test]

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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("body")
    ap.add_argument("out")
    ap.add_argument("--test", action="store_true", help="mark as signed with a test key")
    args = ap.parse_args(argv)
    with open(args.body, "r", encoding="utf-8") as f:
        body = json.load(f)
    seed = load_seed()
    full, detached, pub = sign_body(body, seed, args.test)
    payload, digest, sig = signing.unwrap(full)
    assert ed.verify(pub, payload, sig) and hashlib.sha256(payload).hexdigest() == digest
    with open(args.out, "wb") as f:
        f.write(full)
    sig_path = (args.out[:-5] if args.out.endswith(".json") else args.out) + ".sig"
    with open(sig_path, "wb") as f:
        f.write(detached + b"\n")
    print("signed %s (%d bytes, key %s%s), detached %s" % (args.out, len(full), signing.key_id(pub), ", TEST" if args.test else "", sig_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
