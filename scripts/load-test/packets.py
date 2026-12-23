"""Public traffic with and without large agenda packets being made. run.sh starts this against a city of its own."""

from concurrent.futures import ThreadPoolExecutor
import io
import json
import os
import threading
import time
import uuid

from PIL import Image

from visitors import CHANCE, Client, Sample, report

READERS = int(os.environ.get("READERS", "20"))
PACKETS = int(os.environ.get("PACKETS", "6"))
ITEMS = int(os.environ.get("ITEMS", "10"))
PAGES = int(os.environ.get("PAGES", "20"))
DOWNLOADS = int(os.environ.get("DOWNLOADS", "20"))
QUIET_SECONDS = 15
PARAGRAPH = "The department recommends the contract because the water main on this street is past its useful life. " * 6 + "\n\n"

PUBLIC = {
    "search": "/api/public/search?q=water",
    "meetings": "/api/agendas/public",
    "calendar": "/api/calendar/public",
    "transparency": "/api/public/transparency",
}


def photo() -> bytes:
    out = io.BytesIO()
    Image.frombytes("RGB", (800, 600), CHANCE.randbytes(800 * 600 * 3)).resize((1600, 1200)).save(out, "JPEG", quality=80)
    return out.getvalue()


def draft_agenda(staff: Client, number: int) -> int:
    agenda = json.loads(staff.send("POST", "/api/agendas", {
        "title": f"Load test {number}", "body": "City Council", "meeting_date": "2030-01-01",
    }))
    for item in range(ITEMS):
        agenda = json.loads(staff.send("POST", f"/api/agendas/{agenda['id']}/items", {"title": f"Item {item}", "section": "New Business"}))
        newest = f"/api/agendas/{agenda['id']}/items/{max(i['id'] for i in agenda['items'])}"
        # The app links to an attached PDF. It typesets reports and photos into the packet, and that is the slow part.
        staff.send("POST", f"{newest}/text-documents", {"title": "Staff report", "content": PARAGRAPH * PAGES * 5})
        edge = uuid.uuid4().hex
        form = b"".join([
            f'--{edge}\r\nContent-Disposition: form-data; name="alt_text"\r\n\r\nThe site\r\n'.encode(),
            f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="site.jpg"\r\n'
            "Content-Type: image/jpeg\r\n\r\n".encode(),
            photo(), f"\r\n--{edge}--\r\n".encode(),
        ])
        staff.send("POST", f"{newest}/documents", form, f"multipart/form-data; boundary={edge}")
    return agenda["id"]


def visit(client: Client, paths: dict[str, str], stop: threading.Event, seen: list[Sample]) -> None:
    while not stop.is_set():
        name = CHANCE.choice(list(paths))
        start = time.monotonic()
        status, _ = client.try_to("GET", paths[name])
        seen.append((name, time.monotonic() - start, status))
        stop.wait(CHANCE.uniform(0.2, 0.8))


def during(work, people: list[tuple[Client, dict[str, str]]]) -> list[Sample]:
    """What the visitors saw while ``work`` ran."""
    seen: list[Sample] = []
    stop = threading.Event()
    with ThreadPoolExecutor(len(people)) as crowd:
        for client, paths in people:
            crowd.submit(visit, client, paths, stop, seen)
        try:
            work()
        finally:
            stop.set()
    return seen


def main() -> None:
    staff, resident = Client("admin"), Client("resident1")
    people = [(Client(), PUBLIC) for _ in range(READERS)]
    people += [(staff, {"staff bell": "/api/notifications/pending"})] * 3
    people += [(resident, {"my account": "/api/my-account/summary"})] * 3
    agendas = [draft_agenda(staff, n) for n in range(PACKETS)]

    report("Quiet: only visitors", during(lambda: time.sleep(QUIET_SECONDS), people))

    packets: list[Sample] = []
    sizes: list[int] = []

    def fetch(agenda: int, name: str) -> None:
        start = time.monotonic()
        while True:
            status, data = Client().try_to("GET", f"/api/agendas/public/{agenda}/packet.pdf")
            if status != 503 or time.monotonic() - start > 300:
                break
            time.sleep(5)  # The app asks readers to come back; the time counts until they have the packet.
        packets.append((name, time.monotonic() - start, status))
        sizes.append(len(data))

    def publish() -> None:
        with ThreadPoolExecutor(PACKETS * 3) as pool:
            for agenda in agendas:
                staff.send("PATCH", f"/api/agendas/{agenda}", {"status": "Finalized Agendas"})
                for _ in range(2):
                    pool.submit(fetch, agenda, "new packet")

    report(f"{PACKETS} packets of {ITEMS * PAGES} report pages published at once", during(publish, people))

    def meeting_night() -> None:
        with ThreadPoolExecutor(DOWNLOADS) as pool:
            for n in range(DOWNLOADS):
                pool.submit(fetch, agendas[n % PACKETS], "stored packet")

    report(f"{DOWNLOADS} people download those packets at once", during(meeting_night, people))
    report(f"The packets themselves, {max(sizes) / 1e6:.0f} MB each", packets)


if __name__ == "__main__":
    main()
