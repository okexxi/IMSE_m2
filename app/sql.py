import random
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
import pymysql
from . import rules

@contextmanager
def db():
    con = pymysql.connect(host="mariadb", user="root", password="devpass", database="deliveryDB",
                          cursorclass=pymysql.cursors.DictCursor)
    try:
        with con.cursor() as c:
            yield c
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

TABLES = ["order_status_update","order_item","`order`","menu_item_category","category",
          "menu_item","restaurant","courier","customer","app_user"]

def create_schema(c):
    for stmt in Path("db/schema.sql").read_text().split(";"):
        if stmt.strip():
            c.execute(stmt)

def ins(c, table, *v):
    c.execute(f"INSERT INTO {table} VALUES ({','.join(['%s']*len(v))})", v)

def fill():
    cities = ["Vienna","Graz","Linz","Salzburg"]
    with db() as c:
        for t in TABLES:
            c.execute(f"DROP TABLE IF EXISTS {t}")
        create_schema(c)
        first = ["Anna","Lukas","Sofia","Mehmet","Elena","David","Mia","Jonas"]
        last = ["Huber","Gruber","Bauer","Wagner","Yilmaz","Steiner","Berger"]
        for u in range(1, 51):
            kind = "customer" if u <= 40 else "courier"
            ins(c, "app_user", u, random.choice(first), random.choice(last), f"user{u}@example.at", f"+43 660 {1000000+u}", kind)
        for u in range(1, 41):
            ref = random.randint(1, u-1) if u > 1 and random.random() < .3 else None
            ins(c, "customer", u, "customer", f"Hauptstrasse {u}", random.choice(cities), random.randint(0,300), ref)
        for u in range(41, 51):
            ins(c, "courier", u, "courier", random.choice(["BIKE","SCOOTER","CAR"]), True)
        cats = ["Pizza","Asian","Burger","Vegetarian","Dessert"]
        for i, n in enumerate(cats, 1):
            ins(c, "category", i, n, f"{n} dishes")
        menu, item = {}, 0
        for r in range(1, 13):
            ins(c, "restaurant", r, f"{random.choice(['Casa','Bistro','Kitchen','Corner'])} {r}",
                f"Ringstrasse {r}", cities[(r-1) % 4], random.choice(["Italian","Asian","American","Austrian"]))
            menu[r] = []
            for n in random.sample(["Margherita","Noodles","Cheeseburger","Veggie Bowl","Schnitzel","Tiramisu","Ramen","Salad"], 6):
                item += 1
                price = round(random.uniform(5, 16), 1)
                ins(c, "menu_item", item, r, n, price, True)
                ins(c, "menu_item_category", item, random.randint(1, 5))
                menu[r].append((item, price))
        flow = ["placed","confirmed","preparing","picked_up","delivered"]
        for o in range(1, 401):
            r = random.randint(1, 12)
            recent = o > 385
            t = datetime.now().replace(microsecond=0) - timedelta(minutes=random.randint(70, 180) if recent else random.randint(300, 86400))
            status = random.choice(flow) if recent else random.choice(["delivered"]*9 + ["cancelled"])
            steps = ["placed","cancelled"] if status == "cancelled" else flow[:flow.index(status)+1]
            courier = random.randint(41, 50) if status in ("picked_up","delivered") else None
            ins(c, "`order`", o, random.randint(1, 40), courier, r, status, t, random.choice([2,2.5,3.5]))
            for i, price in random.sample(menu[r], random.randint(1, 3)):
                ins(c, "order_item", o, i, random.randint(1, 3), price)
            for n, s in enumerate(steps, 1):
                ins(c, "order_status_update", o, n, s, t, None)
                t += timedelta(minutes=random.randint(3, 15))
        c.execute("UPDATE courier SET is_available = user_id NOT IN (SELECT courier_id FROM `order` WHERE status='picked_up' AND courier_id IS NOT NULL)")

def options(restaurant):
    with db() as c:
        def q(s, *a):
            c.execute(s, a)
            return list(c.fetchall())
        return dict(
            customers=q("SELECT c.user_id id, CONCAT(first_name,' ',last_name,' (',email,')') name FROM customer c JOIN app_user u ON u.user_id=c.user_id ORDER BY last_name"),
            restaurants=q("SELECT restaurant_id id, name, city FROM restaurant ORDER BY restaurant_id"),
            cities=[x["city"] for x in q("SELECT DISTINCT city FROM restaurant ORDER BY city")],
            menu=q("SELECT item_id id, name, price, is_available FROM menu_item WHERE restaurant_id=%s", restaurant))

