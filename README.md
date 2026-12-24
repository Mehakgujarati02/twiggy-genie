# Twiggy Genie

Food-ordering agent: Commerce API + MCP server (Python) and the Genie web app.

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
