from fastapi.testclient import TestClient

from app.main import app
from app.seed import seed

seed()
client = TestClient(app)
PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Pune", "budget": 400}


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_eval_token_creates_a_fresh_user_with_that_profile():
    a = client.post("/api/eval/token", json=PROFILE).json()["token"]
    b = client.post("/api/eval/token", json=PROFILE).json()["token"]
    assert a != b
    me = client.get("/api/me", headers=auth(a)).json()
    assert {k: me[k] for k in PROFILE} == PROFILE


def test_bad_token_and_unknown_values_are_rejected():
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers=auth("nope")).status_code == 401
    for bad in ({"city": "Atlantis"}, {"allergens": ["peanuts"]}, {"diet": "vegan"}):
        assert client.post("/api/eval/token", json=PROFILE | bad).status_code == 422
