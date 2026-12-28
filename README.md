# Twiggy Genie

Food-ordering agent: Commerce API + MCP server (Python) and the Genie web app.

## Live demo
- Web app: [live link](https://twiggy-genie-omega-five.vercel.app/)
- API: [https://app.onrender.com](https://twiggy-genie-u6c8.onrender.com)
- MCP endpoint: [https://app.onrender.com/mcp](https://twiggy-genie-u6c8.onrender.com/mcp)

The free server sleeps when idle, so the first request may take a while.

## The ScreenShots:-

<img width="988" height="516" alt="Screenshot 2026-12-27 162530" src="https://github.com/user-attachments/assets/5caa5b3c-6945-4baa-9fa2-674ded190ea6" />
<img width="1166" height="338" alt="Screenshot 2026-12-27 163913" src="https://github.com/user-attachments/assets/0b837230-4259-41ba-9020-1e3536677883" />
<img width="1192" height="452" alt="Screenshot 2026-12-27 173523" src="https://github.com/user-attachments/assets/fe0c6d09-2ba3-46f7-b000-d823dc595264" />




Get a test token:

    curl -X POST https://YOUR-APP.onrender.com/api/eval/token \
      -H "content-type: application/json" \
      -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}'

## Run the backend

    cp .env.example .env        # set DATABASE_URL, then: export $(cat .env)
    cd backend
    pip install -r requirements.txt
    python -m app.seed
    uvicorn app.main:app --reload
    pytest                      # use a scratch database

## Test token

    curl -X POST localhost:8000/api/eval/token -H 'content-type: application/json' \
      -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":400}'

## MCP server

Endpoint: `/mcp` (Streamable HTTP), header `Authorization: Bearer <token>`. Get a token as above.

    npx @modelcontextprotocol/inspector

Choose "Streamable HTTP", enter `http://localhost:8000/mcp` and add the header.

## Opening hours
By default, a restaurant is closed if `is_open` is false or the time (IST) is outside its `open_hours`.
The live demo sets `ENFORCE_HOURS=0`, so only `is_open: false` restaurants are blocked.

## Deploy

Create a Neon database, then deploy this repo as a Docker web service (for example on Render)
with `DATABASE_URL` set. Do not set `TWIGGY_NOW`. The server seeds the database on start.

## Genie web app

    cd web
    npm install
    cp .env.example .env.local     # set BACKEND_URL and your Gemini key
    npm run dev                    # http://localhost:3000
    npm test

## Evals

    cd web
    set -a; source .env.local; set +a
    npm run eval                   # LIMIT=25 for the minimum; rerun to resume

Results are written to `web/evals/results.md`. Run between 10:00 and 23:00 IST, or many
restaurants will be closed. To retry everything, delete `web/evals/results.jsonl`.

## AI usage log
I built this project with Claude (Anthropic, `claude-sonnet-5-6`) as my coding assistant.
Claude wrote most of the code, tests and documentation. Gemini is the model inside Genie.

| Date (2026) | What Claude helped with | What I did |
|---|---|---|
| 24 Dec | Plan, data model, seed script, auth | Chose Python, Postgres, Gemini and Vercel AI SDK |
| 25 Dec | Search, cart, orders, safety rules, tests | Committed the code |
| 26 Dec | MCP server, saved allergies, Dockerfile | Committed the code |
| 27 Dec | Genie web app, eval script, debugging | Set up Neon, Render, Vercel and API keys; tested the MCP server and live app; ran the evals |

Changes made after testing:
- Chat errors were hidden, so they are now logged and shown.
- Evals showed Genie acting on a vague request, then only suggesting dishes, so the prompt was changed.
- Opening-hours enforcement was made switchable (`ENFORCE_HOURS`).

##**Results:** see `web/evals/results.md`.


