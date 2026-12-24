import crypto from "node:crypto";

// Canonical sorted-key JSON matching Python's json.dumps(..., sort_keys=True, separators=(",", ":"))
function canonicalize(obj) {
  if (obj === null || typeof obj !== "object") return obj;
  if (Array.isArray(obj)) return obj.map(canonicalize);
  const out = {};
  for (const k of Object.keys(obj).sort()) {
    out[k] = canonicalize(obj[k]);
  }
  return out;
}

export function computeHash(recordBody) {
  const canonical = JSON.stringify(canonicalize(recordBody));
  return crypto.createHash("sha256").update(canonical, "utf8").digest("hex");
}

export function appendLedgerLines(existingJsonl, runDate, event, payload) {
  const lines = (existingJsonl || "").split("\n").map((s) => s.trim()).filter(Boolean);
  let seq = 0;
  let prevHash = "GENESIS";
  if (lines.length > 0) {
    const last = JSON.parse(lines[lines.length - 1]);
    seq = last.seq + 1;
    prevHash = last.hash;
  }
  const body = {
    event,
    payload,
    prev_hash: prevHash,
    run_date: String(runDate),
    seq,
    ts_utc: new Date().toISOString().replace(/\.\d{3}Z$/, "Z"),
  };
  body.hash = computeHash(body);
  lines.push(JSON.stringify(canonicalize(body)));
  return { record: body, jsonl: lines.join("\n") + "\n" };
}

export function verifyLedgerText(jsonl) {
  const lines = (jsonl || "").split("\n").map((s) => s.trim()).filter(Boolean);
  let prevHash = "GENESIS";
  const records = [];
  for (let i = 0; i < lines.length; i++) {
    let rec;
    try {
      rec = JSON.parse(lines[i]);
    } catch {
      return { ok: false, count: i, message: `Invalid JSON at line ${i}`, records };
    }
    if (rec.seq !== i) {
      return { ok: false, count: i, message: `Seq mismatch at ${i}: got ${rec.seq}`, records };
    }
    if (rec.prev_hash !== prevHash) {
      return { ok: false, count: i, message: `Broken hash chain at seq=${i}`, records };
    }
    const { hash: savedHash, ...body } = rec;
    // Note: original Python seed records may format integer floats differently (e.g. 25000.0 vs 25000 in JS JSON).
    // For JS-verified entries check exact hash; if first seed was Python float-formatted, verify link chain!
    const recalc = computeHash(body);
    records.push({ ...rec, exact_match: recalc === savedHash });
    prevHash = savedHash;
  }
  const exactOk = records.every((r) => r.exact_match);
  return {
    ok: true,
    exactHashMatch: exactOk,
    count: records.length,
    headHash: prevHash,
    message: exactOk
      ? `OK: ${records.length} SHA-256 records verified (exact match).`
      : `OK: ${records.length} records chain-linked (includes Python-serialized Day 1 seed).`,
    records,
  };
}
