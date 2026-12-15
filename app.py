
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import FastAPI, Request, Response, HTTPException, status, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, ConfigDict
from pymongo import MongoClient
from pymongo.errors import PyMongoError, ServerSelectionTimeoutError, DuplicateKeyError
from sympy import limit
from tomlkit import item

Mongo_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
DB_NAME = os.getenv("DB_NAME", "project_3")

client = MongoClient(Mongo_URI, serverSelectionTimeoutMs=3000)
col = client[DB_NAME]["items"]

# fields the client is never allowed to set or overwrite.
PROTECTED_FIELDS = {"_id", "id", "created_at", "updated_at"}

# ---------strtup / shutdown ---------

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        col.create_index("name", unique=True)
    except PyMongoError as e:
        print(f"Error creating index: {e}")
    yield
    client.close()

app =FastAPI(lifespan=lifespan)

@app.exception_handler(ServerSelectionTimeoutError)
async def mongo_down_handler(request: Request, exec: ServerSelectionTimeoutError):
    return JSONResponse(status_code=503, content={"detail": "Database unavailable. Please try again later."})

# ---------models ---------

class ItemIn(BaseModel):
    name: str = Field(min_length=1)
    model_config = ConfigDict(extra="allow")

class ItemUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1)

    model_config = ConfigDict(extra="allow")

#helpers

def to_oid(id:str) -> ObjectId:
    try:
        return ObjectId(id)
    except (InvalidId, TypeError):
        raise HTTPException(status_code=400, detail="Invalid ID format")

def serialize(doc: dict) -> dict:
    doc["id"] = str(doc.pop("_id"))
    return doc

def clean(data: dict) -> dict:
    """Drop fields the client must not control."""
    return {k: v for k, v in data.items() if k not in PROTECTED_FIELDS}

# ---------routes ---------
@app.get("/health")
def health():
    #return {"status": "ok"}
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}

@app.post("/items")
def create_item(item: ItemIn):
    doc = clean(item.model_dump())
    doc["created_at"] = datetime.now(timezone.utc)
    doc["updated_at"] = doc["created_at"]
    try:
        result = col.insert_one(doc)
        return serialize(col.find_one({"_id": result.inserted_id}))
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="Item with this name already exists.")


@app.get("/items")
def read_items(
    name: Optional[str] = Query(None, description="Case-insensitive search for item name"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
):
    query = {}
    if name:
        query["name"] = {"$regex": re.escape(name), "$options": "i"}
    cursor = col.find(query).sort("created_at", 1).skip(skip).limit(limit)
    return [serialize(item) for item in cursor]


@app.get("/items/{id}")
def get_item(id: str):
    doc = col.find_one({"_id": to_oid(id)})
    if not doc:
        raise HTTPException(status_code=404, detail="Item not found")
    return serialize(doc)


@app.patch("/items/{id}")
def update_item(id: str, changes: ItemUpdate):
    update = clean(changes.model_dump(exclude_unset=True))
    if not update:
        raise HTTPException(status_code=400, detail="No fields to update")
    update["updated_at"] = datetime.now(timezone.utc)
    try:
        result = col.update_one({"_id": to_oid(id)}, {"$set": update})
    except DuplicateKeyError:
        raise HTTPException(status_code=409, detail="Another item already has that name")
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Item not found")
    return serialize(col.find_one({"_id": to_oid(id)}))


@app.delete("/items/{id}", status_code=204)
def delete_item(id: str):
    result = col.delete_one({"_id": to_oid(id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Item not found")