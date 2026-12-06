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

Reference: https://www.mongodb.com/docs/manual/tutorial/analyze-query-plan/
"""

from copy import deepcopy
from datetime import datetime, timezone, timedelta

from common import HEROES, connect, counts, parser, profile, profile_bytes, require, show
from leaderboards import MAX_AGE_SECONDS, read_board, refresh
from record_match import record


def history(db, pid, size=20, cursor=None):
    query = {"player_id": pid}
    if cursor:
        ended, mid = cursor
        query["$or"] = [{"ended_at": {"$lt": ended}}, {"ended_at": ended, "match_id": {"$lt": mid}}]
    return list(db.player_matches.find(query).sort([("ended_at", -1), ("match_id", -1)]).limit(size))


def all_write_state(db):
    return {"counts": counts(db), "players": list(db.players.find({}).sort("_id", 1)),
            "hero_scores": list(db.player_heroes.find({}).sort("_id", 1)),
            "rewards": list(db.rank_rewards.find({}).sort("_id", 1))}


def demo_payload():
    ids = [1, 18, 2, 3, 4, 5, 6, 7, 8, 9]
    return {"match_id": "DEMO-NEW-001", "ended": "2026-10-03T12:00:00+08:00", "ranked": True,
            "duration_s": 931, "winner": "blue", "players": [
                {"player_id": f"P-{n:03}", "team": "blue" if i < 5 else "red", "hero": HEROES[i % 5],
                 "kills": 8 if i < 5 else 3, "deaths": 2 if i < 5 else 6, "assists": 11,
                 "gold": 11840, "damage": 64210, "items": ["Kampilan", "Anting-Anting", "Bakya"]}
                for i, n in enumerate(ids)]}


def main():
    args = parser("Run AP1/AP2/AP3/AP4/AP5 and verify real state changes").parse_args()
    client, db = connect(args.uri)
    try:
        for pid in ["P-001", "P-018"]:
            show("AP1 profile BEFORE match " + pid, profile(db, pid))
            show("AP1 BSON bytes BEFORE match " + pid, {
                "legacy_document_bytes": profile_bytes(db.legacy_players.find_one({"_id": pid})),
                "profile_response_bytes": profile_bytes(profile(db, pid)),
                "scope": "encoded BSON response document only; excludes transport overhead"})
        show("AP2 collection counts BEFORE recording", counts(db))
        show("AP2 full match BEFORE recording", db.matches.find_one({"_id": "DEMO-NEW-001"}))
        result = record(client, db, demo_payload())
        require(result["created"], "First match submission was recorded")
        show("AP2 committed outcomes for all ten players", result)
        show("AP2 collection counts AFTER recording", counts(db))
        for pid in ["P-001", "P-018"]:
            p = profile(db, pid)
            show("AP1 profile AFTER match " + pid, p)
            show("AP1 BSON bytes AFTER match " + pid, profile_bytes(p))
            require(p["recent_matches"][0]["match_id"] == "DEMO-NEW-001", "Committed match immediately appears: " + pid)
        before_retry = all_write_state(db)
        retry = record(client, db, demo_payload())
        require(not retry["created"] and retry["outcomes"] == result["outcomes"], "Retry returns original committed rank outcomes")
        require(before_retry == all_write_state(db), "Retry changes no player's rank, points, match count, subset, hero score or reward")
        show("AP2 retry verification for ALL players", {
            "retry_created": retry["created"], "original_outcomes_equal": retry["outcomes"] == result["outcomes"],
            "state_equal": before_retry == all_write_state(db), "players_checked": len(before_retry["players"]),
            "player_counts_and_rank_before_after": [{"player_id": p["_id"], "tier": p["tier"],
                "rank_points": p["rank_points"], "rank_score": p["rank_score"],
                "total_matches": p["stats"]["total_matches"]} for p in before_retry["players"]]})
        # Conflicting retry and a missing tenth player both leave the database intact.
        bad = deepcopy(demo_payload())
        bad["duration_s"] += 1
        try:
            record(client, db, bad)
            raise AssertionError("Conflicting match ID should fail")
        except ValueError as exc:
            show("AP2 expected conflicting retry rejection", str(exc))
        bad = deepcopy(demo_payload())
        bad["match_id"] = "DEMO-ABORT-001"
        bad["players"][-1]["player_id"] = "P-MISSING"
        try:
            record(client, db, bad)
            raise AssertionError("Missing player should fail")
        except ValueError as exc:
            show("AP2 expected transaction rollback", str(exc))
        require(before_retry == all_write_state(db), "Rejected writes roll back every player and the new match gate")
        rows = history(db, "P-001", 5)
        show("AP5 veteran page 1 - five matches", rows)
        pages = [rows]
        while rows:
            last = rows[-1]
            rows = history(db, "P-001", 5, (last["ended_at"], last["match_id"]))
            if rows:
                pages.append(rows)
        # A final short page is still the oldest page (21 matches => 5 pages).
        show("AP5 veteran oldest page - keyset walk", {"page": len(pages), "page_size": 5, "matches": pages[-1]})
        require(sum(len(p) for p in pages) == 21, "Keyset pagination returns all 21 veteran matches exactly once")
        show("AP4 immutable full match", db.matches.find_one({"_id": "DEMO-NEW-001"}))
        refresh(client, db)
        for hero in [None, "Sidapa"]:
            show("AP3 regional top 10" if hero is None else "AP3 Sidapa hero top 10", read_board(db, "PH", hero))
        key = "PRE|PH|REGIONAL"
        original = db.leaderboards.find_one({"_id": key})
        db.leaderboards.update_one({"_id": key}, {"$set": {"generated_at": datetime.now(timezone.utc) - timedelta(seconds=MAX_AGE_SECONDS + 5)}})
        try:
            read_board(db, "PH")
            raise AssertionError("Stale leaderboard should not be served")
        except RuntimeError as exc:
            show("AP3 expected stale-board rejection", str(exc))
        db.leaderboards.replace_one({"_id": key}, original)
        plans = [
            ("AP1 profile identity lookup", "players", {"filter": {"_id": "P-001"}, "limit": 1}),
            ("AP4 full immutable match", "matches", {"filter": {"_id": "DEMO-NEW-001"}, "limit": 1}),
            ("AP5 history cursor", "player_matches", {"filter": {"player_id": "P-001"}, "sort": {"ended_at": -1, "match_id": -1}, "limit": 5}),
            ("AP3 regional producer", "players", {"filter": {"season_id": "PRE", "region": "PH"}, "sort": {"rank_score": -1, "_id": 1}, "limit": 100}),
            ("AP3 hero producer", "player_heroes", {"filter": {"season_id": "PRE", "region": "PH", "hero": "Sidapa"}, "sort": {"score": -1, "player_id": 1}, "limit": 100}),
            ("AP3 cached board identity", "leaderboards", {"filter": {"_id": key}, "limit": 1}),
        ]
        for title, collection, command in plans:
            show("Actual explain: " + title, db.command("explain", {"find": collection, **command}, verbosity="executionStats"))
        show("AP2 indexes used by writes", {"match_gate": "matches._id_",
            "player_updates": "players._id_", "history_identity": "player_matches._id_",
            "hero_updates": "player_heroes._id_", "reward_entitlements": "rank_rewards._id_",
            "season_catalog": "seasons.one_active_season"})
        print("All access patterns and rejected-write checks passed.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
