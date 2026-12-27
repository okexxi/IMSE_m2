from urllib.parse import urlencode
from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from . import sql, mongo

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

@app.get("/")
def index(request: Request, restaurant: int = 1, city: str = "Vienna", msg: str = ""):
    s = store()
    return tpl.TemplateResponse(request, "index.html", dict(s.options(restaurant), rows=s.report(city),
        cols=COLS, restaurant=restaurant, city=city, msg=msg, source="MongoDB" if s is mongo else "MariaDB"))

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
    q = dict(restaurant=rid, city=f["city"])
    if not cart:
        return back("Choose a quantity for at least one item.", **q)
    try:
        oid = store().place_order(int(f["customer"]), rid, cart)
    except ValueError as e:
        return back(str(e), **q)
    return back(f"Order {oid} placed.", **q)