def place_order(customer, restaurant, cart):
    with db() as c:  # one transaction, rollback on any exception
        c.execute("SELECT c.city = r.city same FROM customer c, restaurant r WHERE c.user_id=%s AND r.restaurant_id=%s", (customer, restaurant))
        fee = 2.0 if c.fetchone()["same"] else 3.5
        c.execute("INSERT INTO `order` (customer_id,restaurant_id,delivery_fee) VALUES (%s,%s,%s)", (customer, restaurant, fee))
        oid = c.lastrowid
        for item, qty in cart.items():
            c.execute("SELECT price FROM menu_item WHERE item_id=%s AND restaurant_id=%s AND is_available FOR UPDATE", (item, restaurant))
            row = c.fetchone()
            if not row:
                raise ValueError("A selected item is not available. No order was created.")
            ins(c, "order_item", oid, item, qty, row["price"])
        c.execute("INSERT INTO order_status_update (order_id,update_number,status,note) VALUES (%s,1,'placed','Order placed')", (oid,))
        return oid

def report(city):
    with db() as c:
        c.execute("""SELECT r.name restaurant, r.cuisine_type cuisine, COUNT(DISTINCT o.order_id) orders,
          COUNT(DISTINCT o.customer_id) customers, COUNT(DISTINCT oi.item_id) distinct_items_sold,
          SUM(oi.quantity) units_sold, SUM(oi.quantity*oi.unit_price) revenue,
          ROUND(SUM(oi.quantity*oi.unit_price)/COUNT(DISTINCT o.order_id),2) avg_order_value
          FROM restaurant r JOIN `order` o ON o.restaurant_id=r.restaurant_id
          JOIN order_item oi ON oi.order_id=o.order_id
          WHERE r.city=%s AND o.status<>'cancelled'
          GROUP BY r.restaurant_id, r.name, r.cuisine_type ORDER BY revenue DESC""", (city,))
        return list(c.fetchall())

def status_options(role, actor_id):
    with db() as c:
        c.execute("SELECT u.user_id id, CONCAT(first_name,' ',last_name) name FROM courier c JOIN app_user u ON u.user_id=c.user_id ORDER BY last_name")
        couriers = list(c.fetchall())
        where = ("o.restaurant_id=%s AND o.status IN ('placed','confirmed')" if role == "restaurant"
                 else "(o.status='preparing' OR (o.status='picked_up' AND o.courier_id=%s))")
        c.execute(f"""SELECT o.order_id id, o.status, r.name restaurant, CONCAT(u.first_name,' ',u.last_name) customer
            FROM `order` o JOIN restaurant r ON r.restaurant_id=o.restaurant_id
            JOIN app_user u ON u.user_id=o.customer_id WHERE {where} ORDER BY o.order_id""", (actor_id,))
        return couriers, list(c.fetchall())

def update_status(order_id, role, actor_id, new):
    with db() as c:  # one transaction
        c.execute("SELECT status, restaurant_id, courier_id FROM `order` WHERE order_id=%s FOR UPDATE", (order_id,))
        rules.check(c.fetchone(), role, actor_id, new)
        c.execute("SELECT COALESCE(MAX(update_number),0)+1 n FROM order_status_update WHERE order_id=%s", (order_id,))
        number = c.fetchone()["n"]
        c.execute("INSERT INTO order_status_update (order_id,update_number,status) VALUES (%s,%s,%s)", (order_id, number, new))
        c.execute("UPDATE `order` SET status=%s WHERE order_id=%s", (new, order_id))
        if role == "courier":
            c.execute("UPDATE `order` SET courier_id=%s WHERE order_id=%s", (actor_id, order_id))
            c.execute("UPDATE courier SET is_available=%s WHERE user_id=%s", (new == "delivered", actor_id))

def delivery_report(days):
    with db() as c:
        c.execute("""SELECT r.restaurant_id, r.name restaurant, COUNT(DISTINCT o.order_id) delivered_orders,
          ROUND(AVG(TIMESTAMPDIFF(MINUTE, o.order_time, u.update_time)), 1) avg_delivery_minutes,
          MAX(TIMESTAMPDIFF(MINUTE, o.order_time, u.update_time)) slowest_delivery_minutes
          FROM `order` o
          JOIN order_status_update u ON u.order_id=o.order_id AND u.status='delivered'
          JOIN restaurant r ON r.restaurant_id=o.restaurant_id
          WHERE o.order_time >= NOW() - INTERVAL %s DAY
          GROUP BY r.restaurant_id, r.name ORDER BY avg_delivery_minutes DESC, r.restaurant_id""", (days,))
        return list(c.fetchall())
