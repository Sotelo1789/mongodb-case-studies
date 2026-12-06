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

File-specific References: https://www.mongodb.com/docs/manual/reference/operator/aggregation/merge/
and https://www.mongodb.com/docs/manual/data-modeling/best-practices/
"""

from pymongo import UpdateOne

from common import connect, counts, parser, require, show, verify_migration


def merge(collection, pipeline, target):
    # Consume the cursor so the aggregation, including its writes, completes.
    list(collection.aggregate(pipeline + [{"$merge": {
        "into": target, "on": "_id", "whenMatched": "replace", "whenNotMatched": "insert",
    }}]))


def summary_projection():
    return {"_id": 0, "order_id": "$_id", "placed_at": 1,
            "restaurant_id": 1, "restaurant": "$receipt.restaurant",
            "items": "$receipt.items", "total": "$receipt.total"}


def create_indexes(db):
    db.orders.create_index([("customer_id", 1), ("placed_at", -1), ("_id", -1)], name="customer_history")
    db.reviews.create_index([("order_id", 1)], unique=True, name="one_review_per_order")
    db.reviews.create_index([("restaurant_id", 1), ("stars", 1)], name="restaurant_ratings")
    db.promotions.create_index([("restaurant_id", 1), ("enabled", 1), ("starts_at", 1)], name="active_promotions")


def refresh_ratings(db):
    # Materialize before writing: never $merge a collection into itself and never
    # replace a restaurant's concurrently edited menu with an aggregate snapshot.
    rows = list(db.restaurants.aggregate([
        {"$lookup": {"from": "reviews", "let": {"restaurant": "$_id"}, "pipeline": [
            {"$match": {"$expr": {"$eq": ["$restaurant_id", "$$restaurant"]}}},
            {"$group": {"_id": None, "sum": {"$sum": "$stars"}, "count": {"$sum": 1}}},
        ], "as": "rating_rows"}},
        {"$set": {"rating_sum": {"$ifNull": [{"$arrayElemAt": ["$rating_rows.sum", 0]}, 0]},
                   "review_count": {"$ifNull": [{"$arrayElemAt": ["$rating_rows.count", 0]}, 0]},
                   "rating_computed_at": "$$NOW"}},
        {"$set": {"rating_average": {"$cond": [
            {"$gt": ["$review_count", 0]}, {"$divide": ["$rating_sum", "$review_count"]}, None]}}},
        {"$project": {"rating_sum": 1, "review_count": 1,
                      "rating_average": 1, "rating_computed_at": 1}},
    ]))
    if rows:
        db.restaurants.bulk_write([
            UpdateOne({"_id": row["_id"]}, {"$set": {
                key: value for key, value in row.items() if key != "_id"
            }}) for row in rows
        ])


def migrate(db):
    require(db.legacy_customers.count_documents({}) == 15, "Expected 15 source customers")
    require(db.legacy_restaurants.count_documents({}) == 5, "Expected 5 source restaurants")
    # This is an offline classroom migration. Keep source collections unchanged;
    # do not rerun after application writes, because replacement would discard them.
    if any(db[name].count_documents({}) for name in ["customers", "orders", "reviews", "restaurants"]):
        raise RuntimeError("Target collections must be empty. Reseed with --reset to repeat the entire demo.")
    merge(db.legacy_restaurants, [
        {"$set": {"schema_version": 1, "menu_revision": 1, "checkout_sequence": 0,
                  "menu": {"$map": {"input": {"$range": [0, {"$size": "$menu"}]}, "as": "i", "in": {
                      "$let": {"vars": {"item": {"$arrayElemAt": ["$menu", "$$i"]}}, "in": {
                          "$mergeObjects": ["$$item", {
                              "item_id": {"$concat": ["$_id", "-I", {"$toString": {"$add": ["$$i", 1]}}]},
                              "price": {"$toDecimal": "$$item.price"}, "retired": False,
                          }]
                      }}
                  }}}}},
    ], "restaurants")
    merge(db.legacy_customers, [
        {"$unwind": "$orders"},
        {"$lookup": {"from": "restaurants", "localField": "orders.restaurant_id",
                     "foreignField": "_id", "as": "restaurant_rows"}},
        {"$project": {
            "_id": "$orders.order_no", "customer_id": "$_id", "restaurant_id": "$orders.restaurant_id",
            "placed_at": {"$toDate": "$orders.placed"}, "status": "$orders.status", "schema_version": {"$literal": 1},
            "receipt": {"order_no": "$orders.order_no", "placed": "$orders.placed",
                        "restaurant": "$orders.restaurant", "restaurant_id": "$orders.restaurant_id",
                        "items": {"$map": {"input": "$orders.items", "as": "item", "in": {"$let": {
                            "vars": {"matches": {"$filter": {
                                "input": {"$ifNull": [{"$arrayElemAt": ["$restaurant_rows.menu", 0]}, []]},
                                "as": "menu_item", "cond": {"$eq": ["$$menu_item.name", "$$item.name"]},
                            }}}, "in": {"$mergeObjects": ["$$item", {
                                "price": {"$toDecimal": "$$item.price"},
                                "item_id": {"$cond": [{"$eq": [{"$size": "$$matches"}, 1]},
                                                      {"$arrayElemAt": ["$$matches.item_id", 0]}, None]},
                            }]}
                        }}}},
                        "delivery_fee": {"$toDecimal": "$orders.delivery_fee"},
                        "total": {"$toDecimal": "$orders.total"}, "payment": "$orders.payment",
                        "address": "$orders.address"},
        }},
    ], "orders")
    merge(db.legacy_customers, [
        {"$unwind": "$orders"}, {"$match": {"orders.stars": {"$exists": True}}},
        {"$project": {"_id": "$orders.order_no", "order_id": "$orders.order_no", "customer_id": "$_id",
                      "restaurant_id": "$orders.restaurant_id", "stars": "$orders.stars",
                      "comment": "$orders.review", "submitted_at": None,
                      "timestamp_note": {"$literal": "Legacy review submission time was not stored"}}},
    ], "reviews")
    create_indexes(db)
    merge(db.legacy_customers, [
        {"$lookup": {"from": "orders", "let": {"customer": "$_id"}, "pipeline": [
            {"$match": {"$expr": {"$eq": ["$customer_id", "$$customer"]}}},
            {"$sort": {"placed_at": -1, "_id": -1}}, {"$limit": 5},
            {"$project": summary_projection()},
        ], "as": "recent_orders"}},
        {"$unset": "orders"}, {"$set": {"schema_version": 1}},
    ], "customers")
    refresh_ratings(db)


def main():
    args = parser("Migrate legacy Food Delivery data with aggregation pipelines").parse_args()
    client, db = connect(args.uri)
    try:
        show("Collection counts BEFORE migration", counts(db))
        migrate(db)
        show("Collection counts AFTER migration", counts(db))
        show("Migration conservation checks", verify_migration(db))
        show("Heavy customer AFTER migration", db.customers.find_one({"_id": "C-000001"}))
        show("All created indexes", {name: list(db[name].list_indexes())
                                     for name in ["customers", "restaurants", "orders", "reviews", "promotions"]})
    finally:
        client.close()


if __name__ == "__main__":
    main()
