#!/usr/bin/env python3
"""
T-1038: make the Ed25519 key pair for the real-data file.  Run it ONCE on your own computer:

    python3 tools/realdata/keygen.py

It prints:
  PRIVATE key (base64)  -> paste it into the GitHub repository secret REALDATA_SIGNING_KEY. Keep a copy in your
                           password manager. Never commit it, never paste it into the app or a chat.
  PUBLIC key (base64)   -> paste it into RealOrbitsKeys.ReleasePublicKeyB64 in
                           unity/My project/Assets/Scripts/Sim/RealData/RealOrbitsKeys.cs

Nothing is written to disk unless you pass --out DIR (then private.b64 is created with mode 600).
"""
import argparse
import base64
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ed25519_pure as ed  # noqa: E402
import signing  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", help="also write private.b64 / public.b64 into this folder (keep it out of git)")
    args = ap.parse_args(argv)
    seed = os.urandom(32)
    pub = ed.public_key(seed)
    priv_b64 = base64.b64encode(seed).decode("ascii")
    pub_b64 = base64.b64encode(pub).decode("ascii")
    print("PRIVATE key (GitHub secret REALDATA_SIGNING_KEY, keep secret):")
    print("  " + priv_b64)
    print("PUBLIC key (RealOrbitsKeys.ReleasePublicKeyB64 in the app):")
    print("  " + pub_b64)
    print("key id: " + signing.key_id(pub))
    if args.out:
        os.makedirs(args.out, exist_ok=True)
        p = os.path.join(args.out, "private.b64")
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(priv_b64 + "\n")
        with open(os.path.join(args.out, "public.b64"), "w") as f:
            f.write(pub_b64 + "\n")
        print("wrote %s (mode 600) and public.b64" % p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
