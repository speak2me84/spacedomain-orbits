# Real-world satellites: data pipeline (T-1038, D-1038)

The game shows about 300 real satellites as render-only ghosts in the Orbit View. Their orbits come from a small
signed file built here. The app never contacts CelesTrak; only this builder does, at most every 3 hours.

```
CelesTrak GP (OMM, CSV)  ->  fetch_celestrak.py  ->  validate.py  ->  sign.py (Ed25519)  ->  GitHub Pages
                                                                                              |
                                        app: downloads orbits_v1.json at most once a day, verifies, keeps last good
```

## Files

| File | What it does |
|---|---|
| `catalog.json` | The ~300 objects: NORAD number, short name, type, our own description; the CelesTrak queries they come from; the type labels. |
| `fetch_celestrak.py` | Stdlib only. One request per query, generic User-Agent `SpaceDomainDataBuilder/1.0`, disk cache (never refetches within 2 h), stops at the first non-200 answer. Writes the unsigned payload. |
| `validate.py` | Fails (exit 1) if fewer than `--min-objects` (250), any epoch older than 30 days, file bigger than `--max-bytes` (150,000), bad numbers, duplicate ids; with `--pub` also checks SHA-256 + signature. |
| `sign.py` | Signs with the key in the environment variable `REALDATA_SIGNING_KEY` (base64, 32 bytes). Writes `orbits_v1.json` + detached `orbits_v1.sig`. |
| `keygen.py` | Makes a release key pair. Prints the PRIVATE key (GitHub secret) and the PUBLIC key (goes into the app). |
| `ed25519_pure.py`, `signing.py` | Our own RFC 8032 Ed25519 and the file format. |
| `test_realdata.py` | `python3 test_realdata.py` (RFC 8032 vectors, sign/verify/tamper, catalogue sanity). |
| `test_keys/` | A TEST-ONLY key pair. Its private half is public on purpose: it only signs the bundled snapshot of development builds and must never sign a release file. The app refuses test-signed files from the network. |
| `../../.github/workflows/realdata.yml` | Every 3 h + manual: fetch, validate, sign, validate again, publish to Pages. Any failure stops before the deploy, so the last good file stays online. |

## File format

`orbits_v1.json` is compact JSON: `schema` (1), `generated_utc`, `source` (the credit), `count`, `types` (label and our
description per type), `fields` (column names) and `objects` (one array per object: norad, name, type, epoch (ISO, UTC),
mean motion (rev/day), e, i, RAAN, arg. of perigee, mean anomaly (deg), B*, ndot, nddot, element set, rev, class, our description).
These are the OMM mean elements (the format that carries 6-digit catalogue numbers; TLEs cannot). Then `key_id`, `test`, and the
trailer `"sha256":"<hex of the payload>","sig":"<base64 Ed25519 over the payload>"`. The payload is the file with the trailer
removed and `}` put back. About 49 KB for 300 objects.

## What you (the user) do, once

1. **Make the release key** (on your Mac, not in the repo):
   ```
   python3 tools/realdata/keygen.py
   ```
   It prints `PRIVATE` and `PUBLIC`. Keep the private one secret (password manager). Never commit it.
2. **Choose where the file is published.** GitHub Pages on a private repository needs a paid plan, so the simple route is a
   new small **public** repository just for the data (for example `spacedomain-data`). Copy into it: `tools/realdata/` (all files)
   and `.github/workflows/realdata.yml`. Nothing secret is in those files.
3. **Add the secret:** repository > Settings > Secrets and variables > Actions > New repository secret:
   name `REALDATA_SIGNING_KEY`, value = the PRIVATE line.
4. **Turn on Pages:** Settings > Pages > Build and deployment > Source: **GitHub Actions**.
5. **Run it once:** Actions > realdata > Run workflow. When it is green, open
   `https://<your-user>.github.io/<repo>/orbits_v1.json` in a browser; it should show the JSON.
6. **Tell the app** (or ask Claude to do it): in `unity/My project/Assets/Scripts/Sim/RealData/RealOrbitsKeys.cs`
   set `ReleasePublicKeyB64` to the PUBLIC line and `FeedUrl` to the https address from step 5.
7. **Re-sign the bundled snapshot with the release key** before a release build (the one in the repo is test-signed):
   ```
   cd tools/realdata
   python3 fetch_celestrak.py
   REALDATA_SIGNING_KEY='<PRIVATE>' python3 sign.py build/orbits_v1.body.json "../../unity/My project/Assets/StreamingAssets/realdata/orbits_snapshot.json"
   rm "../../unity/My project/Assets/StreamingAssets/realdata/orbits_snapshot.sig"
   ```
   (no `--test`). A release build should also drop `TestPublicKeyB64` from the bundle keys (D-1038.4).
8. Optional courtesy: CelesTrak asks heavy users to get in touch; one e-mail to T.S. Kelso saying what the game does
   (one server pull every 3 hours, ~300 objects, credited in the game) is polite. Not required for this volume.

Until steps 6 and 7 are done the app shows the bundled snapshot only and never downloads anything (the URL is empty).

## Local use

```
cd tools/realdata
python3 fetch_celestrak.py                    # uses .cache/ if younger than 2 h
python3 validate.py build/orbits_v1.body.json
REALDATA_SIGNING_KEY="$(cat test_keys/TEST_ONLY_private_DO_NOT_USE_FOR_RELEASE.b64)" python3 sign.py build/orbits_v1.body.json /tmp/o.json --test
python3 validate.py /tmp/o.json --pub "$(cat test_keys/TEST_ONLY_public.b64)"
python3 test_realdata.py
```

`.cache/` and `build/` are git-ignored.

## Credit and rules

Orbital data: U.S. Space Force / USSPACECOM basic SSA data via Space-Track.org, distributed by CelesTrak (celestrak.org,
T.S. Kelso). SGP4 after Vallado, Crawford, Hujsak and Kelso (AIAA 2006-6753). Positions are approximate and for entertainment
only. CelesTrak usage policy: https://celestrak.org/usage-policy.php (no more often than every 2 hours per query, stop on errors).
