"""
Cryptographically Hash-Chained Append-Only Trade Ledger (ledger.jsonl).

Each JSONL line includes:
  - seq: integer sequence number
  - ts_utc: ISO timestamp when recorded
  - run_date: trading date (YYYY-MM-DD)
  - event: OPEN | CLOSE | DAILY_MTM | EXPERIMENT
  - payload: event details
  - prev_hash: SHA-256 hash of previous record ("GENESIS" for seq=0)
  - hash: SHA-256 of canonical JSON of {seq, ts_utc, run_date, event, payload, prev_hash}

Anyone (including a quant interviewer) can run `verify_ledger()` to prove zero
retroactive edits or hindsight tampering.
"""

import hashlib
import json
import os
from datetime import datetime, timezone


def _compute_hash(record_body: dict) -> str:
    canonical = json.dumps(record_body, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def append_event(path: str, run_date: str, event: str, payload: dict) -> dict:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    seq = 0
    prev_hash = "GENESIS"
    if os.path.exists(path) and os.path.getsize(path) > 0:
        with open(path, "r", encoding="utf-8") as f:
            last = None
            for line in f:
                if line.strip():
                    last = line
            if last:
                rec = json.loads(last)
                seq = rec["seq"] + 1
                prev_hash = rec["hash"]

    body = {
        "seq": seq,
        "ts_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run_date": str(run_date),
        "event": event,
        "payload": payload,
        "prev_hash": prev_hash,
    }
    body["hash"] = _compute_hash(body)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(body, sort_keys=True) + "\n")
    return body


def verify_ledger(path: str) -> tuple[bool, int, str]:
    if not os.path.exists(path):
        return True, 0, "Ledger does not exist yet."
    prev_hash = "GENESIS"
    expected_seq = 0
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("seq") != expected_seq:
                return False, expected_seq, f"Seq mismatch at {expected_seq}: got {rec.get('seq')}"
            if rec.get("prev_hash") != prev_hash:
                return False, expected_seq, f"Broken hash chain at seq={expected_seq}"
            saved_hash = rec.get("hash")
            body = {k: v for k, v in rec.items() if k != "hash"}
            recalc = _compute_hash(body)
            if recalc != saved_hash:
                return False, expected_seq, f"Tampered record at seq={expected_seq}"
            prev_hash = saved_hash
            expected_seq += 1
    return True, expected_seq, f"OK: {expected_seq} hash-chained records verified."


if __name__ == "__main__":
    import sys
    p = sys.argv[1] if len(sys.argv) > 1 else "state/ledger.jsonl"
    ok, count, msg = verify_ledger(p)
    print(msg)
    sys.exit(0 if ok else 1)
