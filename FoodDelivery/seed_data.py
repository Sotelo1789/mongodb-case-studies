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

File-specific References: the supplied Food Delivery case and PyMongo docs,
https://www.mongodb.com/docs/languages/python/pymongo-driver/current/
"""

from datetime import datetime, timedelta, timezone

from common import COLLECTIONS, connect, counts, parser, show


def build_source():
    names = ["Mang Inasal - Tiendesitas", "Army Navy - Ortigas", "Jollibee - Chino Roces",
             "Cebu Meals", "Davao Milk Tea"]
    cities = ["Pasig", "Pasig", "Makati", "Cebu City", "Davao City"]
    menu_names = ["Chicken Meal", "Halo-Halo", "Milk Tea", "Rice", "Soup", "Fries", "Dessert"]
    restaurants = []
    for index in range(5):
        menu = [{"name": name, "price": float(99 + index * 10 + item * 15),
                 "sold_out": item == 5}
                for item, name in enumerate(menu_names[:5 + index % 3])]
        restaurants.append({"_id": f"R-{index + 1:04}", "name": names[index],
                            "city": cities[index], "menu": menu})
    customers = []
    base = datetime(2024, 11, 1, 12, 0, tzinfo=timezone(timedelta(hours=8)))
    for index in range(15):
        customer_id = f"C-{index + 1:06}"
        current_address = {"line1": f"Unit {index + 1}, Current Building",
                           "barangay": "Current Barangay", "city": cities[index % 5],
                           "lat": 14.55, "lng": 121.02}
        number = 25 if index < 2 else 1 + (index - 2) % 5
        orders = []
        for order_index in range(number):
            restaurant = restaurants[(index + order_index) % 5]
            item = restaurant["menu"][0]
            unit_price = item["price"] - 10
            quantity = 1 + order_index % 2
            placed_at = base + timedelta(days=order_index * 16, minutes=index)
            address = (f"{index + 1} Historical Street, Old Barangay, {restaurant['city']}"
                       if placed_at < datetime(2025, 3, 1, tzinfo=base.tzinfo) else
                       {"line1": f"{index + 1} Historical Street", "barangay": "Old Barangay",
                        "city": restaurant["city"], "lat": 14.5, "lng": 121.0})
            order = {"order_no": f"KN-{index + 1:03}-{order_index + 1:03}",
                     "placed": placed_at.isoformat(),
                     "restaurant": restaurant["name"], "restaurant_id": restaurant["_id"],
                     "items": [{"name": item["name"], "qty": quantity, "price": unit_price}],
                     "delivery_fee": 39.0, "total": unit_price * quantity + 39,
                     "payment": ["GCash", "COD", "Card"][order_index % 3],
                     "address": address,
                     "status": "placed" if order_index == number - 1 and index > 1 else "delivered"}
            if order_index % 3 == 0 and order["status"] == "delivered":
                order["stars"] = 1 + (index + order_index) % 5
                order["review"] = "Mock review: food arrived as ordered."
            orders.append(order)
        customers.append({"_id": customer_id, "name": f"Mock Customer {index + 1:02}",
                          "mobile": f"+63917000{index + 1:04}", "address": current_address,
                          "orders": orders})
    return customers, restaurants


def main():
    options = parser("Insert the REQUIRED LEGACY Food Delivery shapes")
    options.add_argument("--reset", action="store_true", help="Reset only this dedicated case's collections")
    args = options.parse_args()
    client, db = connect(args.uri)
    try:
        if any(counts(db).values()) and not args.reset:
            raise RuntimeError("Midterm data already exists. Use --reset only to deliberately restart this demo.")
        if args.reset:
            for name in COLLECTIONS:
                db[name].drop()
        customers, restaurants = build_source()
        db.legacy_customers.insert_many(customers)
        db.legacy_restaurants.insert_many(restaurants)
        show("Seed counts", counts(db))
        show("Source orders per customer", {row["_id"]: len(row["orders"]) for row in customers})
        show("Source menu sizes", {row["_id"]: len(row["menu"]) for row in restaurants})
        show("Heavy customer BEFORE migration (complete document)", customers[0])
    finally:
        client.close()


if __name__ == "__main__":
    main()
