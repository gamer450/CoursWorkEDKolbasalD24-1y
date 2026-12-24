import shelve
import time

CACHE_PATH = "cache_data"


def cache_set(key: str, value, ttl_seconds: int = 3600):
    with shelve.open(CACHE_PATH) as db:
        db[key] = {"value": value, "expires": time.time() + ttl_seconds}


def cache_get(key: str):
    with shelve.open(CACHE_PATH) as db:
        item = db.get(key)
        if not item:
            return None
        if item["expires"] < time.time():
            del db[key]
            return None
        return item["value"]


def cache_stats():
    with shelve.open(CACHE_PATH) as db:
        keys = list(db.keys())
        return {"keys": len(keys), "keys_list": keys[:20]}