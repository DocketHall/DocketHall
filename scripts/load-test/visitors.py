"""What the load tests share: a visitor, and a table of what visitors saw."""

import http.client
import json
import random
from urllib.parse import quote

Sample = tuple[str, float, int]
CHANCE = random.SystemRandom()


def new_address() -> str:
    """The app limits requests per internet address, so people who are not neighbours need their own.

    A public one, because the app takes private ones for its own proxies. Nothing is ever sent to it.
    """
    return f"{CHANCE.randrange(20, 100)}.{CHANCE.randrange(256)}.{CHANCE.randrange(256)}.{CHANCE.randrange(1, 255)}"


class Client:
    """One visitor. ``address`` is where they connect from; without one, every request comes from somebody new."""

    def __init__(self, username: str = "", address: str = "") -> None:
        self.cookie = ""
        self.address = address
        if username:
            self.send("POST", "/api/login", {"username": username, "password": "admin"})

    def send(self, method: str, path: str, body: object = None, kind: str = "application/json") -> bytes:
        """Send, and answer every question the server asks (api/app/saving/ask_first.py) with yes."""
        answers: dict[str, dict[str, str]] = {}
        status, data = self.try_to(method, path, body, kind)
        while status == 409 and (asked := json.loads(data).get("question")) and asked["key"] not in answers:
            answers[asked["key"]] = {"seen": asked["seen"], "reason": ""}
            status, data = self.try_to(method, path, body, kind, answers)
        if status >= 400:
            raise RuntimeError(f"{method} {path}: {status} {data[:300]!r}")
        return data

    def try_to(self, method: str, path: str, body: object = None, kind: str = "application/json", answers: dict | None = None) -> tuple[int, bytes]:
        connection = http.client.HTTPConnection("web", 8080, timeout=180)
        try:
            data = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else None
            connection.request(method, path, data, {
                "Content-Type": kind, "Cookie": self.cookie, "X-Requested-With": "fetch",
                "X-Forwarded-For": self.address or new_address(), "X-Confirmed": quote(json.dumps(answers or {})),
            })
            answer = connection.getresponse()
            for name, value in answer.getheaders():
                if name.lower() == "set-cookie":
                    self.cookie = "; ".join(filter(None, [self.cookie, value.split(";")[0]]))
            return answer.status, answer.read()
        except OSError:
            return 599, b"no answer"
        finally:
            connection.close()


def report(title: str, seen: list[Sample]) -> None:
    print(f"\n{title}\n\n| Request | Count | Median ms | 95% within ms | Slowest ms | Failed |\n| --- | --- | --- | --- | --- | --- |")
    for name in sorted({s[0] for s in seen}):
        times = sorted(s[1] * 1000 for s in seen if s[0] == name)
        failed = sum(s[2] >= 400 for s in seen if s[0] == name)
        print(f"| {name} | {len(times)} | {times[len(times) // 2]:.0f} | {times[int(len(times) * 0.95)]:.0f} | {times[-1]:.0f} | {failed} |")
