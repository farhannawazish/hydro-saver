import os
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.database import Database
from pymongo.errors import PyMongoError

load_dotenv(Path(__file__).with_name(".env"))


_client: MongoClient | None = None


def get_database() -> Database:
    global _client

    uri = os.getenv("MONGODB_URI")
    if not uri:
        raise RuntimeError("MONGODB_URI is not configured.")

    if _client is None:
        _client = MongoClient(uri, serverSelectionTimeoutMS=10_000, tz_aware=True)

    return _client[os.getenv("MONGODB_DATABASE", "hydroniq")]
