"""The minute Pick-a-Spot opens: many buyers, few spots. run.sh starts this and then checks who holds what."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
import os
import time

from visitors import CHANCE, Client, Sample, new_address, report

BUYERS = int(os.environ.get("BUYERS", "500"))
ARRIVE_WITHIN = float(os.environ.get("ARRIVE_WITHIN", "10"))
# How many buyers share one internet address, as at a school or on one phone network.
NEIGHBOURS = int(os.environ.get("NEIGHBOURS", "1"))
SHOP = "/api/calendar/spots/public"
GIVE_UP_AFTER = 8

seen: list[Sample] = []
waited: list[Sample] = []


def ask(buyer: Client, name: str, method: str, path: str, body: object = None, kind: str = "application/json") -> tuple[int, dict]:
    start = time.monotonic()
    status, data = buyer.try_to(method, path, body, kind)
    seen.append((name, time.monotonic() - start, 0 if status == 409 else status))  # A taken spot is an answer, not a failure.
    try:
        return status, json.loads(data)
    except ValueError:
        return status, {}


def buy(number: int, address: str) -> str:
    """One buyer, from opening the page to a reservation. Returns how it ended."""
    time.sleep(CHANCE.uniform(0, ARRIVE_WITHIN))
    buyer = Client(address=address)
    start = time.monotonic()
    status, shop = ask(buyer, "1 open the page", "GET", SHOP)
    if status != 200:
        return f"page failed ({status})"
    period = shop["periods"][0]
    layout_path = f"{SHOP}/periods/{period['id']}/maps/{period['maps'][0]['id']}"
    for _ in range(GIVE_UP_AFTER):
        status, layout = ask(buyer, "2 see the map", "GET", layout_path)
        if status != 200:
            return f"map failed ({status})"
        free = [s["id"] for g in layout["groups"] for s in g["spots"] if s["state"] == "open"]
        if not free:
            return "sold out"
        time.sleep(CHANCE.uniform(1, 3))
        # Everyone wants the first ones.
        choice = free[min(int(CHANCE.expovariate(1 / 30)), len(free) - 1)]
        status, order = ask(buyer, "3 hold a spot", "POST", f"{SHOP}/orders", {
            "period_id": period["id"], "spot_ids": [choice], "name": f"Buyer {number}", "email": f"buyer{number}@example.com",
        })
        if status == 201:
            break
        if status != 409:
            return f"hold failed ({status})"
    else:
        return "gave up: the spot was taken every time"
    waited.append(("from opening the page to a held spot", time.monotonic() - start, 200))
    time.sleep(CHANCE.uniform(1, 3))
    order_path = f"{SHOP}/orders/{order['order_number']}"
    form = "payload=" + json.dumps({"waiver_accepted": True}).replace('"', "%22").replace(" ", "")
    status, _ = ask(buyer, "4 send the application", "POST", f"{order_path}/details", form.encode(), "application/x-www-form-urlencoded")
    if status != 200:
        return f"application failed ({status})"
    status, _ = ask(buyer, "5 choose to pay later", "POST", f"{order_path}/pay-later")
    return "reserved" if status == 200 else f"pay later failed ({status})"


def main() -> None:
    homes = [new_address() for _ in range(max(1, BUYERS // NEIGHBOURS))]
    with ThreadPoolExecutor(BUYERS) as crowd:
        ends = Counter(crowd.map(lambda n: buy(n, homes[n % len(homes)]), range(BUYERS)))
    report(f"{BUYERS} buyers within {ARRIVE_WITHIN:.0f} seconds, {NEIGHBOURS} to an internet address", seen + waited)
    print("\nHow it ended for the buyers:", ", ".join(f"{count} {end}" for end, count in ends.most_common()))
    print(f"RESERVED {ends['reserved']}")


if __name__ == "__main__":
    main()
