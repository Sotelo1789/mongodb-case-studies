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

Reference: https://www.mongodb.com/docs/manual/reference/read-concern-snapshot/
"""

from datetime import datetime, timezone

from pymongo.read_concern import ReadConcern

from common import HEROES


MAX_AGE_SECONDS = 300
REFRESH_INTERVAL_SECONDS = 120


def board_id(season, region, hero=None):
    return f"{season}|{region}|{hero or 'REGIONAL'}"


def refresh(client, db):
    """Production scheduler runs every two minutes; publish consistent snapshots.

    Region/hero is deliberately not the player shard key. In production each
    sort merges shard-local top-100 candidates, rather than sorting all profiles.
    """
    generated = datetime.now(timezone.utc)
    with client.start_session() as session:
        with session.start_transaction(read_concern=ReadConcern("snapshot")):
            season = db.seasons.find_one({"active": True}, session=session)["_id"]
            regions = sorted(db.players.distinct("region", {"season_id": season}, session=session))
            boards = []
            for region in regions:
                entries = list(db.players.find({"season_id": season, "region": region},
                    {"name": 1, "tier": 1, "rank_points": 1, "rank_score": 1}, session=session)
                    .sort([("rank_score", -1), ("_id", 1)]).limit(100))
                boards.append({"_id": board_id(season, region), "season_id": season,
                               "region": region, "hero": None, "generated_at": generated, "entries": entries})
                for hero in HEROES:
                    entries = list(db.player_heroes.find({"season_id": season, "region": region, "hero": hero},
                        {"_id": 0, "player_id": 1, "score": 1, "wins": 1, "ranked_matches": 1}, session=session)
                        .sort([("score", -1), ("player_id", 1)]).limit(100))
                    boards.append({"_id": board_id(season, region, hero), "season_id": season,
                                   "region": region, "hero": hero, "generated_at": generated, "entries": entries})
    # Monotonic replacement prevents an older refresh overwriting a newer one.
    for board in boards:
        existing = db.leaderboards.find_one({"_id": board["_id"]})
        if existing is None:
            db.leaderboards.insert_one(board)
        else:
            db.leaderboards.replace_one({"_id": board["_id"], "generated_at": {"$lte": generated}}, board)
    return len(boards)


def read_board(db, region, hero=None):
    season = db.seasons.find_one({"active": True})["_id"]
    board = db.leaderboards.find_one({"_id": board_id(season, region, hero)})
    if board is None:
        raise RuntimeError("Leaderboard is not ready; request a refresh")
    age = (datetime.now(timezone.utc) - board["generated_at"]).total_seconds()
    if age > MAX_AGE_SECONDS:
        raise RuntimeError("Leaderboard is over five minutes old; refresh before serving")
    return {"season_id": season, "region": region, "hero": hero,
            "generated_at": board["generated_at"], "age_seconds": round(age, 3),
            "max_allowed_age_seconds": MAX_AGE_SECONDS,
            "refresh_interval_seconds": REFRESH_INTERVAL_SECONDS, "entries": board["entries"][:10]}
