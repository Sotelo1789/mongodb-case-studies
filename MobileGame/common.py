"""
Certificate of Authorship:
I have not discussed the Python language code in my program with anyone
other than my instructor or the teaching assistants assigned to this course.
I have not used Python language code obtained from another student,
or any other unauthorized source, either modified or unmodified.
If any Python language code or documentation used in my program
was obtained from another source, such as a textbook or course notes,
that has been clearly noted with a proper citation in the comments of my program.

GenAI Usage Declaration:
I used generative AI tools in completing this work, and I disclose my use below.
  Tool(s) used:       OpenAI Codex
  When / where used:  Midterm - Food Delivery and Mobile Game
  How used:           Assistance with drafting MongoDB models, PyMongo
                      code and design papers; debugging, checking
                      execution results and preparing the PDFs.
I verified all AI-assisted output and I take full ownership of the submitted work.

References: supplied Mobile Game case; https://www.mongodb.com/docs/manual/core/transactions/
"""

import argparse
import hashlib
import os
from datetime import datetime, timezone

from bson import BSON, json_util
from pymongo import MongoClient
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern


TIERS = ["Tanso", "Pilak", "Ginto", "Diyamante", "Bituin", "Alamat"]
HEROES = ["Sidapa", "Manananggal", "Tikbalang", "Bakunawa", "Diwata"]
PRE = "PRE"
DATABASE = "portfolio_mobilegame"
COLLECTIONS = ["legacy_players", "players", "matches", "player_matches", "player_heroes",
               "leaderboards", "seasons", "rank_rewards", "season_results"]


def parser(description):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--uri", default=os.environ.get("MONGODB_URI", "mongodb://127.0.0.1:27017/?replicaSet=rs0"))
    return p


def connect(uri):
    c = MongoClient(uri, serverSelectionTimeoutMS=5000, tz_aware=True)
    c.admin.command("ping")
    hello = c.admin.command("hello")
    if not hello.get("setName") and hello.get("msg") != "isdbgrid":
        c.close()
        raise RuntimeError("This exact-once implementation requires a replica set or sharded cluster")
    return c, c.get_database(DATABASE, read_concern=ReadConcern("majority"),
                            write_concern=WriteConcern(w="majority", j=True))


def show(title, value):
    print("\n" + title)
    print(json_util.dumps(value, indent=2, ensure_ascii=False))


def require(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


def counts(db):
    return {name: db[name].count_documents({}) for name in COLLECTIONS}


def rank(score):
    if score < 0:
        raise ValueError("Rank score must be nonnegative")
    level = min(score // 100, len(TIERS) - 1)
    return {"tier": TIERS[level], "rank_points": score - level * 100, "rank_score": score}


def profile(db, player_id, session=None):
    collection = db.players if session is not None else db.players.with_options(read_concern=ReadConcern("linearizable"))
    return collection.find_one({"_id": player_id}, {
        "name": 1, "region": 1, "season_id": 1, "tier": 1, "rank_points": 1,
        "stats": 1, "favorite_heroes": 1, "recent_matches": 1, "last_season": 1,
    }, session=session, max_time_ms=5000)


def profile_bytes(document):
    return len(BSON.encode(document))


def fingerprint(match):
    payload = {key: match[key] for key in ["_id", "ended_at", "ranked", "duration_s", "winner", "players"]}
    payload["players"] = sorted(payload["players"], key=lambda p: p["player_id"])
    return hashlib.sha256(json_util.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def normalize(payload):
    ended = payload["ended"]
    if isinstance(ended, str):
        ended = datetime.fromisoformat(ended)
    if ended.tzinfo is None:
        raise ValueError("Match time must include a timezone")
    rows = []
    for p in payload["players"]:
        if p["hero"] not in HEROES or p["team"] not in {"blue", "red"}:
            raise ValueError("Unknown demo hero or team")
        kda = p["kda"].split("/") if "kda" in p else None
        row = {"player_id": p["player_id"], "team": p["team"], "hero": p["hero"],
               "kills": int(kda[0]) if kda else p["kills"],
               "deaths": int(kda[1]) if kda else p["deaths"],
               "assists": int(kda[2]) if kda else p["assists"],
               "gold": p["gold"], "damage": p["damage"],
               "items": p.get("items"), "items_recorded": "items" in p}
        if any(type(row[k]) is not int or row[k] < 0 for k in ["kills", "deaths", "assists", "gold", "damage"]):
            raise ValueError("Statistics must be nonnegative integers")
        rows.append(row)
    if len(rows) != 10 or len({p["player_id"] for p in rows}) != 10:
        raise ValueError("A match must contain ten distinct players")
    if sum(p["team"] == "blue" for p in rows) != 5:
        raise ValueError("Both teams must have five players")
    if payload["winner"] not in {"blue", "red"} or type(payload["ranked"]) is not bool:
        raise ValueError("Invalid winner or ranked flag")
    if "duration_s" in payload:
        duration = payload["duration_s"]
    else:
        minutes, seconds = map(int, payload["duration"].split(":"))
        duration = minutes * 60 + seconds
    if type(duration) is not int or duration <= 0:
        raise ValueError("Duration must be a positive integer")
    return {"_id": payload["match_id"], "ended_at": ended.astimezone(timezone.utc),
            "ranked": payload["ranked"], "duration_s": duration, "winner": payload["winner"],
            "players": sorted(rows, key=lambda p: p["player_id"])}
