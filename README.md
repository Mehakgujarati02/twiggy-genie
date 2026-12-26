# Twiggy Genie

Food-ordering agent: Commerce API + MCP server (Python) and the Genie web app.

##Day 1 built the foundation:

Data: 120 restaurants and 3,000 dishes load into Postgres.

Accounts: users can sign up and log in, with diet, allergens, city and budget saved.

Test token: /api/eval/token creates a new user for the judges' automated tests.

Security: only hashes of passwords and tokens are stored.

Tests: 2 tests pass on a local Postgres.


#Day 2: commerce logic (the most important day)

Search with filters: cuisine, veg, price, rating, ETA.

ETA = prep time + distance travel time.

Menus and carts (one cart per user).

Guardrails: allergen, diet, closed restaurant.

Preview and place order: confirmation id that expires and works once; extra confirmation above Rs 2,000.

Order status simulator, tracking, cancelling.

Tests for each rule.

Done when: an order can go from search to delivered, and unsafe orders are refused.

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
