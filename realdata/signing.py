"""
T-1038: the signed file format shared by sign.py, validate.py and the app (RealOrbitsFile.cs).

    payload  = the canonical compact JSON body (fetch_celestrak.dumps_body) with "key_id" and "test" added
    file     = payload without its last "}"  +  ',"sha256":"<hex of SHA-256(payload)>","sig":"<base64 Ed25519(payload)>"}'

The app finds the LAST ',"sha256":"', rebuilds the payload as text[:idx] + "}", checks the hash and the signature with
the public key built into the app, then parses the JSON. The trailer keys are the last two keys of the object, so the
whole file stays valid JSON. A detached signature of the complete file (orbits_v1.sig, base64) is published too.
"""
import base64
import hashlib
import json

TRAILER = ',"sha256":"'


def key_id(pub):
    return hashlib.sha256(pub).hexdigest()[:8]


def make_payload(body, pub, test):
    b = dict(body)
    b["key_id"] = key_id(pub)
    b["test"] = bool(test)
    return json.dumps(b, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def wrap(payload, sig):
    assert payload.endswith(b"}")
    digest = hashlib.sha256(payload).hexdigest()
    return payload[:-1] + (TRAILER + digest + '","sig":"' + base64.b64encode(sig).decode("ascii") + '"}').encode("ascii")


def unwrap(data):
    """(payload, sha256 hex, sig bytes) or raises ValueError."""
    idx = data.rfind(TRAILER.encode("ascii"))
    if idx < 0:
        raise ValueError("no signature trailer")
    payload = data[:idx] + b"}"
    tail = data[idx + len(TRAILER):].decode("ascii")
    try:
        digest, rest = tail.split('","sig":"', 1)
        sig_b64, end = rest.split('"', 1)
    except ValueError:
        raise ValueError("bad trailer")
    if end != "}":
        raise ValueError("bad trailer end")
    return payload, digest, base64.b64decode(sig_b64)
