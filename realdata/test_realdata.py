#!/usr/bin/env python3
"""T-1038 / T-1042: tests of the real-data builder (stdlib unittest, no network).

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
import gzip  # noqa: E402
import tables  # noqa: E402
import v2format  # noqa: E402
import validate  # noqa: E402
import fetch_celestrak as fc  # noqa: E402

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


TEST_SEED = os.path.join(HERE, "test_keys", "TEST_ONLY_private_DO_NOT_USE_FOR_RELEASE.b64")
NO_SEED = "the test private key is not in this copy (the orbits repository kit leaves it out)"


@unittest.skipUnless(os.path.exists(TEST_SEED), NO_SEED)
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


def _obj(n, name="SAT %d", typ="satellite", owner="US", year=2020, op=""):
    return {"norad": n, "name": (name % n) if "%" in name else name, "type": typ, "epoch_days": 28112.5, "n": 15.5, "e": 0.001, "i": 51.6,
            "raan": 10.0, "argp": 20.0, "m": 30.0, "bstar": 1e-4, "ndot": 0.0, "nddot": 0.0, "owner": owner, "launch": year, "op": op,
            "desc": "", "flags": 0}


class V2FormatTests(unittest.TestCase):
    """T-1042: the compact binary file."""

    def setUp(self):
        self.seed = None
        if os.path.exists(TEST_SEED):
            with open(TEST_SEED) as f:
                self.seed = base64.b64decode(f.read().strip())
        self.header = {"schema": 2, "generated_utc": "2026-12-19T00:00:00Z", "source": "CelesTrak", "types": {k: {"label": k, "desc": ""} for k in ("station", "science", "comms", "satellite")}}
        self.objs = [_obj(25544, "ISS", "station", "ISS", 1998, "ISS"), _obj(100000), _obj(5, "VANGUARD 1", "science", "US", 1958), _obj(44713, "STARLINK-1007", "comms", "US", 2019, "SpaceX Starlink")]

    def test_roundtrip_values(self):
        h, objs = v2format.parse_body(v2format.build_body(dict(self.header), self.objs))
        self.assertEqual(len(objs), 4)
        for a, b in zip(self.objs, objs):
            for k in ("norad", "name", "type", "owner", "launch", "op"):
                self.assertEqual(a[k], b[k], k)
            for k in ("e", "i", "raan", "argp", "m"):
                self.assertAlmostEqual(a[k], b[k], places=4)
            self.assertEqual(a["n"], b["n"])

    @unittest.skipUnless(os.path.exists(TEST_SEED), NO_SEED)
    def test_signed_file_verifies_and_tamper_fails(self):
        full, detached, pub = sign.sign_v2({"header": self.header, "objects": self.objs}, self.seed, test=True)
        errs, h, objs = validate.check_v2_file(full, pub)
        self.assertEqual(errs, [])
        self.assertTrue(h["test"])
        bad = bytearray(full)
        bad[40] ^= 1
        try:
            errs2, _, _ = validate.check_v2_file(bytes(bad), pub)
        except Exception:
            errs2 = ["unreadable"]
        self.assertTrue(errs2)

    def test_gzip_is_deterministic(self):
        b = v2format.build_body(dict(self.header), self.objs)
        self.assertEqual(v2format.gz(b), v2format.gz(b))

    def test_fixture_reads(self):
        with open(os.path.join(HERE, "test_fixtures", "orbits_v2_sample.bin"), "rb") as f:
            data = f.read()
        with open(os.path.join(HERE, "test_keys", "TEST_ONLY_public.b64")) as f:
            pub = base64.b64decode(f.read().strip())
        errs, h, objs = validate.check_v2_file(data, pub)
        self.assertEqual(errs, [])
        self.assertEqual(objs[0]["norad"], 25544)
        self.assertLess(len(data), 700000)


class TablesTests(unittest.TestCase):
    def test_owner_names_and_cis_rule(self):
        self.assertEqual(tables.owner_name("CIS", 1975), "USSR")
        self.assertEqual(tables.owner_name("CIS", 2022), "Russia")
        self.assertEqual(tables.owner_name("US", 2000), "United States")
        self.assertEqual(tables.owner_name("PRC", 2000), "China")

    def test_classify_conservative(self):
        self.assertEqual(tables.classify("STARLINK-1007")[:2], ("SpaceX Starlink", "comms"))
        self.assertEqual(tables.classify("FALCON 9 R/B")[1], "rocketbody")
        self.assertEqual(tables.classify("ONEWEB-0012")[0], "Eutelsat OneWeb")
        self.assertEqual(tables.classify("NAVSTAR 81 (USA 319)")[:2], ("GPS", "navigation"))
        self.assertEqual(tables.classify("ISS (ZARYA)")[1], "station")
        self.assertEqual(tables.classify("ISS OBJECT XK", "", "stations")[1], "satellite")
        self.assertEqual(tables.classify("SOMESAT 1", "PAYLOAD", "stations")[1], "satellite", "stations-group cubesats stay satellites")
        self.assertEqual(tables.classify("SOMESAT 1")[:2], ("", "satellite"), "an unknown name gets no operator")
        self.assertEqual(tables.classify("COSMOS 1408 DEB", "DEB")[1], "debris")


class BigCatalogueTests(unittest.TestCase):
    def test_sample_even_keeps_cap_and_spread(self):
        lst = [dict(_obj(i), i=50.0 + (i % 5), raan=float(i % 72) * 5) for i in range(1, 1001)]
        s = fc._sample_even(lst, 100)
        self.assertEqual(len(s), 100)
        self.assertEqual(len({o["i"] for o in s}), 5, "every plane keeps members")
        short = lst[:50]
        self.assertIs(fc._sample_even(short, 100), short, "under the cap: unchanged")

    def test_interleave_is_proportional(self):
        a = [{"k": "a"}] * 300
        b = [{"k": "b"}] * 100
        m = fc._interleave([a, b])
        self.assertEqual(len(m), 400)
        first = [o["k"] for o in m[:40]]
        self.assertEqual(first.count("b"), 10)

    def test_catalog_big_block(self):
        with open(os.path.join(HERE, "catalog.json"), encoding="utf-8") as f:
            cat = json.load(f)
        big = cat["big"]
        self.assertLessEqual(big["max_objects"], 10000)
        self.assertGreaterEqual(big["max_objects"], 6000)
        self.assertTrue(big["satcat"]["url"].startswith("https://celestrak.org/"))
        self.assertGreaterEqual(big["satcat"]["max_age_h"], 2)
        for s in big["sources"]:
            self.assertIn(s["query"], ("GROUP", "CATNR", "SATCAT"))

    def test_v1_extras_are_appended_after_the_17_fields(self):
        row = {"EPOCH": "2026-12-19T09:12:58.042368", "OBJECT_NAME": "ISS (ZARYA)", "MEAN_MOTION": "15.5", "ECCENTRICITY": "0.0007", "INCLINATION": "51.6",
               "RA_OF_ASC_NODE": "103", "ARG_OF_PERICENTER": "144", "MEAN_ANOMALY": "215", "BSTAR": "7e-5", "MEAN_MOTION_DOT": "3e-5", "MEAN_MOTION_DDOT": "0",
               "ELEMENT_SET_NO": "999", "REV_AT_EPOCH": "1", "CLASSIFICATION_TYPE": "U"}
        r = fc.row_to_object(25544, row, {"name": "ISS", "type": "station", "op": "ISS"}, {"station": {}}, {"OWNER": "ISS", "LAUNCH_DATE": "1998-11-20"})
        self.assertEqual(len(r), 20)
        self.assertEqual(r[17:], ["ISS", 1998, "ISS"])


GP_HEADER = "OBJECT_NAME,OBJECT_ID,EPOCH,MEAN_MOTION,ECCENTRICITY,INCLINATION,RA_OF_ASC_NODE,ARG_OF_PERICENTER,MEAN_ANOMALY,EPHEMERIS_TYPE,CLASSIFICATION_TYPE,NORAD_CAT_ID,ELEMENT_SET_NO,REV_AT_EPOCH,BSTAR,MEAN_MOTION_DOT,MEAN_MOTION_DDOT\n"


def _gp(name, norad, intdes="2020-001A", n=15.5, i=51.6):
    return "%s,%s,2026-12-19T06:00:00.000000,%r,0.0005,%r,10,20,30,0,U,%d,999,100,1e-4,1e-5,0\n" % (name, intdes, n, i, norad)


class NewLaunchTests(unittest.TestCase):
    """T-1094 (D-1094): every feed run also pulls CelesTrak's last-30-days group (one request, cached like every group) so new launches
    (payloads, visiting vehicles, spaceplanes, rocket bodies) are in the next file, drawn early, flagged, and classified by family."""

    def _catalog(self):
        with open(os.path.join(HERE, "catalog.json"), encoding="utf-8") as f:
            cat = json.load(f)
        cat["sources"] = [{"query": "GROUP", "value": "stations"}]
        cat["big"]["sources"] = [{"query": "GROUP", "value": "active"}]
        cat["objects"] = [{"norad": 25544, "name": "ISS", "type": "station", "desc": "x"}]
        return cat

    def _answers(self):
        return {
            ("GROUP", "stations"): GP_HEADER + _gp("ISS (ZARYA)", 25544, "1998-067A") + _gp("CREW DRAGON 12", 66001, "2026-250A"),
            ("GROUP", "active"): GP_HEADER + _gp("ISS (ZARYA)", 25544, "1998-067A") + "".join(_gp("STARLINK-%d" % k, 60000 + k, "2025-010A") for k in range(60))
                                 + "".join(_gp("STARLINK-%d" % k, 67000 + k, "2026-260A") for k in range(60)) + _gp("SOMESAT 7", 61000, "2024-002A")
                                 + _gp("DREAM CHASER", 67100, "2026-270A"),
            ("GROUP", "last-30-days"): GP_HEADER + "".join(_gp("STARLINK-%d" % k, 67000 + k, "2026-260A") for k in range(60))
                                       + _gp("DREAM CHASER", 67100, "2026-270A") + _gp("SHOOTING STAR", 67101, "2026-270B")
                                       + _gp("VULCAN CENTAUR R/B", 67102, "2026-270C", n=14.9) + _gp("OBJECT D", 67103, "2026-270D")
                                       + "".join(_gp("SOMETHING DEB", 67200 + k, "2026-271%s" % chr(65 + k % 26), n=15.0) for k in range(70))
                                       + _gp("CREW DRAGON 12", 66001, "2026-250A"),
        }

    def _fetch(self, cat):
        calls = []
        answers = self._answers()

        def fake(query, value, cache_dir, max_age_s=fc.MIN_CACHE_AGE_S, offline=False, log=print):
            calls.append((query, value))
            return answers[(query, value)]
        keep = fc.fetch_source
        fc.fetch_source = fake
        try:
            got = fc.fetch_all(cat, "/nonexistent", fc.MIN_CACHE_AGE_S, False, lambda *a: None, True)
        finally:
            fc.fetch_source = keep
        return got, calls

    def test_one_request_per_group_including_last_30_days(self):
        cat = self._catalog()
        (rows, group_of, recent), calls = self._fetch(cat)
        self.assertIn(("GROUP", "last-30-days"), calls)
        self.assertEqual(len(calls), len(set(calls)), "never two requests for one query in a run")
        self.assertEqual(calls[-1], ("GROUP", "last-30-days"), "fetched last: the other groups keep their order")
        self.assertIn(67102, rows, "a new rocket body (not in 'active') is in the data")
        self.assertIn(67100, recent)
        self.assertNotEqual(group_of.get(67000), "last-30-days", "a new Starlink keeps its 'active' classifier group")
        self.assertEqual(fc.recent_group(cat), "last-30-days")

    def test_new_launches_drawn_early_flagged_capped_and_classified(self):
        cat = self._catalog()
        cat["big"]["recent"]["cap_per_family"] = 10
        cat["big"]["recent"]["debris_cap"] = 5
        (rows, group_of, recent), _ = self._fetch(cat)
        big = fc.build_big(cat, rows, group_of, {}, log=lambda *a: None, recent=recent)
        objs = big["objects"]
        by = {o["norad"]: o for o in objs}
        self.assertEqual(objs[0]["norad"], 25544, "the hand-picked list stays first")
        dc = by[67100]
        self.assertEqual(dc["type"], "station")
        self.assertEqual(dc["op"], "Sierra Space Dream Chaser")
        self.assertTrue(dc["flags"] & tables.FLAG_NEW and dc["flags"] & tables.FLAG_VISITING)
        self.assertEqual(dc["launch"], 2026, "launch year from the international designator when the SATCAT does not know it yet")
        self.assertTrue(by[67101]["flags"] & tables.FLAG_VISITING)
        self.assertEqual(by[67102]["type"], "rocketbody")
        self.assertFalse(by[67102]["flags"] & tables.FLAG_VISITING, "a rocket body is never a visiting vehicle")
        self.assertEqual(by[67103]["type"], "satellite", "an unnamed new object gets the generic type")
        self.assertTrue(by[66001]["flags"] & tables.FLAG_NEW and by[66001]["flags"] & tables.FLAG_VISITING, "a new crew ship in the stations group")
        self.assertFalse(by[61000]["flags"] & tables.FLAG_NEW, "an old satellite is not new")
        idx = {o["norad"]: k for k, o in enumerate(objs)}
        self.assertLess(idx[67100], idx[61000], "the new launches come before the rest")
        early = [o for o in objs[:idx[61000]] if o["flags"] & tables.FLAG_NEW and o["op"] == "SpaceX Starlink"]
        self.assertLessEqual(len(early), 10, "one constellation launch is capped in the early tier")
        self.assertEqual(sum(1 for o in objs if o["norad"] >= 67000 and o["op"] == "SpaceX Starlink"), 60, "the rest of that launch is still in the file")
        deb = [o for o in objs if o["type"] == "debris"]
        self.assertEqual(len(deb), 5, "fresh debris capped (and debris groups are separate sources)")
        self.assertEqual(len(by), len(objs), "no object twice")
        for o in objs:
            self.assertEqual(o["flags"] & ~tables.FLAGS_KNOWN, 0)
        h, back = v2format.parse_body(v2format.build_body(dict(big["header"]), objs))
        self.assertEqual({o["norad"]: o["flags"] for o in back}, {o["norad"]: o["flags"] for o in objs}, "the flags survive the binary file")
        self.assertEqual(validate.check_v2_objects(big["header"], objs, 10, 30.0), [])
        self.assertIn("visiting vehicles", validate.flag_summary(objs))

    def test_validator_refuses_unknown_flags_and_too_many_objects(self):
        objs = [_obj(10 + k) for k in range(20)]
        hdr = {"generated_utc": "2026-12-19T12:00:00Z", "types": {"satellite": {}}}
        for o in objs:
            o["epoch_days"] = 28112.5
        self.assertEqual(validate.check_v2_objects(hdr, objs, 10, 30.0), [])
        self.assertTrue(validate.check_v2_objects(hdr, objs, 10, 30.0, max_objects=19))
        objs[3]["flags"] = 8
        self.assertTrue(validate.check_v2_objects(hdr, objs, 10, 30.0))

    def test_visiting_watchlist(self):
        for n in ("DREAM CHASER", "SSC DEMO-1 (DREAM CHASER)", "SSC DEMO-1", "TENACITY", "STARLINER-1", "CST-100 STARLINER", "CYGNUS NG-24", "CREW DRAGON 12",
                  "DRAGON CRS-34", "SOYUZ-MS 29", "PROGRESS-MS 33", "SHENZHOU-23", "TIANZHOU-10", "HTV-X2", "SHOOTING STAR"):
            self.assertTrue(tables.is_visiting(n), n)
        for n in ("STARLINK-1007", "FALCON 9 R/B", "CZ-7 R/B", "ISS (ZARYA)", "DRAGON DEB", "OBJECT A"):
            self.assertFalse(tables.is_visiting(n), n)

    def test_size_budget_headroom(self):
        """The 2026-12-19 file had 8,563 objects in 383,763 bytes (~45 bytes each). The early new-launch tier adds at most big.recent.max_objects,
        and the file never holds more than big.max_objects: both stay inside the 700 KB validator cap with room to spare."""
        with open(os.path.join(HERE, "catalog.json"), encoding="utf-8") as f:
            big = json.load(f)["big"]
        per = 383763 / 8563.0
        self.assertLessEqual(big["max_objects"] * per, 700000 * 0.75)
        self.assertLessEqual((8563 + big["recent"]["max_objects"]) * per, 450000)


if __name__ == "__main__":
    unittest.main()
