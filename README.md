# MongoDB case studies

Two database designs from my CSCI 112 midterm. Both use synthetic records and PyMongo. Each case includes seeding, migration, queries and a state capture so you can follow a write through the system.

| Case | Design question | Entry points |
|---|---|---|
| Food delivery | How can checkout validate a quoted revision and record an order consistently? | [Checkout](FoodDelivery/checkout.py) · [Receipt checks](FoodDelivery/verify_receipts.py) |
| Mobile game | How should a retried match submission affect scores and season leaderboards? | [Match recording](MobileGame/record_match.py) · [Leaderboards](MobileGame/leaderboards.py) |

## Run a walkthrough

Use a local MongoDB replica set with transactions enabled. The default URI is `mongodb://127.0.0.1:27017/?replicaSet=rs0`. Set `MONGODB_URI` for a different replica set. From either project folder, install `python -m pip install -r requirements.txt` and run `python run_demo.py`. Begin with an empty demo database. The script creates an `evidence/` folder with the results.

The two cases use separate databases, `portfolio_fooddelivery` and `portfolio_mobilegame`. Original coursework declarations accompany the source.
