import { getFeeTable } from "../lib/fees.js";
import { verifyLedgerText } from "../lib/ledger.js";
import { loadPortfolio, loadLedgerText, loadExperiments, loadSandboxSnapshot } from "../lib/storage.js";

export async function GET() {
  try {
    const [port, led, exp] = await Promise.all([loadPortfolio(), loadLedgerText(), loadExperiments()]);
    const ver = verifyLedgerText(led.text);
    const sandbox = loadSandboxSnapshot();
    return Response.json({
      source: port.source,
      blobConnected: Boolean(process.env.BLOB_READ_WRITE_TOKEN || process.env.BLOB_STORE_ID),
      portfolio: port.data,
      experiments: exp.data,
      sandbox,
      feeTable: getFeeTable(),
      ledgerStatus: { ok: ver.ok, count: ver.count, headHash: ver.headHash, message: ver.message },
      schedule: { cron: "15 16 * * 1-5", timezone: "Asia/Kolkata", label: "Mon–Fri · 4:15 PM IST" },
    }, { headers: { "Cache-Control": "no-store" } });
  } catch (err) {
    return Response.json({ error: String(err?.message || err) }, { status: 500 });
  }
}
