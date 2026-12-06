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

References: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/

Capture actual final documents and indexes for the appendix.
"""

from datetime import datetime, timezone
from pathlib import Path

from bson import json_util

from common import connect, counts, deployment, parser


def main():
    args = parser("Capture the actual final VM state for the PDF appendix").parse_args()
    client, db = connect(args.uri)
    try:
        state = {
            "captured_at_utc": datetime.now(timezone.utc), "deployment": deployment(client),
            "database": db.name, "counts": counts(db), "samples": {
                "customers": [db.customers.find_one({"_id": "C-000001"})],
                "restaurants": [db.restaurants.find_one({"_id": "R-0001"})],
                "orders": [db.orders.find_one({"_id": name})
                           for name in ["KN-001-001", "KN-001-012", "DEMO-NEW-001"]],
                "reviews": [db.reviews.find_one({"_id": "KN-001-002"})],
                "promotions": [],
            },
            "indexes": {name: list(db[name].list_indexes())
                        for name in ["customers", "restaurants", "orders", "reviews", "promotions"]},
        }
        folder = Path(__file__).resolve().parent / "evidence"
        folder.mkdir(exist_ok=True)
        (folder / "06-final-state.json").write_text(json_util.dumps(state, indent=2, ensure_ascii=False))
        print("Actual final-state evidence captured.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
