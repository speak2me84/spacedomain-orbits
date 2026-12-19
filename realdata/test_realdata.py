#!/usr/bin/env python3
"""T-1038: tests of the real-data builder (stdlib unittest, no network).

    python3 -m unittest tools/realdata/test_realdata.py      (or: cd tools/realdata && python3 test_realdata.py)
"""
import base64
import hashlib
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ed25519_pure as ed  # noqa: E402
import signing  # noqa: E402
import sign  # noqa: E402

# RFC 8032 section 7.1, tests 1-3: (secret, public, message, signature)
RFC = [
    ("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60", "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a", "",
     "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b"),
    ("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb", "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c", "72",
     "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00"),
    ("c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7", "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025", "af82",
     "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a"),
]


class Ed25519Tests(unittest.TestCase):
    def test_rfc8032_vectors(self):
        for sk, pk, msg, sig in RFC:
            sk, pk, msg, sig = (bytes.fromhex(x) for x in (sk, pk, msg, sig))
            self.assertEqual(ed.public_key(sk), pk)
            self.assertEqual(ed.sign(sk, msg), sig)
            self.assertTrue(ed.verify(pk, msg, sig))
            self.assertFalse(ed.verify(pk, msg + b"x", sig))


class SignedFileTests(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(HERE, "test_keys", "TEST_ONLY_private_DO_NOT_USE_FOR_RELEASE.b64")) as f:
            self.seed = base64.b64decode(f.read().strip())
        self.body = {"schema": 1, "generated_utc": "2026-12-19T00:00:00Z", "objects": [[1, "A"]]}

    def test_roundtrip_and_tamper(self):
        full, detached, pub = sign.sign_body(self.body, self.seed, test=True)
        payload, digest, sig = signing.unwrap(full)
        self.assertEqual(hashlib.sha256(payload).hexdigest(), digest)
        self.assertTrue(ed.verify(pub, payload, sig))
        self.assertTrue(ed.verify(pub, full, base64.b64decode(detached)))
        self.assertTrue(json.loads(full.decode("utf-8"))["test"])
        bad = full.replace(b'"A"', b'"B"')
        p2, d2, s2 = signing.unwrap(bad)
        self.assertNotEqual(hashlib.sha256(p2).hexdigest(), d2)
        self.assertFalse(ed.verify(pub, p2, s2))

    def test_test_key_is_the_one_in_the_app(self):
        with open(os.path.join(HERE, "test_keys", "TEST_ONLY_public.b64")) as f:
            self.assertEqual(base64.b64encode(ed.public_key(self.seed)).decode(), f.read().strip())


class CatalogTests(unittest.TestCase):
    def test_catalog_sane(self):
        with open(os.path.join(HERE, "catalog.json"), encoding="utf-8") as f:
            cat = json.load(f)
        objs = cat["objects"]
        self.assertLessEqual(len(objs), 300)
        self.assertGreaterEqual(len(objs), 250)
        ids = [o["norad"] for o in objs]
        names = [o["name"] for o in objs]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(names), len(set(names)))
        for o in objs:
            self.assertIn(o["type"], cat["types"])
            self.assertTrue(o["name"].strip())
        self.assertIn(25544, ids)
        self.assertTrue(any(i > 99999 for i in ids), "6-digit catalogue numbers are covered")


if __name__ == "__main__":
    unittest.main()
