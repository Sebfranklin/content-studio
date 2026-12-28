// content-cron: Cloudflare Worker cron -> wakes the Telegram bot via /cron?slot=...
// Content reminders were moved to the chat helper; this worker now only runs leads.
// Secrets (set with `wrangler secret put`, never committed):
//   BOT_BASE_URL  - public https base URL of the Telegram bot
//   CRON_SECRET   - shared secret sent as X-Cron-Secret

const SCHEDULE = {
  "0 6 * * 1,3": "leads",            // 06:00 UTC = 07:00 WAT Mon & Wed (must match the deployed trigger)
};

function slotsFor(cron) {
  const s = SCHEDULE[cron];
  return s ? [s] : [];
}

async function trigger(env, slot) {
  const base = (env.BOT_BASE_URL || "").replace(/\/+$/, "");
  if (!base || !env.CRON_SECRET) throw new Error("missing BOT_BASE_URL or CRON_SECRET");
  const res = await fetch(`${base}/cron?slot=${encodeURIComponent(slot)}`, {
    method: "POST",
    headers: { "X-Cron-Secret": env.CRON_SECRET },
  });
  if (!res.ok) throw new Error(`slot ${slot} http ${res.status}`);
  return { slot, status: res.status };
}

export default {
  async scheduled(event, env, ctx) {
    const slots = slotsFor(event.cron);
    for (const slot of slots) ctx.waitUntil(trigger(env, slot));
  },
  async fetch(request, env) {
    if (request.method === "GET") return new Response("content-cron ok\n", { status: 200 });
    return new Response("method not allowed\n", { status: 405 });
  },
};
