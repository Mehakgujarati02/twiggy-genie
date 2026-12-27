/** Deterministic checks on what the USER typed. The model cannot talk its way past them. */
import type { ModelMessage } from "ai";

const WORDS: Record<string, string[]> = {
  "peanuts?": ["peanut"], "tree[ -]?nuts?": ["tree_nut"], "nuts?": ["peanut", "tree_nut"],
  "dairy|milk|lactose": ["dairy"], "gluten|wheat": ["gluten"], "soya?": ["soy"],
  "eggs?": ["egg"], "shellfish|prawns?|shrimps?": ["shellfish"],
};
const ALG = `(?:${Object.keys(WORDS).join("|")})\\b`;
const LIST = `${ALG}(?:\\s*(?:,|and|or|&)\\s*${ALG})*`;
const PATTERNS = [
  `\\b(?:no|without|avoid|allergic to|allergy to|free of|can'?t (?:eat|have))\\s+(${LIST})`,
  `(${LIST})[ -](?:free\\b|allerg)`,
];

export function textOf(m: ModelMessage): string {
  if (typeof m.content === "string") return m.content;
  return m.content.map((p) => (p.type === "text" ? p.text : "")).join(" ");
}

export function statedAllergens(messages: ModelMessage[]): string[] {
  const found = new Set<string>();
  for (const m of messages.filter((m) => m.role === "user"))
    for (const pattern of PATTERNS)
      for (const hit of textOf(m).matchAll(new RegExp(pattern, "gi")))
        for (const [word, names] of Object.entries(WORDS))
          if (new RegExp(`\\b(?:${word})\\b`, "i").test(hit[1])) names.forEach((n) => found.add(n));
  return [...found];
}

/** The latest "under Rs N" the user said, if any. */
export function statedMaxPrice(messages: ModelMessage[]): number | undefined {
  let max: number | undefined;
  for (const m of messages.filter((m) => m.role === "user")) {
    const hit = textOf(m).match(/\b(?:under|below|within|less than)\s*(?:₹|rs\.?\s*|inr\s*)?(\d{2,5})(?!\d|\s*min)/i);
    if (hit) max = Number(hit[1]);
  }
  return max;
}

const YES = "(?:yes|yeah|yep|ok|okay|sure|confirm(?:ed)?|go ahead|do it|place (?:it|the order)|haan|haanji|ha|please)";

export function isYes(text: string): boolean {
  return new RegExp(`^\\s*${YES}(?:[\\s,.!]+${YES})*[\\s.!]*$`, "i").test(text) && !/^\s*please[\s.!]*$/i.test(text);
}

/**
 * place_order is allowed only if the latest user message is a plain yes AND the
 * confirmation id was already in the turn before it, so the user had a chance to see it.
 */
export function mayPlace(messages: ModelMessage[], confirmationId: string): boolean {
  const users = messages.flatMap((m, i) => (m.role === "user" ? [i] : []));
  const last = users.at(-1);
  if (last === undefined || users.length < 2 || !confirmationId) return false;
  const previousTurn = messages.slice(users.at(-2)! + 1, last).filter((m) => m.role === "tool");
  return isYes(textOf(messages[last])) && JSON.stringify(previousTurn).includes(confirmationId);
}
