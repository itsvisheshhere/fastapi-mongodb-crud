"""
test_api.py - automated checks for the Project 3 API.

Run (Mongo must be up):  pytest -v
Needs:                   pip install pytest httpx

Every test goes through HTTP only, and every item a test creates is deleted
afterwards, so it needs no knowledge of app.py internals and leaves your
existing data alone.
"""

import uuid

import pytest
from fastapi.testclient import TestClient
from starlette.testclient import TestClient as TestClient
from app import app

MISSING_ID = "507f1f77bcf86cd799439011"  # valid ObjectId format, never exists


@pytest.fixture(scope="module")
def client():
    # The `with` block runs startup/shutdown (lifespan), so the unique index gets built.
    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_item(client):
    """Create items with unique names; delete them all when the test ends."""
    created = []

    def _make(**extra):
        name = f"pytest-{uuid.uuid4().hex[:10]}"
        res = client.post("/items", json={"name": name, **extra})
        assert res.status_code == 201, res.text
        item = res.json()
        created.append(item["id"])
        return item

    yield _make

    for item_id in created:
        client.delete(f"/items/{item_id}")  # ignore 404 if the test already deleted it


# ---------- health ----------

def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


# ---------- create ----------

def test_create_returns_201_and_server_fields(make_item):
    item = make_item()
    assert item["name"].startswith("pytest-")
    assert "id" in item and "_id" not in item
    assert "created_at" in item


def test_create_duplicate_name_returns_409(client, make_item):
    item = make_item()
    res = client.post("/items", json={"name": item["name"]})
    assert res.status_code == 409


def test_create_empty_name_returns_422(client):
    assert client.post("/items", json={"name": ""}).status_code == 422


def test_create_missing_name_returns_422(client):
    assert client.post("/items", json={}).status_code == 422


def test_create_ignores_client_supplied_id(client, make_item):
    name = f"pytest-{uuid.uuid4().hex[:10]}"
    res = client.post("/items", json={"name": name, "id": "forged"})
    assert res.status_code == 201
    item = res.json()
    client.delete(f"/items/{item['id']}")
    assert item["id"] != "forged"


# ---------- read ----------

def test_get_item_by_id(client, make_item):
    item = make_item()
    res = client.get(f"/items/{item['id']}")
    assert res.status_code == 200
    assert res.json()["name"] == item["name"]


def test_get_invalid_id_returns_400(client):
    assert client.get("/items/abc123").status_code == 400


def test_get_missing_id_returns_404(client):
    assert client.get(f"/items/{MISSING_ID}").status_code == 404


def test_list_returns_a_list(client):
    res = client.get("/items")
    assert res.status_code == 200
    assert isinstance(res.json(), list)


def test_list_name_filter_finds_item(client, make_item):
    item = make_item()
    res = client.get("/items", params={"name": item["name"].upper()})  # case-insensitive
    assert res.status_code == 200
    assert item["id"] in [i["id"] for i in res.json()]


def test_list_name_filter_treats_regex_chars_literally(client):
    # re.escape means ".*" is searched as text, not as "match everything"
    res = client.get("/items", params={"name": ".*"})
    assert res.status_code == 200
    assert res.json() == []


def test_list_limit_is_respected(client, make_item):
    make_item()
    make_item()
    res = client.get("/items", params={"limit": 1})
    assert res.status_code == 200
    assert len(res.json()) == 1


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 101}, {"skip": -1}])
def test_list_rejects_out_of_range_params(client, params):
    assert client.get("/items", params=params).status_code == 422


# ---------- update ----------

def test_patch_updates_name(client, make_item):
    item = make_item()
    new_name = f"pytest-{uuid.uuid4().hex[:10]}"
    res = client.patch(f"/items/{item['id']}", json={"name": new_name})
    assert res.status_code == 200
    assert res.json()["name"] == new_name
    assert client.get(f"/items/{item['id']}").json()["name"] == new_name


def test_patch_empty_body_returns_400(client, make_item):
    item = make_item()
    assert client.patch(f"/items/{item['id']}", json={}).status_code == 400


def test_patch_to_existing_name_returns_409(client, make_item):
    a = make_item()
    b = make_item()
    res = client.patch(f"/items/{b['id']}", json={"name": a["name"]})
    assert res.status_code == 409


def test_patch_missing_id_returns_404(client):
    res = client.patch(f"/items/{MISSING_ID}", json={"name": "whatever"})
    assert res.status_code == 404


def test_patch_invalid_id_returns_400(client):
    assert client.patch("/items/abc123", json={"name": "x"}).status_code == 400


# ---------- delete ----------

def test_delete_then_get_returns_404(client, make_item):
    item = make_item()
    assert client.delete(f"/items/{item['id']}").status_code == 204
    assert client.get(f"/items/{item['id']}").status_code == 404


def test_delete_missing_id_returns_404(client):
    assert client.delete(f"/items/{MISSING_ID}").status_code == 404


def test_delete_invalid_id_returns_400(client):
    assert client.delete("/items/abc123").status_code == 400
