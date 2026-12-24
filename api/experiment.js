import { appendLedgerLines } from "../lib/ledger.js";
import { loadExperiments, saveExperiments, loadLedgerText, saveLedgerText } from "../lib/storage.js";

function isAuthorized(request) {
  const secret = process.env.LAB_ADMIN_KEY;
  if (!secret) return false;
  const auth = request.headers.get("authorization") || "";
  const key = request.headers.get("x-lab-key") || "";
  return auth === `Bearer ${secret}` || key === secret;
}

export async function POST(request) {
  if (!isAuthorized(request)) {
    return Response.json({ error: "Unauthorized — set LAB_ADMIN_KEY to log experiments remotely." }, { status: 401 });
  }
  try {
    const body = await request.json();
    const hypothesis = String(body.hypothesis || "").trim().slice(0, 600);
    const action = String(body.action || "").trim().slice(0, 400);
    const status = ["TESTING", "RUNNING", "PROVEN", "REJECTED"].includes(body.status) ? body.status : "RUNNING";
    if (!hypothesis) return Response.json({ error: "Hypothesis is required" }, { status: 400 });

    const [{ data: list }, { text: ledgerText }] = await Promise.all([loadExperiments(), loadLedgerText()]);
    const date = new Date(Date.now() + 19800 * 1000).toISOString().slice(0, 10);
    const exp = {
      id: `EXP-${String(list.length + 1).padStart(3, "0")}`,
      date,
      hypothesis,
      action,
      status,
    };
    list.unshift(exp);
    const appended = appendLedgerLines(ledgerText, date, "EXPERIMENT", exp);
    await Promise.all([saveExperiments(list), saveLedgerText(appended.jsonl)]);
    return Response.json({ ok: true, experiment: exp });
  } catch (err) {
    return Response.json({ error: String(err?.message || err) }, { status: 500 });
  }
}
