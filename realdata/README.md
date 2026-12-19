# Real-world objects: data pipeline (T-1038, T-1042; D-1038, D-1042)

The game shows real satellites, stations, rocket bodies and debris as render-only dots. Their orbits come from two signed
files built here. The app never contacts CelesTrak; only this builder does, at most every 3 hours.

```
CelesTrak GP (OMM, CSV) + SATCAT  ->  fetch_celestrak.py  ->  validate.py  ->  sign.py (Ed25519)  ->  GitHub Pages
                                                                                                     |
        app: downloads orbits_v2.bin (falls back to orbits_v1.json) at most once a day, verifies, keeps the last good one
```

| File | Objects | Size | Read by |
|---|---|---|---|
| `orbits_v1.json` (+ `.sig`) | ~300 hand-picked | ~55 KB | every build from T-1038 on (schema 1; T-1042 adds owner / launch year / operator AFTER the 17 old fields, so old builds still read it) |
| `orbits_v2.bin` (+ `.sig`) | 6,000-10,000 (max 10,000) | ~390 KB (cap 700 KB) | builds from T-1042 on |

## Files

| File | What it does |
|---|---|
| `catalog.json` | The ~300 hand-picked objects (NORAD number, short name, type, our own description), the CelesTrak queries, the type labels, and the `big` block (the big catalogue's sources, the SATCAT address, priority groups, per-constellation caps, the debris cap, `max_objects`). |
| `fetch_celestrak.py` | Stdlib only. One request per query per run, generic User-Agent `SpaceDomainDataBuilder/1.0`, disk cache (GP never refetched within 2 h, SATCAT within 24 h), stops at the first non-200 answer. Writes the unsigned v1 payload and, with `--out-v2`, the big catalogue (JSON, packed by `sign.py`). |
| `tables.py` | SATCAT owner codes -> country names (CIS = "USSR" before 1992, "Russia" after), the conservative name-pattern table for operator / constellation ("STARLINK" -> SpaceX Starlink, "NAVSTAR" -> GPS, ...), short generic descriptions by operator. Unknown names get no operator. |
| `v2format.py` | The binary v2 format (below). |
| `validate.py` | Fails (exit 1) if too few objects, any epoch older than 30 days, file bigger than `--max-bytes`, bad numbers, duplicate ids; with `--pub` also checks SHA-256 + signature. `--v2` for the big body; a signed `.bin` is detected by its magic. |
| `sign.py` | Signs with the key in `REALDATA_SIGNING_KEY` (base64, 32 bytes). `sign.py body.json out.json` -> v1 + detached `.sig`; `sign.py --v2 big.json out.bin` -> v2 + `.sig`. `--test` marks a test-key file. |
| `keygen.py` | Makes a release key pair. Prints the PRIVATE key (GitHub secret) and the PUBLIC key (goes into the app). |
| `ed25519_pure.py`, `signing.py` | Our own RFC 8032 Ed25519 and the v1 file format. |
| `test_realdata.py` | `python3 test_realdata.py`: RFC 8032 vectors, sign / verify / tamper, v2 round trip, owner and operator tables, sampling, the catalogue. No network. |
| `test_fixtures/orbits_v2_sample.bin` | A 714-object v2 file signed with the TEST key (the Unity tests read it). |
| `test_keys/` | A TEST-ONLY key pair (the orbits repository kit carries only the public half). Never signs a release file; the app refuses test-signed files from the network. |

## The v2 format (`orbits_v2.bin`)

```
"SDORBV2\n" | u32 payload length | payload = gzip(body) | sha256(payload) (32 bytes) | Ed25519(payload) (64 bytes)
body: "SDOB" | u16 version 2 | u32 header length | header JSON | columns (little-endian, n = header.count):
      norad delta i32 | epoch f64 (days since 1949-12-31 00:00 UTC) | mean motion f64 (rev/day) |
      e, i, raan, argp, m, bstar, ndot, nddot f32 | type u8 | owner u16 | launch year u16 | operator u16 | description u16 | flags u8 (bit 0 hand-picked) |
      names (u8 length + UTF-8 each)
header: schema 2, generated_utc, source (credit), types (label, description), type_keys, owner_codes, owners (names), ops, descs, key_id, test
```

The hash and signature cover the gzip bytes; the app checks both BEFORE unpacking (and caps the unpacked size at 8 MB and the
count at 20,000). Objects are in drawing-priority order: the 300 hand-picked, then stations / navigation / weather / science
groups, then the rest interleaved (other active satellites, evenly sampled constellations, debris samples), so the app's
adaptive cap keeps a fair mix when it shows fewer.

## What you (the user) do

The data repository is `speak2me84/spacedomain-orbits` (layout: `realdata/` at the top, `.github/workflows/realdata.yml`).
A ready copy is in `builds/orbits-repo-kit/` of the game repository.

1. Upload the kit: replace the repository's `realdata/` folder and `.github/workflows/realdata.yml` with the kit's.
2. The secret `REALDATA_SIGNING_KEY` stays as it is (Settings > Secrets and variables > Actions). Pages: Source **GitHub Actions**.
3. Actions > realdata > Run workflow. When it is green, both
   `https://speak2me84.github.io/spacedomain-orbits/orbits_v1.json` and `.../orbits_v2.bin` exist.
4. Then the bundled snapshot (`unity/My project/Assets/StreamingAssets/realdata/orbits_snapshot.json`) is replaced with the live,
   release-signed `orbits_v1.json` (the one in the repo is test-signed since T-1042).
5. Optional courtesy: CelesTrak asks heavy users to get in touch; one e-mail to T.S. Kelso saying what the game does
   (one server pull every 3 hours, the SATCAT once a day, credited in the game) is polite.

## Local use

```
cd tools/realdata
python3 fetch_celestrak.py --out-v2 build/orbits_v2.body.json     # uses .cache/ (GP 2 h, SATCAT 24 h)
python3 validate.py build/orbits_v1.body.json
python3 validate.py build/orbits_v2.body.json --v2 --min-objects 3000 --max-bytes 700000
KEY="$(cat test_keys/TEST_ONLY_private_DO_NOT_USE_FOR_RELEASE.b64)"
REALDATA_SIGNING_KEY="$KEY" python3 sign.py build/orbits_v1.body.json /tmp/o.json --test
REALDATA_SIGNING_KEY="$KEY" python3 sign.py --v2 build/orbits_v2.body.json /tmp/o.bin --test
python3 validate.py /tmp/o.bin --pub "$(cat test_keys/TEST_ONLY_public.b64)" --min-objects 3000 --max-bytes 700000
python3 test_realdata.py
```

`.cache/` and `build/` are git-ignored.

## Credit and rules

Orbital data and the satellite catalogue (owner, launch date): U.S. Space Force / USSPACECOM basic SSA data via Space-Track.org,
distributed by CelesTrak (celestrak.org, T.S. Kelso). SGP4 after Vallado, Crawford, Hujsak and Kelso (AIAA 2006-6753). Positions
are approximate and for entertainment only. Operator names are our own grouping by object name, not data from the operators.
CelesTrak usage policy: https://celestrak.org/usage-policy.php (no more often than every 2 hours per query, stop on errors).
