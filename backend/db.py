import os
from pymongo import AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

MONGO_URI = os.getenv(
    "MONGO_URI",
    "mongodb://localhost:27017/?replicaSet=rs0&directConnection=true",
)
DB_NAME = os.getenv("MONGO_DB", "abbottabad_ads")

_client: AsyncMongoClient | None = None


def get_client() -> AsyncMongoClient:
    global _client
    if _client is None:
        _client = AsyncMongoClient(MONGO_URI)
    return _client


def get_db() -> AsyncDatabase:
    return get_client()[DB_NAME]


async def close_client() -> None:
    global _client
    if _client is not None:
        await _client.close()
        _client = None
