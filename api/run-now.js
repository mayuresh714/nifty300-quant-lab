import { executeDailyRun } from "../lib/engine.js";

export async function POST(request) {
  const secret = process.env.LAB_ADMIN_KEY;
  if (!secret) {
    return Response.json({ error: "Manual trigger disabled (LAB_ADMIN_KEY not configured)." }, { status: 403 });
  }
  const auth = request.headers.get("authorization") || "";
  const key = request.headers.get("x-lab-key") || "";
  if (auth !== `Bearer ${secret}` && key !== secret) {
    return Response.json({ error: "Unauthorized" }, { status: 401 });
  }
  try {
    const body = await request.json().catch(() => ({}));
    const result = await executeDailyRun({ force: Boolean(body.force), trigger: "manual" });
    return Response.json(result);
  } catch (err) {
    return Response.json({ error: String(err?.message || err) }, { status: 500 });
  }
}
