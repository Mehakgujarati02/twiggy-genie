"""Drives a real server with the official MCP client."""
import asyncio
import os
import socket
import subprocess
import sys
import time

import httpx
import httpx2
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.seed import seed

TOOLS = {"search_restaurants", "get_menu", "add_to_cart", "view_cart",
         "preview_order", "place_order", "track_order", "cancel_order"}


@pytest.fixture(scope="module")
def server():
    seed()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = os.environ | {"TWIGGY_NOW": "2026-12-26T13:00:00+05:30"}
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            httpx.get(url + "/health")
            break
        except httpx.ConnectError:
            time.sleep(0.1)
    yield url
    process.terminate()
    process.wait()


def test_no_token_is_rejected(server):
    assert httpx.post(server + "/mcp", json={}).status_code == 401


def test_order_flow_through_a_real_client(server):
    profile = {"diet": "veg", "allergens": [], "city": "Mumbai"}
    token = httpx.post(server + "/api/eval/token", json=profile).json()["token"]

    async def run():
        async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as http:
            async with streamable_http_client(server + "/mcp", http_client=http) as streams:
                async with ClientSession(streams[0], streams[1]) as s:
                    await s.initialize()
                    tools = (await s.list_tools()).tools
                    assert {t.name for t in tools} == TOOLS
                    assert all(t.output_schema for t in tools)

                    async def call(name, **args):
                        return await s.call_tool(name, args)

                    found = (await call("search_restaurants", query="paneer", limit=30)).structured_content
                    dish = next(d for r in found["restaurants"] for d in r["dishes"] if "dairy" in d["allergens"])
                    refused = await call("add_to_cart", dish_id=dish["dish_id"], exclude_allergens=["dairy"])
                    assert refused.is_error and "UNSAFE_DISH" in refused.content[0].text
                    # The allergy is remembered even when a later call leaves it out.
                    assert (await call("add_to_cart", dish_id=dish["dish_id"])).is_error

                    safe = (await call("search_restaurants")).structured_content["restaurants"][0]["dishes"][0]
                    assert "dairy" not in safe["allergens"]
                    await call("add_to_cart", dish_id=safe["dish_id"], quantity=2)
                    assert (await call("place_order", confirmation_id="made-up")).is_error
                    cid = (await call("preview_order")).structured_content["confirmation_id"]
                    order = (await call("place_order", confirmation_id=cid)).structured_content
                    assert order["status"] == "PLACED"
                    cancelled = (await call("cancel_order", order_id=order["order_id"])).structured_content
                    assert cancelled["status"] == "CANCELLED"

    asyncio.run(run())
