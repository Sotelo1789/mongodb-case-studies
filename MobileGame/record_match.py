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

References: https://www.mongodb.com/docs/manual/core/transactions/
https://www.mongodb.com/docs/languages/python/pymongo-driver/current/crud/transactions/
"""

from copy import deepcopy

from pymongo.errors import DuplicateKeyError
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

from common import TIERS, fingerprint, normalize, rank


def same_result(existing, signature):
    if existing["payload_fingerprint"] != signature:
        raise ValueError("Match ID already belongs to a different result")
    if existing.get("legacy"):
        # Historical displayed rank outcomes were not stored. Do not invent them.
        return {"created": False, "match_id": existing["_id"], "legacy": True, "outcomes": None}
    return {"created": False, "match_id": existing["_id"], "outcomes": existing["outcomes"]}


def record(client, db, payload):
    match = normalize(deepcopy(payload))
    signature = fingerprint(match)

    def transaction(session):
        existing = db.matches.find_one({"_id": match["_id"]}, session=session)
        if existing is not None:
            return same_result(existing, signature)
        season = db.seasons.find_one({"active": True, "phase": "open"}, session=session)
        if season is None:
            raise RuntimeError("Ranked result processing is paused for season maintenance")
        document = {**match, "season_id": season["_id"], "schema_version": 1,
                    "legacy": False, "payload_fingerprint": signature}
        # Insert first: the stable match ID is the exact-once transaction gate.
        db.matches.insert_one(document, session=session)
        outcomes = []
        for result in match["players"]:
            pid = result["player_id"]
            player = db.players.find_one({"_id": pid}, session=session)
            if player is None or player["season_id"] != season["_id"]:
                raise ValueError("Player missing or not initialized for current season: " + pid)
            won = result["team"] == match["winner"]
            requested = (18 if won else -15) if match["ranked"] else 0
            before = {key: player[key] for key in ["tier", "rank_points", "rank_score"]}
            after = rank(max(0, player["rank_score"] + requested))
            applied = after["rank_score"] - before["rank_score"]
            summary = {"match_id": match["_id"], "ended_at": match["ended_at"], "season_id": season["_id"],
                       "ranked": match["ranked"], "hero": result["hero"], "team": result["team"],
                       "won": won, "kills": result["kills"], "deaths": result["deaths"],
                       "assists": result["assists"], "points_change": applied,
                       "hero_score_delta": (20 if won else 5) if match["ranked"] else 0}
            db.player_matches.insert_one({"_id": f"{pid}|{match['_id']}", "player_id": pid,
                                         "region": player["region"], **summary}, session=session)
            stats = player["stats"]
            totals, wins = stats["total_matches"] + 1, stats["wins"] + int(won)
            hero_counts = dict(player["hero_counts"])
            hero_counts[result["hero"]] = hero_counts.get(result["hero"], 0) + 1
            favorite = [{"hero": hero, "matches": count} for hero, count in
                        sorted(hero_counts.items(), key=lambda pair: (-pair[1], pair[0]))[:3]]
            db.players.update_one({"_id": pid}, {"$set": {**after,
                "stats": {"total_matches": totals, "wins": wins, "win_rate": wins / totals},
                "hero_counts": hero_counts, "favorite_heroes": favorite},
                "$push": {"recent_matches": {"$each": [summary],
                    "$sort": {"ended_at": -1, "match_id": -1}, "$slice": 10}}}, session=session)
            if match["ranked"]:
                db.player_heroes.update_one({"_id": f"{pid}|{season['_id']}|{result['hero']}", "player_id": pid}, {
                    "$setOnInsert": {"player_id": pid, "season_id": season["_id"],
                                     "region": player["region"], "hero": result["hero"]},
                    "$inc": {"score": summary["hero_score_delta"], "ranked_matches": 1, "wins": int(won)}},
                    upsert=True, session=session)
            rewards = []
            for tier in TIERS[TIERS.index(before["tier"]) + 1:TIERS.index(after["tier"]) + 1]:
                reward_id = f"{pid}|{season['_id']}|{tier}"
                grant = {"_id": reward_id, "player_id": pid, "season_id": season["_id"], "tier": tier,
                         "trigger_match_id": match["_id"], "rank_basis": after,
                         "kind": "tier_unlock", "status": "entitled"}
                db.rank_rewards.update_one({"_id": reward_id, "player_id": pid}, {"$setOnInsert": grant}, upsert=True, session=session)
                rewards.append(reward_id)
            outcomes.append({"player_id": pid, "before": before, "after": after,
                             "points_change": applied, "promoted": TIERS.index(after["tier"]) > TIERS.index(before["tier"]),
                             "demoted": TIERS.index(after["tier"]) < TIERS.index(before["tier"]), "reward_ids": rewards})
        db.matches.update_one({"_id": match["_id"]}, {"$set": {"outcomes": outcomes}}, session=session)
        return {"created": True, "match_id": match["_id"], "outcomes": outcomes}

    try:
        with client.start_session() as session:
            return session.with_transaction(transaction, read_concern=ReadConcern("snapshot"),
                                            write_concern=WriteConcern(w="majority", j=True))
    except DuplicateKeyError:
        # Another concurrent submission may have committed this match gate.
        existing = db.matches.find_one({"_id": match["_id"]})
        if existing is None:
            raise
        return same_result(existing, signature)
