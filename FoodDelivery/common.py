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
"""

import argparse
import os
from decimal import Decimal

from bson import Decimal128, json_util
from pymongo import MongoClient
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern


DATABASE_NAME = "portfolio_fooddelivery"
COLLECTIONS = (
    "legacy_customers", "legacy_restaurants", "customers", "restaurants",
    "orders", "reviews", "promotions",
)


def parser(description):
    result = argparse.ArgumentParser(description=description)
    result.add_argument(
        "--uri", default=os.environ.get("MONGODB_URI", "mongodb://127.0.0.1:27017/?replicaSet=rs0"),
        help="MongoDB URI; prefer MONGODB_URI for credentials, if any",
    )
    return result


def connect(uri):
    client = MongoClient(uri, serverSelectionTimeoutMS=5000, tz_aware=True)
    client.admin.command("ping")
    database = client.get_database(
        DATABASE_NAME, write_concern=WriteConcern(w="majority", j=True),
        read_concern=ReadConcern("majority"),
    )
    return client, database


def show(title, value):
    print("\n" + title)
    print(json_util.dumps(value, indent=2, ensure_ascii=False))


def money(value):
    if isinstance(value, Decimal128):
        return value.to_decimal()
    return Decimal(str(value))


def counts(database):
    return {name: database[name].count_documents({}) for name in COLLECTIONS}


def canonical(value):
    """Normalize exact Decimal128 versus source-number representations for comparison."""
    if isinstance(value, dict):
        return {key: canonical(item) for key, item in sorted(value.items())}
    if isinstance(value, list):
        return [canonical(item) for item in value]
    if isinstance(value, (Decimal128, Decimal, float, int)) and not isinstance(value, bool):
        return str(money(value).normalize())
    return value


def require(condition, message):
    if not condition:
        raise AssertionError(message)
    print("PASS:", message)


def source_orders(database):
    return [
        (customer["_id"], order)
        for customer in database.legacy_customers.find({})
        for order in customer["orders"]
    ]


def verify_migration(database):
    original = source_orders(database)
    old_ids = [order["order_no"] for _, order in original]
    require(len(set(old_ids)) == len(old_ids), "Source order IDs are unique")
    require(
        database.customers.count_documents({}) == database.legacy_customers.count_documents({}),
        "Customer count is conserved",
    )
    require(database.orders.count_documents({}) == len(original), "Order count is conserved")
    old_total = sum((money(order["total"]) for _, order in original), Decimal(0))
    new_total = sum((money(order["receipt"]["total"]) for order in database.orders.find({})), Decimal(0))
    require(old_total == new_total, "Sum of historical order totals is conserved")
    reviewed = 0
    for customer_id, old in original:
        new = database.orders.find_one({"_id": old["order_no"]})
        require(new is not None and new["customer_id"] == customer_id,
                "Order identity/owner preserved: " + old["order_no"])
        restored = dict(new["receipt"])
        restored["items"] = [
            {key: value for key, value in item.items() if key != "item_id"}
            for item in restored["items"]
        ]
        restored["status"] = new["status"]
        review = database.reviews.find_one({"order_id": old["order_no"]})
        if "stars" in old:
            reviewed += 1
            require(review is not None, "Review retained: " + old["order_no"])
            restored["stars"] = review["stars"]
            if "review" in old:
                restored["review"] = review["comment"]
        require(canonical(restored) == canonical(old),
                "All historical order facts preserved: " + old["order_no"])
    require(database.reviews.count_documents({}) == reviewed, "Review count is conserved")
    return {"customers_before": database.legacy_customers.count_documents({}),
            "customers_after": database.customers.count_documents({}),
            "orders_before": len(original), "orders_after": database.orders.count_documents({}),
            "total_before_php": str(old_total), "total_after_php": str(new_total),
            "reviews": reviewed}


def deployment(client):
    hello = client.admin.command("hello")
    return {"mongodb_version": client.server_info()["version"],
            "replica_set": hello.get("setName"),
            "router": hello.get("msg") == "isdbgrid",
            "transactions_supported": bool(hello.get("setName") or hello.get("msg") == "isdbgrid")}
