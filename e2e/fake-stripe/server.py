"""Stands in for Stripe in the browser tests. Nothing here is part of the app.

The API talks to https://api.stripe.com and nothing else. On the test network that name leads here, and the API's
container trusts the certificate start.sh makes, so the app runs unchanged. The payer's browser gets a plain page
on port 8090 in place of Stripe's. Only the parts of Stripe's API that a checkout uses are here.
"""

import base64
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
import secrets
import ssl
import threading
import urllib.parse

KEY = "sk_test_browser"
PAYER_URL = os.environ["PAYER_URL"]
SESSIONS: dict[str, dict] = {}


class Handler(BaseHTTPRequestHandler):
    def reply(self, status: int, body: str, kind: str = "application/json", **headers: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body.encode())))
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body.encode())


class Api(Handler):
    """What the app asks of Stripe."""

    def signed_in(self) -> bool:
        wanted = "Basic " + base64.b64encode(f"{KEY}:".encode()).decode()
        if self.headers.get("Authorization") == wanted:
            return True
        self.reply(401, json.dumps({"error": {"message": "Invalid API Key"}}))
        return False

    def do_GET(self) -> None:
        if not self.signed_in():
            return
        if self.path == "/v1/account":
            self.reply(200, json.dumps({"id": "acct_browser_tests"}))
        elif session := SESSIONS.get(self.path.removeprefix("/v1/checkout/sessions/")):
            self.reply(200, json.dumps(session))
        else:
            self.reply(404, json.dumps({"error": {"message": "No such object"}}))

    def do_POST(self) -> None:
        if not self.signed_in():
            return
        sent = dict(urllib.parse.parse_qsl(self.rfile.read(int(self.headers["Content-Length"])).decode()))
        if self.path != "/v1/checkout/sessions":
            self.reply(404, json.dumps({"error": {"message": "Unrecognized request URL"}}))
            return
        price = "line_items[0][price_data]"
        session = {
            "id": f"cs_test_{secrets.token_hex(12)}",
            "payment_status": "unpaid",
            "amount_total": int(sent[f"{price}[unit_amount]"]),
            "currency": sent[f"{price}[currency]"],
            "description": sent[f"{price}[product_data][name]"],
            "success_url": sent["success_url"],
            "cancel_url": sent["cancel_url"],
            "metadata": {m[1]: value for name, value in sent.items() if (m := re.fullmatch(r"metadata\[(\w+)]", name))},
        }
        session["url"] = f"{PAYER_URL}/pay/{session['id']}"
        SESSIONS[session["id"]] = session
        self.reply(200, json.dumps(session))


class Payer(Handler):
    """What the person paying sees."""

    def do_GET(self) -> None:
        session = SESSIONS.get(self.path.removeprefix("/pay/"))
        if not session:
            self.reply(404, "No such session", "text/plain")
            return
        self.reply(200, f"""<!doctype html><html lang="en"><title>Test payment page</title>
<h1>Test payment page</h1><p>{escape(session["description"])}</p>
<form method="post"><button>Pay ${session["amount_total"] / 100:,.2f}</button></form>
<a href="{escape(session["cancel_url"])}">Go back</a></html>""", "text/html; charset=utf-8")

    def do_POST(self) -> None:
        session = SESSIONS[self.path.removeprefix("/pay/")]
        session["payment_status"] = "paid"
        self.reply(303, "", Location=session["success_url"].replace("{CHECKOUT_SESSION_ID}", session["id"]))


if __name__ == "__main__":
    api = ThreadingHTTPServer(("", 443), Api)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain("/certs/stripe.pem", "/certs/stripe.key")
    api.socket = tls.wrap_socket(api.socket, server_side=True)
    threading.Thread(target=api.serve_forever, daemon=True).start()
    ThreadingHTTPServer(("", 8090), Payer).serve_forever()
