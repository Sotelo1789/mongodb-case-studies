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

References: https://www.mongodb.com/docs/manual/reference/operator/aggregation/merge/
and https://www.mongodb.com/docs/manual/core/hashed-sharding/
"""

from common import HEROES, PRE, TIERS, connect, counts, fingerprint, normalize, parser, require, show


def norm_expression():
    return {
        "_id": "$matches.match_id", "ended_at": {"$toDate": "$matches.ended"},
        "ranked": "$matches.ranked", "winner": "$matches.winner",
        "duration_s": {"$cond": [
            {"$ne": [{"$type": "$matches.duration_s"}, "missing"]}, "$matches.duration_s",
            {"$let": {"vars": {"parts": {"$split": ["$matches.duration", ":"]}},
                      "in": {"$add": [{"$multiply": [{"$toInt": {"$arrayElemAt": ["$$parts", 0]}}, 60]},
                                       {"$toInt": {"$arrayElemAt": ["$$parts", 1]}}]}}}]},
        "players": {"$map": {"input": "$matches.players", "as": "p", "in": {
            "player_id": "$$p.player_id", "team": "$$p.team", "hero": "$$p.hero",
            "kills": {"$ifNull": ["$$p.kills", {"$toInt": {"$arrayElemAt": [{"$split": ["$$p.kda", "/"]}, 0]}}]},
            "deaths": {"$ifNull": ["$$p.deaths", {"$toInt": {"$arrayElemAt": [{"$split": ["$$p.kda", "/"]}, 1]}}]},
            "assists": {"$ifNull": ["$$p.assists", {"$toInt": {"$arrayElemAt": [{"$split": ["$$p.kda", "/"]}, 2]}}]},
            "gold": "$$p.gold", "damage": "$$p.damage", "items": {"$ifNull": ["$$p.items", None]},
            "items_recorded": {"$isArray": "$$p.items"},
        }}},
    }


def merge(source, pipeline, target):
    list(source.aggregate(pipeline + [{"$merge": {
        "into": target, "on": "_id", "whenMatched": "fail", "whenNotMatched": "insert"}}]))


def indexes(db):
    db.players.create_index([("_id", "hashed")], name="player_shard_key")
    db.matches.create_index([("_id", "hashed")], name="match_shard_key")
    db.player_matches.create_index([("player_id", "hashed")], name="history_shard_key")
    db.player_heroes.create_index([("player_id", "hashed")], name="hero_shard_key")
    db.rank_rewards.create_index([("player_id", "hashed")], name="reward_shard_key")
    db.season_results.create_index([("player_id", "hashed")], name="career_shard_key")
    db.players.create_index([("season_id", 1), ("region", 1), ("rank_score", -1), ("_id", 1)], name="regional_ranking")
    db.player_matches.create_index([("player_id", 1), ("ended_at", -1), ("match_id", -1)], name="player_history")
    db.player_heroes.create_index([("season_id", 1), ("region", 1), ("hero", 1), ("score", -1), ("player_id", 1)], name="hero_ranking")
    db.seasons.create_index([("active", 1)], unique=True, partialFilterExpression={"active": True}, name="one_active_season")
    db.season_results.create_index([("player_id", 1), ("season_number", -1)], name="career_history")


def migrate(db):
    require(db.legacy_players.count_documents({}) == 18, "Expected 18 legacy players")
    if any(db[name].count_documents({}) for name in ["players", "matches", "player_matches"]):
        raise RuntimeError("Migration targets must be empty; restart the dedicated demo with --reset")
    originals = list(db.legacy_players.find({}))
    expected = {}
    owner_delta = {}
    for p in originals:
        require(p["tier"] in TIERS and p["rank_points"] >= 0, "Legacy rank is valid: " + p["_id"])
        for entry in p["matches"]:
            normalized = normalize(entry)
            require(p["_id"] in {q["player_id"] for q in normalized["players"]}, "Copy belongs to a participant")
            key = normalized["_id"]
            signature = fingerprint(normalized)
            if key in expected:
                require(expected[key]["fingerprint"] == signature, "Shared match copies agree: " + key)
            else:
                expected[key] = {"fingerprint": signature, "players": {q["player_id"] for q in normalized["players"]}, "owners": set()}
            expected[key]["owners"].add(p["_id"])
            pair = (p["_id"], key)
            if pair in owner_delta:
                require(owner_delta[pair] == entry["points_change"], "Duplicate deltas agree")
            owner_delta[pair] = entry["points_change"]
    require(all(v["owners"] == v["players"] for v in expected.values()), "Every source match is copied to all ten participants")
    base = [{"$unwind": "$matches"}, {"$set": {"normalized": norm_expression()}}]
    merge(db.legacy_players, base + [
        {"$group": {"_id": "$normalized._id", "match": {"$first": "$normalized"}}},
        {"$replaceWith": "$match"}, {"$set": {"season_id": PRE, "schema_version": 1, "legacy": True}},
    ], "matches")
    # Each owner retains its own delta; full-match copies differ in that field.
    merge(db.legacy_players, base + [
        {"$set": {"own": {"$arrayElemAt": [{"$filter": {"input": "$normalized.players", "as": "p",
                                  "cond": {"$eq": ["$$p.player_id", "$_id"]}}}, 0]}}},
        {"$project": {"_id": {"$concat": ["$_id", "|", "$normalized._id"]}, "player_id": "$_id",
                      "match_id": "$normalized._id", "ended_at": "$normalized.ended_at", "season_id": {"$literal": PRE},
                      "region": "$region", "ranked": "$normalized.ranked", "hero": "$own.hero", "team": "$own.team",
                      "won": {"$eq": ["$own.team", "$normalized.winner"]}, "kills": "$own.kills",
                      "deaths": "$own.deaths", "assists": "$own.assists", "points_change": "$matches.points_change"}},
        {"$set": {"hero_score_delta": {"$cond": ["$ranked", {"$cond": ["$won", 20, 5]}, 0]}}},
        {"$group": {"_id": "$_id", "row": {"$first": "$$ROOT"}, "copies": {"$sum": 1}}},
        {"$replaceWith": {"$mergeObjects": ["$row", {"legacy_copies": "$copies",
            "duplicate_points_removed": {"$multiply": [{"$subtract": ["$copies", 1]}, "$row.points_change"]}}]}},
    ], "player_matches")
    for name in ["seasons", "leaderboards", "rank_rewards", "season_results"]:
        if name not in db.list_collection_names():
            db.create_collection(name)
    indexes(db)
    merge(db.player_matches, [
        {"$match": {"ranked": True}},
        {"$group": {"_id": {"player_id": "$player_id", "hero": "$hero"}, "region": {"$first": "$region"},
                    "score": {"$sum": "$hero_score_delta"}, "ranked_matches": {"$sum": 1},
                    "wins": {"$sum": {"$cond": ["$won", 1, 0]}}}},
        {"$project": {"_id": {"$concat": ["$_id.player_id", "|", PRE, "|", "$_id.hero"]},
                      "player_id": "$_id.player_id", "season_id": {"$literal": PRE},
                      "hero": "$_id.hero", "region": 1, "score": 1, "ranked_matches": 1, "wins": 1}},
    ], "player_heroes")
    merge(db.legacy_players, [
        {"$lookup": {"from": "player_matches", "let": {"id": "$_id"}, "pipeline": [
            {"$match": {"$expr": {"$eq": ["$player_id", "$$id"]}}},
            {"$sort": {"ended_at": -1, "match_id": -1}},
            {"$facet": {
                "totals": [{"$group": {"_id": None, "matches": {"$sum": 1},
                    "wins": {"$sum": {"$cond": ["$won", 1, 0]}}, "extra_delta": {"$sum": "$duplicate_points_removed"}}}],
                "recent": [{"$limit": 10}, {"$project": {"_id": 0, "player_id": 0, "region": 0,
                                                                     "legacy_copies": 0, "duplicate_points_removed": 0}}],
                "heroes": [{"$group": {"_id": "$hero", "count": {"$sum": 1}}}, {"$sort": {"count": -1, "_id": 1}}, {"$limit": 120}],
            }},
        ], "as": "computed"}},
        {"$set": {"computed": {"$arrayElemAt": ["$computed", 0]}}},
        {"$set": {"totals": {"$arrayElemAt": ["$computed.totals", 0]}}},
        {"$set": {"rank_score": {"$subtract": [{"$add": [
            {"$multiply": [{"$indexOfArray": [TIERS, "$tier"]}, 100]}, "$rank_points"]}, "$totals.extra_delta"]}}},
        {"$set": {"tier_number": {"$toInt": {"$min": [{"$floor": {"$divide": ["$rank_score", 100]}}, 5]}}}},
        {"$project": {"name": 1, "region": 1, "rank_score": 1, "season_id": {"$literal": PRE}, "schema_version": {"$literal": 1},
                      "tier": {"$arrayElemAt": [TIERS, {"$toInt": "$tier_number"}]},
                      "rank_points": {"$subtract": ["$rank_score", {"$multiply": ["$tier_number", 100]}]},
                      "stats": {"total_matches": "$totals.matches", "wins": "$totals.wins",
                                "win_rate": {"$divide": ["$totals.wins", "$totals.matches"]}},
                      "hero_counts": {"$arrayToObject": {"$map": {"input": "$computed.heroes", "as": "h", "in": {"k": "$$h._id", "v": "$$h.count"}}}},
                      "favorite_heroes": {"$map": {"input": {"$slice": ["$computed.heroes", 3]}, "as": "h", "in": {"hero": "$$h._id", "matches": "$$h.count"}}},
                      "recent_matches": "$computed.recent", "last_season": {"$literal": None}}},
    ], "players")
    db.seasons.insert_one({"_id": PRE, "name": "Pre-Season", "season_number": 0, "active": True,
                           "starts_at": None, "ends_at": None, "phase": "open"})
    for match in db.matches.find({}):
        require(fingerprint(match) == expected[match["_id"]]["fingerprint"], "Canonical match facts preserved: " + match["_id"])
        db.matches.update_one({"_id": match["_id"]}, {"$set": {"payload_fingerprint": fingerprint(match)}})
    require(db.matches.count_documents({}) == 20, "20 distinct full matches replace repeated full copies")
    require(db.player_matches.count_documents({}) == 200, "200 distinct player/match results are retained")
    for old in originals:
        result = db.players.find_one({"_id": old["_id"]})
        unique = {m["match_id"] for m in old["matches"]}
        require(result["stats"]["total_matches"] == len(unique), "Unique match total preserved: " + old["_id"])
        corrections = sum(row["duplicate_points_removed"] for row in db.player_matches.find({"player_id": old["_id"]}))
        raw_score = TIERS.index(old["tier"]) * 100 + old["rank_points"]
        require(result["rank_score"] == raw_score - corrections, "Rank correction agrees with duplicate deltas: " + old["_id"])
    from leaderboards import refresh
    refresh(db.client, db)


def main():
    args = parser("Aggregate legacy matches into bounded profiles and normalized history").parse_args()
    client, db = connect(args.uri)
    try:
        show("Collection counts BEFORE migration", counts(db))
        migrate(db)
        show("Collection counts AFTER migration", counts(db))
        show("Veteran AFTER migration", db.players.find_one({"_id": "P-001"}))
        show("New player AFTER migration", db.players.find_one({"_id": "P-018"}))
        show("Migrated full match - old format normalized", db.matches.find_one({"_id": "M-001"}))
        show("Duplicate repair ledger", db.player_matches.find_one({"player_id": "P-018", "match_id": "M-019"}))
    finally:
        client.close()


if __name__ == "__main__":
    main()
