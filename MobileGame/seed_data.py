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

Source: the supplied CSCI 112 Mobile Game case; PyMongo documentation.
"""

from copy import deepcopy
from datetime import datetime, timedelta, timezone

from common import COLLECTIONS, HEROES, TIERS, connect, counts, parser, rank, require, show


def source_data():
    players = []
    for n in range(1, 19):
        region = "PH" if n <= 10 else "ID" if n <= 16 else "MY" if n == 17 else "SG"
        players.append({"_id": f"P-{n:03}", "name": "BagyoNiLolo" if n == 1 else "BagoPaLang" if n == 18 else f"MockPlayer{n:02}",
                        "region": region, **{k: v for k, v in rank(480 if n == 1 else 290 if n == 18 else 350 + n * 7 % 40).items() if k != "rank_score"},
                        "matches": []})
    scores = {p["_id"]: TIERS.index(p["tier"]) * 100 + p["rank_points"] for p in players}
    zone = timezone(timedelta(hours=8))
    for i in range(20):
        core = [2 + (i * 3 + j) % 16 for j in range(9)]
        roster = [1] + ([18] + core[:8] if i >= 18 else core)
        winner = "blue" if i % 2 == 0 else "red"
        ranked = i != 6
        ended = datetime(2022, 11, 1, 21, 0, tzinfo=zone) + timedelta(days=i) if i < 8 else datetime(2026, 9, 1, 21, 0, tzinfo=zone) + timedelta(days=i - 8)
        duration = 850 + i * 5
        rows = []
        for slot, n in enumerate(roster):
            k, d, a = (n + i) % 12, (n * 2 + i) % 9, (n + i * 3) % 20
            row = {"player_id": f"P-{n:03}", "team": "blue" if slot < 5 else "red",
                   "hero": HEROES[(slot + i) % 5], "gold": 9000 + n * 100 + i * 20,
                   "damage": 20000 + k * 3000}
            if i < 8:
                row["kda"] = f"{k}/{d}/{a}"
            else:
                row.update(kills=k, deaths=d, assists=a, items=["Kampilan", "Anting-Anting"])
            rows.append(row)
        match = {"match_id": f"M-{i + 1:03}", "ended": ended.isoformat(), "ranked": ranked,
                 "winner": winner, "players": rows}
        match["duration" if i < 8 else "duration_s"] = f"{duration // 60:02}:{duration % 60:02}" if i < 8 else duration
        for row in rows:
            delta = (18 if row["team"] == winner else -15) if ranked else 0
            entry = dict(deepcopy(match), points_change=delta)
            p = players[int(row["player_id"].split("-")[1]) - 1]
            p["matches"].append(entry)
            scores[p["_id"]] += delta
            # Deliberate retry corruption: the new player's winning match is
            # stored twice and its points counted twice in the existing model.
            if p["_id"] == "P-018" and i == 18:
                p["matches"].append(deepcopy(entry))
                scores[p["_id"]] += delta
    for p in players:
        state = rank(scores[p["_id"]])
        p.update(tier=state["tier"], rank_points=state["rank_points"])
    return players


def main():
    p = parser("Seed 18 legacy players with 20 shared ten-player matches")
    p.add_argument("--reset", action="store_true")
    args = p.parse_args()
    client, db = connect(args.uri)
    try:
        if any(counts(db).values()) and not args.reset:
            raise RuntimeError("Case data already exists; use --reset to deliberately restart this demonstration")
        if args.reset:
            for collection in COLLECTIONS:
                db[collection].drop()
        rows = source_data()
        db.legacy_players.insert_many(rows)
        require(len(rows[0]["matches"]) == 20, "Veteran has 20 matches")
        require(len(rows[-1]["matches"]) == 3, "New player has 3 entries, including one duplicate")
        show("Source collection counts", counts(db))
        show("Source population and embedded copies", {
            "regions": {region: sum(p["region"] == region for p in rows) for region in ["PH", "ID", "MY", "SG"]},
            "heroes": HEROES, "unique_matches": len({m["match_id"] for p in rows for m in p["matches"]}),
            "embedded_copies": sum(len(p["matches"]) for p in rows),
            "copies_per_player": {p["_id"]: len(p["matches"]) for p in rows}})
        show("Veteran BEFORE migration - complete legacy document", rows[0])
        show("New player BEFORE migration - complete legacy document", rows[-1])
    finally:
        client.close()


if __name__ == "__main__":
    main()
