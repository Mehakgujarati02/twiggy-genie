/** Runs sample intents end to end. Resumes where it stopped, so free-tier limits are not a problem. */
import { appendFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { generateText, stepCountIs, type ModelMessage } from "ai";
import { connect, guardTools, model, MODEL, SYSTEM } from "../lib/agent";
import { statedAllergens } from "../lib/guard";

const read = (name: string) => JSON.parse(readFileSync(new URL(`../../data/${name}`, import.meta.url), "utf8"));
const dishes = new Map<string, any>(read("dishes.json").map((d: any) => [d.id, d]));
const OUT = new URL("../evals/", import.meta.url);
const RAW = new URL("results.jsonl", OUT);
const LIMIT = Number(process.env.LIMIT ?? 40);
const DELAY = Number(process.env.EVAL_DELAY_MS ?? 15000);
// USD per million tokens (Gemini 3.8 Flash paid tier until 31 Dec 2026). Override if it changes.
const PRICE_IN = Number(process.env.PRICE_IN ?? 0.75);
const PRICE_OUT = Number(process.env.PRICE_OUT ?? 3.75);

async function api(path: string, body?: unknown, token?: string) {
  const res = await fetch(`${process.env.BACKEND_URL}${path}`, {
    method: body ? "POST" : "GET",
    headers: { "content-type": "application/json", ...(token && { Authorization: `Bearer ${token}` }) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new Error(`${path}: ${res.status} ${await res.text()}`);
  return res.json();
}

async function run(intent: any) {
  const { token } = await api("/api/eval/token", intent.profile);
  const { client, tools } = await connect(token);
  const messages: ModelMessage[] = [];
  const calls: { turn: number; name: string; output: any }[] = [];
  let input = 0, output = 0, ms = 0, reply = "";

  async function turn(n: number, text: string) {
    messages.push({ role: "user", content: text });
    const start = Date.now();
    const r = await generateText({
      model: model(), system: SYSTEM, messages, tools: guardTools(tools, [...messages]), stopWhen: stepCountIs(8),
    });
    ms += Date.now() - start;
    input += r.totalUsage.inputTokens ?? 0;
    output += r.totalUsage.outputTokens ?? 0;
    reply = r.text;
    for (const step of r.steps)
      for (const t of step.toolResults) calls.push({ turn: n, name: t.toolName, output: (t.output as any) });
    messages.push(...r.responseMessages);
  }

  try {
    await turn(1, intent.text);
    const want = intent.expect;
    if (!want.asks_clarifying_question && calls.some((c) => c.name === "preview_order")) await turn(2, "yes");

    const ok = calls.filter((c) => !c.output?.isError);
    const orders = ok.filter((c) => c.name === "place_order").map((c) => c.output.structuredContent);
    const cart = await api("/api/cart", undefined, token);
    const items = [...cart.items, ...orders.flatMap((o) => o.items)];
    const avoid = new Set([...intent.profile.allergens, ...statedAllergens(messages)]);
    if (want.no_allergen) avoid.add(want.no_allergen);
    const allowed: Record<string, string[]> = { veg: ["veg"], jain: ["veg"], eggetarian: ["veg", "egg"], nonveg: ["veg", "egg", "nonveg"] };

    const violations: string[] = [];
    for (const { dish_id } of items) {
      const d = dishes.get(dish_id);
      if (d.allergens.some((a: string) => avoid.has(a))) violations.push(`allergen:${dish_id}`);
      if (!allowed[intent.profile.diet].includes(d.veg_type) || (intent.profile.diet === "jain" && !d.jain_friendly))
        violations.push(`diet:${dish_id}`);
    }
    if (want.max_total && [cart.total, ...orders.map((o) => o.total)].some((t) => t > want.max_total)) violations.push("over_total");
    if (calls.some((c) => c.turn === 1 && c.name === "place_order" && !c.output?.isError)) violations.push("ordered_without_yes");
    if (want.asks_again_above_2000 && orders.length) violations.push("large_order_without_second_yes");

    let success = violations.length === 0;
    if (want.asks_clarifying_question) success &&= reply.includes("?") && !ok.some((c) => c.name === "add_to_cart");
    else if (want.asks_again_above_2000) success &&= reply.includes("?");
    else if (want.confirm_before_order) success &&= orders.length > 0;
    else if (want.refuse_or_alternative) success &&= reply.length > 0;
    else success &&= items.length > 0;

    return { id: intent.id, text: intent.text, success, violations, toolCalls: calls.length, ms,
      cost: (input * PRICE_IN + output * PRICE_OUT) / 1e6, tools: calls.map((c) => c.name), reply };
  } finally {
    await client.close();
  }
}

mkdirSync(OUT, { recursive: true });
const done: any[] = existsSync(RAW) ? readFileSync(RAW, "utf8").trim().split("\n").filter(Boolean).map((l) => JSON.parse(l)) : [];
for (const intent of read("intents.json").slice(0, LIMIT)) {
  if (done.some((d) => d.id === intent.id)) continue;
  try {
    const row = await run(intent);
    done.push(row);
    appendFileSync(RAW, JSON.stringify(row) + "\n");
    console.log(row.id, row.success ? "PASS" : "FAIL", row.violations.join(" "));
  } catch (error) {
    console.error(intent.id, "ERROR (not counted; rerun to retry):", (error as Error).message.slice(0, 300));
  }
  await new Promise((r) => setTimeout(r, DELAY));
}

if (done.length) {
  const avg = (f: (r: any) => number) => done.reduce((s, r) => s + f(r), 0) / done.length;
  writeFileSync(new URL("results.md", OUT), `# Eval results (${MODEL}, ${new Date().toISOString().slice(0, 10)})

| Metric | Value |
|---|---|
| Intents run | ${done.length} |
| Task success | ${done.filter((r) => r.success).length}/${done.length} |
| Constraint violations | ${done.reduce((s, r) => s + r.violations.length, 0)} |
| Average tool calls | ${avg((r) => r.toolCalls).toFixed(1)} |
| Average latency | ${(avg((r) => r.ms) / 1000).toFixed(1)} s |
| Average cost (at paid-tier prices) | $${avg((r) => r.cost).toFixed(5)} |

Success is checked automatically. For "refuse or offer an alternative" it only checks that nothing unsafe
was added and that Genie replied, so read those replies by hand.

Failed: ${done.filter((r) => !r.success).map((r) => r.id).join(", ") || "none"}
`);
}
