# Allowed status changes: current status -> {new status: who may set it}
NEXT = {
    "placed":    {"confirmed": "restaurant", "cancelled": "restaurant"},
    "confirmed": {"preparing": "restaurant", "cancelled": "restaurant"},
    "preparing": {"picked_up": "courier"},
    "picked_up": {"delivered": "courier"},
}

def choices(status, role):
    return [new for new, who in NEXT.get(status, {}).items() if who == role]

def check(order, role, actor_id, new):
    if not order or new not in choices(order["status"], role):
        raise ValueError("That status change is not allowed.")
    if role == "restaurant" and order["restaurant_id"] != actor_id:
        raise ValueError("This order belongs to another restaurant.")
    if role == "courier" and order["status"] == "picked_up" and order["courier_id"] != actor_id:
        raise ValueError("This order belongs to another courier.")
