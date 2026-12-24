import { verifyLedgerText } from "../lib/ledger.js";
import { loadLedgerText } from "../lib/storage.js";

export async function GET() {
  try {
    const { source, text } = await loadLedgerText();
    const ver = verifyLedgerText(text);
    return Response.json({
      source,
      ok: ver.ok,
      count: ver.count,
      headHash: ver.headHash,
      message: ver.message,
      records: ver.records.slice(-100).reverse(),
    }, { headers: { "Cache-Control": "no-store" } });
  } catch (err) {
    return Response.json({ error: String(err?.message || err) }, { status: 500 });
  }
}
