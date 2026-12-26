from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from app.main import app
from app.seed import seed

seed()
client = TestClient(app)


def test_order_over_http_and_parallel_places_create_one_order(monkeypatch):
    monkeypatch.setenv("TWIGGY_NOW", "2026-12-26T13:00:00+05:30")
    profile = {"diet": "veg", "allergens": [], "city": "Delhi"}
    token = client.post("/api/eval/token", json=profile).json()["token"]
    h = {"Authorization": f"Bearer {token}"}
    dish = client.get("/api/search", headers=h).json()[0]
    assert client.get(f"/api/restaurants/{dish['restaurant_id']}/menu", headers=h).status_code == 200
    assert client.post("/api/cart", headers=h, json={"dish_id": dish["dish_id"]}).status_code == 200
    ids = [client.post("/api/orders/preview", headers=h).json()["confirmation_id"] for _ in range(4)]
    with ThreadPoolExecutor(4) as pool:
        codes = list(pool.map(
            lambda cid: client.post("/api/orders", headers=h, json={"confirmation_id": cid}).status_code, ids))
    assert sorted(codes) == [201, 409, 409, 409]
