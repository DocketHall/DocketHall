"""Short random sequences of what staff do with utility statements, against a simple ledger.

Each sequence comes from a fixed seed. A failure names the seed and the steps, so `sequence(admin_client, seed)` repeats it.
"""

import random

import pytest

from tests.support.payments import make_account, sql, uid, upload_confirmed
from tests.support.questions import agree

BILLS = "/api/payments/bills"
LATE, NOT_DUE = "2020-01-01", "2099-12-31"
SEEDS = range(1, 61)
STEPS = 12


def dollars(cents: int) -> str:
    return f"{'-' if cents < 0 else ''}{abs(cents) // 100}.{abs(cents) % 100:02d}"


class Ledger:
    """What the customer should owe: what was charged, less what was paid, given up and sent to the county."""

    def __init__(self, admin, chance):
        self.admin, self.chance, self.steps = admin, chance, []
        self.opening = chance.choice([0, 0, 0, 5000, -3000, -15000])
        self.charged: dict[int, int] = {}
        self.typed_off: dict[int, int] = {}  # a payment typed on the statement itself
        self.undone: set[int] = set()  # waived, or refunded and cancelled, at least once
        self.moved_off = 0
        self.cash = self.certified = self.taken_back = 0
        self.year = 2030
        self.accounts = [make_account(admin, previous_balance=self.opening / 100, parcel_id=f"PAR-{uid()}")]

    # ---- what is stored

    def bills(self) -> list[dict]:
        return sql(
            "SELECT COALESCE(json_agg(json_build_object('id', id, 'status', payment_status, 'due', amount_due_cents, "
            "'account', account_number, 'paid', COALESCE(amount_paid_cents, 0), 'given', COALESCE((SELECT credit_given_cents FROM utility_statements WHERE bill_id = id), 0)) ORDER BY id), '[]') "
            "FROM municipal_bills WHERE bill_type = 'utility'")[0]

    def balance(self) -> int:
        return int(sql("SELECT SUM(previous_balance_cents) FROM utility_accounts")[0])

    # ---- the actions. Each gives the response, and notes in the ledger what the action means

    def make(self):
        made, cents = self.chance.choice(self.accounts), self.chance.randrange(1000, 12000)
        named = self.chance.choice([{"account_id": made["id"]}, {"account_number": made["account_number"], "customer_name": "Pat"}])
        off = self.chance.choice([0, 0, 0, 700])
        res = agree(self.admin, "POST", "/api/utilities/generate-bill", json={
            **named, "due_date": self.chance.choice([LATE, NOT_DUE]), "payments": off / 100,
            "line_items_override": [{"label": "Water", "amount": dollars(cents)}]})
        if res.status_code == 201:
            self.charged[res.json()["id"]], self.typed_off[res.json()["id"]] = cents, off
        return res

    def bring_in(self):
        made, cents = self.chance.choice(self.accounts), self.chance.randrange(1000, 12000)
        off = self.chance.choice([0, 0, 900])
        due = self.chance.choice([LATE, NOT_DUE])
        res = upload_confirmed(
            self.admin, "/api/utilities/import-csv",
            "account_number,customer_name,adjustments,payments,due_date\n"
            f"{made['account_number']},Pat,{dollars(cents)},{dollars(off)},{due}\n")
        for bill in res.json()["bills"]:
            lines = sum(round(float(line["amount"].replace("$", "").replace(",", "")) * 100) for line in bill["line_items"])
            self.charged[bill["id"]], self.typed_off[bill["id"]] = lines + cents, off
        return res

    def pay(self, part):
        bill = self.pick("unpaid", "partial")
        owed = max(0, bill["due"] - bill["paid"])
        cents = {"part": max(1, owed * self.chance.randrange(1, 10) // 10), "all": owed or 1, "too much": owed + self.chance.randrange(1, 9000)}[part]
        res = agree(self.admin, "POST", f"{BILLS}/{bill['id']}/record-payment", json={"payment_amount": dollars(cents)})
        if res.status_code == 200:
            self.cash += cents
        return res

    def waive(self):
        bill = self.pick("unpaid", "partial")
        res = agree(self.admin, "PATCH", f"{BILLS}/{bill['id']}", json={"payment_status": "waived"})
        if res.status_code == 200:
            self.undone.add(bill["id"])
        return res

    def refund(self, cancel=False):
        bill = self.pick("paid", "partial", "waived", "refunded")
        cents = bill["paid"] if cancel else self.chance.randrange(1, max(2, bill["paid"] + 1))
        res = agree(self.admin, "POST", f"{BILLS}/{bill['id']}/refund", json={"refund_amount": dollars(cents), "cancel_debt": cancel})
        if res.status_code == 200:
            self.cash -= cents
            self.undone |= {bill["id"]} if cancel else set()
        return res

    def reopen(self):
        bill = self.pick("paid", "waived", "refunded")
        res = agree(self.admin, "POST", f"{BILLS}/{bill['id']}/reopen", reason="Done in error")
        if res.status_code == 200:
            self.cash -= bill["paid"] - next(b["paid"] for b in self.bills() if b["id"] == bill["id"])
        return res

    def delete(self):
        bill = self.pick("unpaid", "partial")
        res = agree(self.admin, "DELETE", f"{BILLS}/{bill['id']}")
        if res.status_code == 200:
            charged, typed_off = self.charged.pop(bill["id"]), self.typed_off.pop(bill["id"])
            if bill["id"] in self.undone:  # what was typed off it counted for older debt when it was waived, and stays so
                moved = bill["due"] - charged + typed_off
                assert 0 <= moved <= typed_off
                self.moved_off += moved
        return res

    def certify(self):
        self.year += 1
        res = agree(self.admin, "POST", f"/api/utilities/tax-certification/certify?year={self.year}")
        self.certified = sql("SELECT COALESCE(SUM(balance_cents), 0) FROM utility_tax_certifications")[0]
        return res

    def move_out(self):
        old = self.chance.choice(self.accounts)
        res = agree(self.admin, "POST", f"/api/utilities/accounts/{old['id']}/transfer", json={"new_customer_name": "Sam"})
        if res.status_code == 201:
            number = sql("SELECT account_number FROM utility_accounts ORDER BY id DESC LIMIT 1")[0]
            sql("UPDATE utility_accounts SET parcel_id = %s WHERE account_number = %s", f"PAR-{uid()}", number)
            self.accounts.append({"id": sql("SELECT id FROM utility_accounts WHERE account_number = %s", number)[0], "account_number": number})
        return res

    def renumber(self):
        bill = self.pick("unpaid", "partial", "paid", "waived")
        res = agree(self.admin, "PATCH", f"{BILLS}/{bill['id']}", json={"account_number": self.chance.choice(self.accounts)["account_number"]})
        if res.status_code == 200:
            self.taken_back += self.given(bill)  # its credit moves with it, though the old account may have used that
        return res

    # ---- a step and the checks after it

    def pick(self, *statuses) -> dict:
        found = [b for b in self.bills() if b["status"] in statuses]
        return self.chance.choice(found) if found else {"id": 0, "due": 0, "paid": 0, "given": 0}

    def step(self):
        """One action. One that is refused must have changed nothing, which the same checks show."""
        actions = {
            "make": (5, self.make), "import": (2, self.bring_in), "pay part": (4, lambda: self.pay("part")),
            "pay all": (2, lambda: self.pay("all")), "pay too much": (3, lambda: self.pay("too much")), "waive": (4, self.waive),
            "refund": (2, self.refund), "refund and cancel": (2, lambda: self.refund(cancel=True)), "reopen": (3, self.reopen),
            "delete": (3, self.delete), "certify": (1, self.certify), "move out": (1, self.move_out),
            "another account number": (1, self.renumber),
        }
        [name] = self.chance.choices(list(actions), [weight for weight, _ in actions.values()])
        given = sum(self.given(b) for b in self.bills())
        res = actions[name][1]()
        assert res.status_code in (200, 201, 400, 404, 409), res.text
        self.taken_back += max(0, given - sum(self.given(b) for b in self.bills()))
        self.steps.append(f"{name}: {res.status_code}{'' if res.status_code < 300 else ' ' + str(res.json()['detail'])}")
        if res.status_code < 300:
            self.steps.append("    " + str(sql("SELECT array_agg(account_number || ' ' || previous_balance_cents ORDER BY id) FROM utility_accounts")[0]) + str([tuple(b.values()) for b in self.bills()]))

    @staticmethod
    def given(bill) -> int:
        return min(bill["given"], max(0, bill["paid"] - bill["due"])) if bill["status"] == "paid" else 0

    def check(self):
        bills, balance = self.bills(), self.balance()
        unpaid = {b["id"]: max(0, b["due"] - b["paid"]) for b in bills}
        open_cents = sum(unpaid[b["id"]] for b in bills if b["status"] in ("unpaid", "partial"))
        given_up = {b["id"]: unpaid[b["id"]] for b in bills if b["status"] in ("waived", "refunded")}
        seen = "\n".join([*self.steps, f"opening {self.opening}, charged {self.charged}, typed off {self.typed_off}, cash {self.cash}, certified {self.certified}",
                          f"balance {balance}, given up {given_up}, bills {bills}"])
        assert {b["id"] for b in bills} == set(self.charged), seen
        assert sum(b["paid"] for b in bills) == self.cash, f"money paid is not on the bills\n{seen}"
        assert all(cents <= self.charged[bill_id] for bill_id, cents in given_up.items()), f"older debt was given up\n{seen}"
        owed = self.opening + sum(self.charged.values()) - sum(self.typed_off.values()) - self.moved_off - self.cash - sum(given_up.values()) - self.certified
        assert balance == owed, f"the customer owes {owed}\n{seen}"
        # What no open bill asks for is an opening balance, or a credit that was used before it was taken back.
        assert balance - open_cents <= max(0, self.opening) + self.taken_back, f"debt on no open bill\n{seen}"
        # What is typed off a statement may be more than it needed. A used credit that was taken back is a debt, and once that
        # is paid or certified, undoing the statement that used the credit gives it back.
        credits = max(0, -self.opening) + sum(map(self.given, bills)) + self.taken_back + sum(self.typed_off.values()) + self.moved_off
        assert open_cents - balance <= credits, f"paid money is asked for again, beside a credit\n{seen}"


def sequence(admin, seed: int):
    ledger = Ledger(admin, random.Random(seed))
    for _ in range(STEPS):
        ledger.step()
        try:
            ledger.check()
        except AssertionError as wrong:
            pytest.fail(f"Seed {seed}: {wrong}", pytrace=False)


@pytest.mark.parametrize("seed", SEEDS)
def test_no_sequence_loses_or_doubles_money(admin_client, seed):
    sequence(admin_client, seed)
