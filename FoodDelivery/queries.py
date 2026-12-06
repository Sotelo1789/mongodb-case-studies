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

File-specific References: https://www.mongodb.com/docs/manual/core/indexes/index-types/index-compound/
and https://www.mongodb.com/docs/manual/data-modeling/best-practices/
"""

from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from common import canonical, connect, counts, parser, require, show
from migrate_data import refresh_ratings


def home(db, customer_id):
    return db.customers.find_one({"_id": customer_id},
                                 {"name": 1, "address": 1, "recent_orders": 1})


def menu(db, restaurant_id):
    row = db.restaurants.find_one({"_id": restaurant_id})
    if row is None:
        raise ValueError("Restaurant not found")
    # Never publish a rating older than AP2's 15-minute limit.
    age = (datetime.now(timezone.utc) - row["rating_computed_at"]).total_seconds()
    if age > 900:
        refresh_ratings(db)
        row = db.restaurants.find_one({"_id": restaurant_id})
    return row


def receipt(db, order_id):
    row = db.orders.find_one({"_id": order_id})
    if row is None:
        raise ValueError("Order not found")
    return row["receipt"]


def history(db, customer_id, cursor=None):
    condition = {"customer_id": customer_id}
    if cursor:
        condition["$or"] = [
            {"placed_at": {"$lt": cursor["placed_at"]}},
            {"placed_at": cursor["placed_at"], "_id": {"$lt": cursor["_id"]}},
        ]
    return list(db.orders.find(condition).sort([("placed_at", -1), ("_id", -1)])
                .hint("customer_history").limit(20))


def reorder(db, order_id):
    original = db.orders.find_one({"_id": order_id})
    current = menu(db, original["restaurant_id"])
    available = {item["item_id"]: item for item in current["menu"]}
    lines = []
    for old in original["receipt"]["items"]:
        item = available.get(old.get("item_id"))
        if item is None or item.get("retired"):
            lines.append({"original_name": old["name"], "qty": old["qty"], "flag": "no_longer_offered"})
        elif item["sold_out"]:
            lines.append({"item_id": item["item_id"], "name": item["name"],
                          "qty": old["qty"], "price": item["price"], "flag": "sold_out"})
        else:
            lines.append({"item_id": item["item_id"], "name": item["name"],
                          "qty": old["qty"], "price": item["price"], "flag": "available"})
    return {"restaurant_id": current["_id"], "menu_revision": current["menu_revision"],
            "items": lines, "needs_checkout_validation": True}


def submit_review(db, order_id, customer_id, stars, comment):
    if type(stars) is not int or not 1 <= stars <= 5:
        raise ValueError("Stars must be an integer from 1 to 5")
    if not isinstance(comment, str) or len(comment) > 1000:
        raise ValueError("Comment must be text of at most 1000 characters")
    order = db.orders.find_one({"_id": order_id, "customer_id": customer_id,
                               "status": "delivered"})
    if order is None:
        raise ValueError("Only the customer who owns a delivered order can review it")
    # Assumption: delivered is terminal; orders are not deleted. Therefore this
    # standalone insert can safely validate delivered status before writing.
    document = {"_id": order_id, "order_id": order_id, "customer_id": customer_id,
                "restaurant_id": order["restaurant_id"], "stars": stars,
                "comment": comment, "submitted_at": datetime.now(timezone.utc)}
    try:
        db.reviews.insert_one(document)
        return {"created": True, "review": document}
    except DuplicateKeyError:
        existing = db.reviews.find_one({"order_id": order_id})
        same = existing and all(existing.get(key) == document[key]
                                for key in ["customer_id", "stars", "comment"])
        if not same:
            raise ValueError("Order already has a different review")
        return {"created": False, "review": existing}


def read_explain(db, collection, condition, index, sort=None, limit=1):
    cursor = db[collection].find(condition).hint(index)
    if sort:
        cursor = cursor.sort(sort)
    show(f"Actual explain: {collection}, index {index}", cursor.limit(limit).explain())


def main():
    args = parser("Run AP1, AP2, AP4, AP5, AP6 and current-menu reorder queries").parse_args()
    client, db = connect(args.uri)
    try:
        require(db.customers.count_documents({}) == 15, "Migration has produced 15 customers")
        show("AP1 heavy-customer home screen", home(db, "C-000001"))
        read_explain(db, "customers", {"_id": "C-000001"}, "_id_")
        show("AP2 current menu and computed rating", menu(db, "R-0001"))
        read_explain(db, "restaurants", {"_id": "R-0001"}, "_id_")
        show("AP4 historical receipt", receipt(db, "KN-001-001"))
        read_explain(db, "orders", {"_id": "KN-001-001"}, "_id_")
        show("Current-menu reorder (never reuse a historical price)", reorder(db, "KN-001-001"))
        customer_id = "C-000001"
        seen = []
        cursor = None
        page_number = 0
        while True:
            rows = history(db, customer_id, cursor)
            if not rows:
                break
            page_number += 1
            seen.extend(row["_id"] for row in rows)
            show(f"AP6 heavy customer page {page_number} ({len(rows)} orders)", rows)
            cursor = {"placed_at": rows[-1]["placed_at"], "_id": rows[-1]["_id"]}
        require(len(seen) == len(set(seen)) == 25, "History covers all 25 orders exactly once")
        require(seen[-1] == "KN-001-001", "Oldest history page includes the customer's first order")
        read_explain(db, "orders", {"customer_id": customer_id}, "customer_history",
                     [("placed_at", -1), ("_id", -1)], 20)
        oldest_condition = {"customer_id": customer_id, "$or": [
            {"placed_at": {"$lt": db.orders.find_one({"_id": seen[19]})["placed_at"]}},
            {"placed_at": db.orders.find_one({"_id": seen[19]})["placed_at"], "_id": {"$lt": seen[19]}},
        ]}
        read_explain(db, "orders", oldest_condition, "customer_history",
                     [("placed_at", -1), ("_id", -1)], 20)
        show("AP5 BEFORE review insertion", {"review": db.reviews.find_one({"order_id": "KN-001-002"}),
                                               "restaurant": db.restaurants.find_one({"_id": "R-0002"})})
        result = submit_review(db, "KN-001-002", customer_id, 5, "New demonstration review")
        show("AP5 acknowledged durable write", result)
        show("AP5 AFTER insertion, before rating job", db.reviews.find_one({"order_id": "KN-001-002"}))
        retry = submit_review(db, "KN-001-002", customer_id, 5, "New demonstration review")
        require(not retry["created"], "A review retry does not create a second review")
        require(db.reviews.count_documents({"order_id": "KN-001-002"}) == 1, "Exactly one review for the order")
        refresh_ratings(db)
        show("AP5 AFTER computed-rating refresh", db.restaurants.find_one({"_id": "R-0002"}))
        show("Final counts for this stage", counts(db))
    finally:
        client.close()


if __name__ == "__main__":
    main()
