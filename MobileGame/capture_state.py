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

Reference: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/
"""

from datetime import datetime, timezone
from pathlib import Path

from bson import json_util

from common import COLLECTIONS, connect, counts, parser


def main():
    args = parser("Capture actual final VM state for the appendix").parse_args()
    client, db = connect(args.uri)
    try:
        state = {"captured_at_utc": datetime.now(timezone.utc), "database": db.name,
                 "server_version": client.server_info()["version"], "replica_set": client.admin.command("hello").get("setName"),
                 "counts": counts(db), "samples": {
                     "players": [db.players.find_one({"_id": "P-018"})],
                     "matches": [db.matches.find_one({"_id": "M-001"})],
                     "player_matches": [db.player_matches.find_one({"_id": "P-018|M-019"})],
                     "player_heroes": [db.player_heroes.find_one({"player_id": "P-001", "hero": "Sidapa"})],
                     "leaderboards": [db.leaderboards.find_one({"_id": "PRE|PH|Sidapa"})],
                     "seasons": [db.seasons.find_one({"_id": "PRE"})],
                     "rank_rewards": [db.rank_rewards.find_one({"player_id": "P-018"})],
                     "season_results": [],
                 }, "indexes": {name: list(db[name].list_indexes()) for name in COLLECTIONS if name != "legacy_players"}}
        folder = Path(__file__).resolve().parent / "evidence"
        folder.mkdir(exist_ok=True)
        (folder / "04-final-state.json").write_text(json_util.dumps(state, indent=2, ensure_ascii=False))
        print("Actual final-state evidence captured.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
