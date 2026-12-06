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

File-specific Reference: https://www.mongodb.com/docs/manual/data-modeling/best-practices/
"""

from copy import deepcopy

from bson import Decimal128

from common import canonical, connect, money, parser, require, show
from queries import home, receipt, reorder


def main():
    args = parser("Prove old receipt prices/addresses survive current-data edits").parse_args()
    client, db = connect(args.uri)
    try:
        old_receipt = deepcopy(receipt(db, "KN-001-001"))
        show("Receipt BEFORE menu/profile changes", old_receipt)
        restaurant = db.restaurants.find_one({"_id": "R-0001"})
        show("Current menu BEFORE price change", restaurant)
        price = Decimal128(money(restaurant["menu"][0]["price"]) + 37)
        result = db.restaurants.update_one(
            {"_id": "R-0001", "menu.item_id": "R-0001-I1"},
            {"$set": {"menu.$.price": price}, "$inc": {"menu_revision": 1}},
        )
        require(result.modified_count == 1, "One restaurant menu price changed")
        show("Current menu AFTER price change", db.restaurants.find_one({"_id": "R-0001"}))
        show("Customer BEFORE address change", home(db, "C-000001"))
        new_address = {"line1": "99 New Home Road", "barangay": "New Barangay",
                       "city": "Quezon City", "lat": 14.65, "lng": 121.05}
        result = db.customers.update_one({"_id": "C-000001"}, {"$set": {"address": new_address}})
        require(result.modified_count == 1, "One customer profile address changed")
        show("Customer AFTER address change", home(db, "C-000001"))
        current_receipt = receipt(db, "KN-001-001")
        show("AP4 original receipt AFTER both changes", current_receipt)
        require(canonical(old_receipt) == canonical(current_receipt),
                "Every historical receipt field is unchanged")
        require(canonical(current_receipt["address"]) != canonical(new_address),
                "Historical receipt has its original delivery address")
        quote = reorder(db, "KN-001-001")
        show("Reorder AFTER menu edit uses today's price", quote)
        require(money(quote["items"][0]["price"]) == money(price), "Reorder uses the updated menu price")
        require(money(quote["items"][0]["price"]) != money(current_receipt["items"][0]["price"]),
                "Reorder and receipt correctly have different price semantics")
    finally:
        client.close()


if __name__ == "__main__":
    main()
