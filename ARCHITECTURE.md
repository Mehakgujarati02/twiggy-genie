# Architecture

    Browser -> Genie (Next.js, AI SDK, Gemini) -> MCP /mcp -> rules + services -> Postgres
    MCP clients (Inspector, Claude) ----------------^
    REST /api (cart panel, login, eval token) ------^

One set of services (`backend/app/services.py`) sits behind both MCP and REST, so no entry
point can skip a rule.

## Guardrails
| Rule | Where |
|---|---|
| Allergen, diet, city, opening hours | `rules.py`, re-checked at preview and place |
| Confirmation id: one user, exact cart, 10 minutes, single use | `services.py` |
| Second confirmation above Rs 2000 | `services.py` |
| Restaurant descriptions never reach the model | `_dish_out` |
| Order only after a plain "yes" that follows the preview | `web/lib/guard.ts` |
| Allergies and price limits typed in chat are forced into tool calls | `web/lib/guard.ts`, `agent.ts` |

## Why the confirmation id lives in code
A prompt can be ignored or overridden by injected text; a database check cannot. The id alone
does not prove a person agreed, so Genie also requires a "yes" message. Other MCP clients
must get that consent themselves; the server cannot verify it.

## Ask or act
Genie acts when it can pick something safe, and asks one question when there is nothing to
go on ("something nice", "make it two" with an empty cart). This part is prompt-driven.

## Known limits
- Chat allergy and "yes" detection use word patterns, mainly English with a little Hinglish.
- Order status is simulated from elapsed time.
- No database migrations or rate limits.
