import csv
import io
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

INVENTORY_FIELDS = ("ingredient", "unit", "stock", "reorder_point", "target_stock")
USAGE_FIELDS = ("event_id", "ingredient", "used")
REQUEST_FIELDS = ("request_id", "ingredient", "unit", "quantity", "created_at")


def csv_rows(data, fields):
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")), strict=True)
    if reader.fieldnames != list(fields):
        raise ValueError(f"Expected CSV columns: {', '.join(fields)}.")
    rows = []
    for row in reader:
        if None in row or any(value is None or not value.strip() for value in row.values()):
            raise ValueError(f"Row {reader.line_num}: fill every required field.")
        rows.append({key: value.strip() for key, value in row.items()})
    if not rows:
        raise ValueError("The CSV has no data rows.")
    return rows


def quantity(value):
    try:
        amount = Decimal(value)
    except InvalidOperation as error:
        raise ValueError(f"Invalid quantity: {value!r}.") from error
    if not amount.is_finite() or amount < 0 or amount > 1_000_000 or amount.as_tuple().exponent < -3:
        raise ValueError("Use quantities from 0 to 1,000,000 with up to three decimal places.")
    return amount


def inventory_from_csv(data):
    inventory = {}
    for row in csv_rows(data, INVENTORY_FIELDS):
        name = row["ingredient"]
        if name in inventory:
            raise ValueError(f"Duplicate ingredient: {name}.")
        item = {**row, **{key: quantity(row[key]) for key in INVENTORY_FIELDS[2:]}}
        if item["target_stock"] <= item["reorder_point"]:
            raise ValueError(f"{name}: target stock must exceed the reorder point.")
        inventory[name] = item
    return inventory


def apply_usage(state, data):
    inventory = {name: item.copy() for name, item in state["inventory"].items()}
    requests = state["requests"].copy()
    applied = state["applied"].copy()
    next_id = state["next_id"]
    created, skipped = 0, 0
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for row in csv_rows(data, USAGE_FIELDS):
        event_id, name, used = row["event_id"], row["ingredient"], quantity(row["used"])
        if event_id in applied:
            if applied[event_id] != (name, used):
                raise ValueError(f"Event {event_id} was already recorded with different values.")
            skipped += 1
            continue
        if name not in inventory:
            raise ValueError(f"Unknown ingredient: {name}.")
        item = inventory[name]
        if used <= 0 or used > item["stock"]:
            raise ValueError(f"{name}: usage must be positive and cannot exceed stock.")
        item["stock"] -= used
        applied[event_id] = (name, used)
        if item["stock"] < item["reorder_point"] and name not in requests:
            requests[name] = {
                "request_id": f"PR-{next_id:03}",
                "ingredient": name,
                "unit": item["unit"],
                "quantity": item["target_stock"] - item["stock"],
                "created_at": timestamp,
            }
            next_id += 1
            created += 1
    return {"inventory": inventory, "requests": requests, "applied": applied, "next_id": next_id}, created, skipped


def new_state(inventory):
    return {"inventory": inventory, "requests": {}, "applied": {}, "next_id": 1}


def receive_request(state, name):
    request = state["requests"][name]
    item = state["inventory"][name]
    return {
        **state,
        "inventory": {**state["inventory"], name: {**item, "stock": item["stock"] + request["quantity"]}},
        "requests": {key: value for key, value in state["requests"].items() if key != name},
    }


def requests_csv(requests):
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=REQUEST_FIELDS)
    writer.writeheader()
    for request in requests.values():
        writer.writerow({
            key: f"'{value}" if isinstance(value, str) and value.startswith(("=", "+", "-", "@")) else value
            for key, value in request.items()
        })
    return output.getvalue()
