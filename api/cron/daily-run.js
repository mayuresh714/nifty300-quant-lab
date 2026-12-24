import { handleSchedule } from "@vercel/schedules";
import { executeDailyRun } from "../../lib/engine.js";

export const POST = handleSchedule(async (metadata) => {
  console.log(`Schedule ${metadata.name} exec=${metadata.executionId} at=${metadata.scheduledAt.toISOString()}`);
  const result = await executeDailyRun({ force: false, trigger: `schedule:${metadata.executionId}` });
  console.log("Daily run result:", JSON.stringify(result));
});
