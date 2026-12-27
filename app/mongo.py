from datetime import datetime
from bson.decimal128 import Decimal128
from pymongo import MongoClient, ReturnDocument
from . import sql

client = MongoClient("mongodb://mongo:27017/?replicaSet=rs0")
db = client.delivery
ACTIVE = ["placed","confirmed","preparing","picked_up","delivered"]

def migrated():
    return db.meta.find_one({"_id": "migrated"}) is not None

def dec(row):
    return {k: Decimal128(v) if type(v).__name__ == "Decimal" else v for k, v in row.items()}

def migrate():
    with sql.db() as c:
        def rows(t):
            c.execute(f"SELECT * FROM {t}")
            return [dec(r) for r in c.fetchall()]
        data = {t: rows(t) for t in sql.TABLES}
    client.drop_database("delivery")
    cust = {r["user_id"]: r for r in data["customer"]}
    cour = {r["user_id"]: r for r in data["courier"]}
    users = {}
    for u in data["app_user"]:
        uid = u.pop("user_id")
        d = users[uid] = {"_id": uid, **u}
        sub = cust.get(uid) or cour.get(uid)
        d[u["user_type"]] = {k: v for k, v in sub.items() if k not in ("user_id","user_type")}
    rests = {r["restaurant_id"]: {"_id": r.pop("restaurant_id"), **r, "menu": []} for r in data["restaurant"]}
    items = {}
    for m in data["menu_item"]:
        items[m["item_id"]] = m
        m["category_ids"] = [x["category_id"] for x in data["menu_item_category"] if x["item_id"] == m["item_id"]]
        rests[m.pop("restaurant_id")]["menu"].append(m)
    orders = {}
    for o in data["`order`"]:
        oid, uid, r = o.pop("order_id"), o.pop("customer_id"), rests[o.pop("restaurant_id")]
        u = users[uid]
        orders[oid] = {"_id": oid, **o,
            "customer": {"id": uid, "name": f"{u['first_name']} {u['last_name']}"},
            "restaurant": {"id": r["_id"], "name": r["name"], "city": r["city"], "cuisine": r["cuisine_type"]},
            "items": [], "status_updates": []}
    for i in data["order_item"]:
        orders[i.pop("order_id")]["items"].append({**i, "name": items[i["item_id"]]["name"]})
    for s in sorted(data["order_status_update"], key=lambda s: s["update_number"]):
        orders[s.pop("order_id")]["status_updates"].append(s)
    db.users.insert_many(list(users.values()))
    db.restaurants.insert_many(list(rests.values()))
    db.categories.insert_many([{"_id": x.pop("category_id"), **x} for x in data["category"]])
    db.orders.insert_many(list(orders.values()))
    db.users.create_index("email", unique=True)
    db.orders.create_index([("restaurant.city", 1), ("status", 1)])
    db.counters.insert_one({"_id": "orders", "seq": max(orders)})
    db.meta.insert_one({"_id": "migrated"})

def options(restaurant):
    r = db.restaurants.find_one({"_id": restaurant}) or {"menu": []}
    return dict(
        customers=[{"id": u["_id"], "name": f"{u['first_name']} {u['last_name']} ({u['email']})"}
                   for u in db.users.find({"user_type": "customer"}).sort("last_name")],
        restaurants=[{"id": x["_id"], **x} for x in db.restaurants.find({}, {"name": 1, "city": 1}).sort("_id")],
        cities=sorted(db.restaurants.distinct("city")),
        menu=[{"id": m["item_id"], **m} for m in r["menu"]])

def place_order(customer, restaurant, cart):
    def txn(s):
        u = db.users.find_one({"_id": customer, "user_type": "customer"}, session=s)
        r = db.restaurants.find_one({"_id": restaurant}, session=s)
        menu = {m["item_id"]: m for m in r["menu"] if m["is_available"]}
        if any(i not in menu for i in cart):
            raise ValueError("A selected item is not available. No order was created.")
        oid = db.counters.find_one_and_update({"_id": "orders"}, {"$inc": {"seq": 1}},
              return_document=ReturnDocument.AFTER, session=s)["seq"]
        now = datetime.now().replace(microsecond=0)
        db.orders.insert_one({"_id": oid, "status": "placed", "order_time": now, "courier_id": None,
            "delivery_fee": Decimal128("2.00" if u["customer"]["city"] == r["city"] else "3.50"),
            "customer": {"id": customer, "name": f"{u['first_name']} {u['last_name']}"},
            "restaurant": {"id": restaurant, "name": r["name"], "city": r["city"], "cuisine": r["cuisine_type"]},
            "items": [{"item_id": i, "name": menu[i]["name"], "quantity": q, "unit_price": menu[i]["price"]} for i, q in cart.items()],
            "status_updates": [{"update_number": 1, "status": "placed", "update_time": now, "note": "Order placed"}]}, session=s)
        return oid
    with client.start_session() as s:
        return s.with_transaction(txn)

def report(city):
    line = {"$multiply": ["$items.quantity", "$items.unit_price"]}
    return list(db.orders.aggregate([
        {"$match": {"restaurant.city": city, "status": {"$in": ACTIVE}}},
        {"$unwind": "$items"},
        {"$group": {"_id": "$restaurant.id", "restaurant": {"$first": "$restaurant.name"},
            "cuisine": {"$first": "$restaurant.cuisine"}, "o": {"$addToSet": "$_id"},
            "c": {"$addToSet": "$customer.id"}, "i": {"$addToSet": "$items.item_id"},
            "units_sold": {"$sum": "$items.quantity"}, "revenue": {"$sum": line}}},
        {"$sort": {"revenue": -1}},
        {"$project": {"_id": 0, "restaurant": 1, "cuisine": 1, "orders": {"$size": "$o"},
            "customers": {"$size": "$c"}, "distinct_items_sold": {"$size": "$i"}, "units_sold": 1,
            "revenue": 1, "avg_order_value": {"$round": [{"$divide": ["$revenue", {"$size": "$o"}]}, 2]}}}]))
