from urllib.parse import urlencode
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from . import sql, mongo, rules

app = FastAPI()
tpl = Jinja2Templates("app/templates")
COLS = ["restaurant","cuisine","orders","customers","distinct_items_sold","units_sold","revenue","avg_order_value"]

@app.on_event("startup")
def start():
    if not mongo.migrated():
        with sql.db() as c:
            sql.create_schema(c)

def store():
    return mongo if mongo.migrated() else sql

VIEWS = ["customer", "restaurant", "courier", "analytics"]

@app.get("/")
def index(request: Request, view: str = "customer", restaurant: int = 1, customer: int = 0,
          courier: int = 0, city: str = "Vienna", msg: str = "", days: int = 30):
    s = store()
    view = view if view in VIEWS else "customer"
    role = "courier" if view == "courier" else "restaurant"
    couriers, open_orders = s.status_options(role, courier if view == "courier" else restaurant)
    if view == "courier" and not courier and couriers:
        courier = couriers[0]["id"]
        couriers, open_orders = s.status_options(role, courier)
    for o in open_orders:
        o["choices"] = rules.choices(o["status"], role)
    return tpl.TemplateResponse(request, "index.html", dict(s.options(restaurant), rows=s.report(city),
        days=max(1, min(days, 3650)), delivery=s.delivery_report(max(1, min(days, 3650))),
        cols=COLS, views=VIEWS, view=view, restaurant=restaurant, customer=customer, courier=courier,
        couriers=couriers, open_orders=open_orders, city=city, msg=msg,
        source="MongoDB" if s is mongo else "MariaDB"))

def back(msg, **q):
    return RedirectResponse(str(app.url_path_for("index")) + "?" + urlencode({"msg": msg, **q}), 303)

@app.post("/import")
def do_import():
    sql.fill()
    mongo.client.drop_database("delivery")
    return back("Random data imported into MariaDB.")

@app.post("/migrate")
def do_migrate():
    if mongo.migrated():
        return back("Already migrated. Import data first to start again.")
    mongo.migrate()
    return back("Migration finished. The app now uses MongoDB only.")

@app.post("/order")
async def order(request: Request):
    f = await request.form()
    rid = int(f["restaurant"])
    cart = {int(k[4:]): int(v) for k, v in f.items() if k.startswith("qty_") and v and int(v) > 0}
    q = dict(view="customer", restaurant=rid, customer=f["customer"])
    if not cart:
        return back("Choose a quantity for at least one item.", **q)
    try:
        oid = store().place_order(int(f["customer"]), rid, cart)
    except ValueError as e:
        return back(str(e), **q)
    return back(f"Order {oid} placed.", **q)

@app.post("/status")
async def status(request: Request):
    f = await request.form()
    role, actor_id = f["actor"].split("-")
    oid = int(f["order"])
    q = {"view": role, role: actor_id}
    try:
        store().update_status(oid, role, int(actor_id), f["status"])
    except ValueError as e:
        return back(str(e), **q)
    return back(f"Order {oid} is now {f['status']}. Customer notified.", **q)
