import fs from "node:fs";
import path from "node:path";
import { put, get } from "@vercel/blob";

const DATA_DIR = path.join(process.cwd(), "data");
const BLOB_PORTFOLIO = "quant-lab/portfolio.json";
const BLOB_LEDGER = "quant-lab/ledger.jsonl";
const BLOB_EXPERIMENTS = "quant-lab/experiments.json";

function readSeed(filename) {
  return fs.readFileSync(path.join(DATA_DIR, filename), "utf8");
}

function hasBlobToken() {
  return Boolean(process.env.BLOB_READ_WRITE_TOKEN || process.env.BLOB_STORE_ID);
}

async function readBlobText(pathname, access = "private") {
  if (!hasBlobToken()) return null;
  try {
    const res = await get(pathname, { access, useCache: false });
    if (res && res.statusCode === 200 && res.stream) {
      return await new Response(res.stream).text();
    }
  } catch {
    // Fallback to public if store is public
    if (access === "private") {
      try {
        const res2 = await get(pathname, { access: "public", useCache: false });
        if (res2 && res2.statusCode === 200 && res2.stream) {
          return await new Response(res2.stream).text();
        }
      } catch {
        return null;
      }
    }
  }
  return null;
}

async function writeBlobText(pathname, content, contentType = "text/plain") {
  if (!hasBlobToken()) return false;
  const access = process.env.BLOB_ACCESS || "public";
  try {
    await put(pathname, content, {
      access,
      contentType,
      addRandomSuffix: false,
      allowOverwrite: true,
    });
    return true;
  } catch (err) {
    // Try alternate access if store was created with opposite visibility
    const alt = access === "public" ? "private" : "public";
    await put(pathname, content, {
      access: alt,
      contentType,
      addRandomSuffix: false,
      allowOverwrite: true,
    });
    return true;
  }
}

export async function loadPortfolio() {
  const txt = await readBlobText(BLOB_PORTFOLIO, process.env.BLOB_ACCESS || "public");
  if (txt) return { source: "blob", data: JSON.parse(txt) };
  return { source: "seed", data: JSON.parse(readSeed("seed_portfolio.json")) };
}

export async function savePortfolio(portfolio) {
  return writeBlobText(BLOB_PORTFOLIO, JSON.stringify(portfolio, null, 2), "application/json");
}

export async function loadLedgerText() {
  const txt = await readBlobText(BLOB_LEDGER, process.env.BLOB_ACCESS || "public");
  if (txt) return { source: "blob", text: txt };
  return { source: "seed", text: readSeed("seed_ledger.jsonl") };
}

export async function saveLedgerText(text) {
  return writeBlobText(BLOB_LEDGER, text, "application/x-ndjson");
}

export async function loadExperiments() {
  const txt = await readBlobText(BLOB_EXPERIMENTS, process.env.BLOB_ACCESS || "public");
  if (txt) return { source: "blob", data: JSON.parse(txt) };
  return {
    source: "seed",
    data: [
      {
        id: "EXP-001",
        date: "2026-12-24",
        hypothesis: "Fixed ₹15.93 CDSL DP fee makes small CNC positions (<₹1,000) mathematically unprofitable (1.92%–16.25% break-even).",
        action: "Use ₹6,250 slot size per CNC trade (25,000 / 4 slots) and compare directly against FUT (0.20% BE) in S4.",
        status: "PROVEN",
      },
      {
        id: "EXP-002",
        date: "2026-12-24",
        hypothesis: "Adding a tight -5% SL to +3%/20d momentum swing (S3) increases fee drag & whipsaws vs holding to 20d time-stop (S1).",
        action: "Live 7-day A/B control test: S1 (No SL) vs S3 (-5% SL) running identical entries in parallel.",
        status: "RUNNING",
      },
      {
        id: "EXP-003",
        date: "2026-12-24",
        hypothesis: "Requiring entry trigger (Vol≥1.5× | 20d Hi | BB Squeeze) + wider +4% TP (S2) lowers fee drag vs baseline (S1).",
        action: "Track cumulative fee/gross % ratio and realized net PnL across S1 vs S2 over the next 7 trading days.",
        status: "RUNNING",
      },
    ],
  };
}

export async function saveExperiments(list) {
  return writeBlobText(BLOB_EXPERIMENTS, JSON.stringify(list, null, 2), "application/json");
}

export function loadSandboxSnapshot() {
  return JSON.parse(readSeed("seed_sandbox.json"));
}

export function loadUniverse() {
  return JSON.parse(readSeed("universe.json"));
}
