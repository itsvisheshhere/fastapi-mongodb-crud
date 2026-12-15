# FastAPI item service

A MongoDB-backed REST API for named items with custom attributes. The service creates a unique name index at startup and maintains creation and update timestamps.

## Run locally

Start MongoDB and use Python 3.10 or later.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m uvicorn app:app --reload
```

The service reads `MONGO_URI` (default `mongodb://localhost:27017`) and `DB_NAME` (default `project_3`). Keep credentials out of Git. Open [interactive docs](http://127.0.0.1:8000/docs) to try requests. The API has no authentication, so keep it local.

```sh
curl -X POST http://127.0.0.1:8000/items -H 'Content-Type: application/json' -d '{"name":"Notebook","quantity":2}'
curl 'http://127.0.0.1:8000/items?name=note&skip=0&limit=10'
```

Use GET, PATCH or DELETE on `/items/{id}` with the returned ID. GET `/health` checks the web process only.

## Integration tests

Run `DB_NAME=items_test python -m pytest -q` against a disposable local MongoDB instance. The tests write and delete records.
