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

File-specific References: https://www.mongodb.com/docs/languages/python/pymongo-driver/current/crud/transactions/
and https://www.mongodb.com/docs/manual/core/transactions/
"""

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal

from bson import Decimal128
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

from common import canonical, connect, deployment, money, parser, require, show
from queries import home


def place_order(client, db, order_id, customer_id, restaurant_id, quoted_revision, items, payment):
    """Validate current-menu checkout, persist its receipt and update AP1 atomically."""
    if not deployment(client)["transactions_supported"]:
        raise RuntimeError("Checkout requires a replica set or sharded cluster; standalone is unsupported.")
    if not isinstance(order_id, str) or not order_id or len(order_id) > 100:
        raise ValueError("A stable order ID of 1–100 characters is required")
    if payment not in {"Card", "GCash", "COD"}:
        raise ValueError("Unsupported payment method")
    if not items or len(items) > 200:
        raise ValueError("Provide 1–200 distinct menu items")
    if len({line["item_id"] for line in items}) != len(items):
        raise ValueError("Combine duplicate item IDs before checkout")
    for line in items:
        if type(line.get("qty")) is not int or not 1 <= line["qty"] <= 99:
            raise ValueError("Each quantity must be an integer from 1 to 99")
    request = {"customer_id": customer_id, "restaurant_id": restaurant_id,
               "quoted_revision": quoted_revision, "items": sorted(items, key=lambda line: line["item_id"]),
               "payment": payment}
    fingerprint = hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()
    placed_at = datetime.now(timezone.utc)

    def matching_existing(order):
        if order.get("request_fingerprint") != fingerprint:
            raise ValueError("The order ID was already used for a different request")
        return {"created": False, "order": order}

    def transaction(session):
        existing = db.orders.find_one({"_id": order_id}, session=session)
        if existing:
            return matching_existing(existing)
        customer = db.customers.find_one({"_id": customer_id}, session=session)
        if customer is None:
            raise ValueError("Customer not found")
        # Both checkout and menu editing write this document. A read-only menu
        # snapshot would not guarantee a write conflict with a concurrent edit.
        restaurant = db.restaurants.find_one_and_update(
            {"_id": restaurant_id, "menu_revision": quoted_revision},
            {"$inc": {"checkout_sequence": 1}},
            return_document=ReturnDocument.AFTER, session=session,
        )
        if restaurant is None:
            raise ValueError("Menu changed or restaurant missing; obtain a new quote")
        current_menu = {row["item_id"]: row for row in restaurant["menu"]}
        checkout_items = []
        for line in items:
            row = current_menu.get(line["item_id"])
            if row is None or row.get("retired") or row["sold_out"]:
                raise ValueError("An item is no longer offered or is sold out")
            checkout_items.append({"item_id": row["item_id"], "name": row["name"],
                                   "qty": line["qty"], "price": row["price"]})
        # The case does not specify a delivery-fee algorithm. This fixture uses
        # a server-set PHP 39 flat fee, never an untrusted client total/price.
        fee = Decimal("39.00")
        total = fee + sum((money(row["price"]) * row["qty"] for row in checkout_items), Decimal(0))
        receipt = {"order_no": order_id, "placed": placed_at.isoformat(),
                   "restaurant": restaurant["name"], "restaurant_id": restaurant_id,
                   "items": checkout_items, "delivery_fee": Decimal128(fee),
                   "total": Decimal128(total.quantize(Decimal("0.01"))),
                   "payment": payment, "address": customer["address"]}
        order = {"_id": order_id, "customer_id": customer_id, "restaurant_id": restaurant_id,
                 "placed_at": placed_at, "status": "placed", "schema_version": 1,
                 "receipt": receipt, "request_fingerprint": fingerprint}
        db.orders.insert_one(order, session=session)
        summary = {"order_id": order_id, "placed_at": placed_at, "restaurant_id": restaurant_id,
                   "restaurant": restaurant["name"], "items": checkout_items, "total": receipt["total"]}
        result = db.customers.update_one({"_id": customer_id}, {"$push": {"recent_orders": {
            "$each": [summary], "$sort": {"placed_at": -1, "order_id": -1}, "$slice": 5,
        }}}, session=session)
        if result.matched_count != 1:
            raise ValueError("Customer disappeared during checkout")
        return {"created": True, "order": order}

    try:
        with client.start_session() as session:
            return session.with_transaction(transaction, read_concern=ReadConcern("snapshot"),
                                            write_concern=WriteConcern(w="majority", j=True))
    except DuplicateKeyError:
        # A simultaneous retry may win the unique order-ID insertion. Its
        # committed order, rather than a new insert, is the idempotent result.
        existing = db.orders.find_one({"_id": order_id})
        if existing is None:
            raise
        return matching_existing(existing)


def main():
    args = parser("Demonstrate AP3 current-menu checkout on a replica set").parse_args()
    client, db = connect(args.uri)
    try:
        show("Actual deployment", deployment(client))
        if not deployment(client)["transactions_supported"]:
            raise RuntimeError("Start the isolated replica-set server and rerun with its URI.")
        order_id = "DEMO-NEW-001"
        require(db.orders.find_one({"_id": order_id}) is None,
                "Checkout demo starts before its new order exists")
        restaurant = db.restaurants.find_one({"_id": "R-0001"})
        show("AP3 BEFORE checkout", {"restaurant": restaurant, "home": home(db, "C-000001"),
                                    "order": db.orders.find_one({"_id": order_id})})
        revision = restaurant["menu_revision"]
        lines = [{"item_id": "R-0001-I1", "qty": 2}]
        before_count = db.orders.count_documents({})
        result = place_order(client, db, order_id, "C-000001", "R-0001", revision, lines, "GCash")
        show("AP3 acknowledged checkout", result)
        show("AP3 AFTER checkout", {"restaurant": db.restaurants.find_one({"_id": "R-0001"}),
                                   "home": home(db, "C-000001"),
                                   "order": db.orders.find_one({"_id": order_id})})
        require(result["created"], "Checkout created one full order")
        require(db.orders.count_documents({}) == before_count + 1, "Exactly one new order was inserted")
        require(home(db, "C-000001")["recent_orders"][0]["order_id"] == order_id,
                "AP1 includes the just-placed order immediately")
        require(len(home(db, "C-000001")["recent_orders"]) == 5, "AP1 subset remains bounded to five")
        require(money(result["order"]["receipt"]["items"][0]["price"]) == money(restaurant["menu"][0]["price"]),
                "Charged unit price matches the validated current menu")
        retry = place_order(client, db, order_id, "C-000001", "R-0001", revision, lines, "GCash")
        show("AP3 retry result", retry)
        require(not retry["created"] and db.orders.count_documents({}) == before_count + 1,
                "Retry returns the same order without duplicating it")
        before_failed = {"restaurant": db.restaurants.find_one({"_id": "R-0001"}),
                         "customer": db.customers.find_one({"_id": "C-000001"}),
                         "order_count": db.orders.count_documents({})}
        show("AP3 BEFORE deliberately stale quote", before_failed)
        try:
            place_order(client, db, "DEMO-REJECTED-001", "C-000001", "R-0001", revision - 1, lines, "GCash")
        except ValueError as error:
            show("Expected stale-quote rejection", {"error": str(error)})
        else:
            raise AssertionError("Stale quote should be rejected")
        after_failed = {"restaurant": db.restaurants.find_one({"_id": "R-0001"}),
                        "customer": db.customers.find_one({"_id": "C-000001"}),
                        "order_count": db.orders.count_documents({})}
        show("AP3 AFTER rejected quote", after_failed)
        require(canonical(before_failed) == canonical(after_failed), "Rejected checkout leaves no partial writes")
        # A deliberately unavailable item is rejected AFTER the transactional
        # gate write, demonstrating that its checkout_sequence increment rolls back.
        restaurant_two = db.restaurants.find_one({"_id": "R-0002"})
        sold_out = next(row for row in restaurant_two["menu"] if row["sold_out"])
        show("AP3 BEFORE sold-out attempt", restaurant_two)
        try:
            place_order(client, db, "DEMO-REJECTED-002", "C-000001", "R-0002",
                        restaurant_two["menu_revision"], [{"item_id": sold_out["item_id"], "qty": 1}], "COD")
        except ValueError as error:
            show("Expected sold-out rejection", {"error": str(error)})
        else:
            raise AssertionError("Sold-out checkout should be rejected")
        restaurant_after = db.restaurants.find_one({"_id": "R-0002"})
        show("AP3 AFTER sold-out attempt", restaurant_after)
        require(canonical(restaurant_two) == canonical(restaurant_after),
                "Aborted sold-out checkout rolls back the restaurant gate write")
        require(db.orders.find_one({"_id": "DEMO-REJECTED-002"}) is None,
                "Sold-out attempt creates no order")
    finally:
        client.close()


if __name__ == "__main__":
    main()
