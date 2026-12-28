// content-cron: Cloudflare Worker cron -> wakes the Telegram bot via /cron?slot=...
// Content reminders were moved to the chat helper; this worker now only runs leads.
// Secrets (set with `wrangler secret put`, never committed):
//   BOT_BASE_URL  - public https base URL of the Telegram bot
//   CRON_SECRET   - shared secret sent as X-Cron-Secret

// Both strings are accepted on purpose. wrangler.toml says Mon & Wed, but the
// deployed trigger has been firing daily: the bot's log shows POST /cron?slot=leads
// at 06:00 on 2026-12-22 (a Tuesday) and 2026-12-27 (a Sunday). Until Franklin
// picks one, a deploy of either shape must not fail, so both map to "leads" and
// the lead runner's own once-a-day guard stops the second run of the day.
const SCHEDULE = {
  "0 6 * * 1,3": "leads",            // 06:00 UTC = 07:00 WAT, Mon & Wed (what wrangler.toml says)
  "0 6 * * *": "leads",              // 06:00 UTC daily (what the deployed trigger actually does)
};

// An unknown trigger string used to return [] and do nothing at all: no error, no
// log, a scheduled job that silently stops. Throwing makes Cloudflare record the
// failure, which is the only way anyone notices the deployed trigger drifted from
// this table (it did: on 2026-12-27 the deployed trigger fired on a Sunday, while
// this table says Monday/Wednesday).
function slotsFor(cron) {
  const s = SCHEDULE[cron];
  if (!s) throw new Error(`unknown cron trigger "${cron}"; known: ${Object.keys(SCHEDULE).join(", ")}`);
  return [s];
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
