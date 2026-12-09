"""Generate the synthetic CardPulse dataset for the demo.

Everything is fake. Card numbers are well-known published test numbers only.
The same seed always produces the same files, so every rehearsal sees the
same data.

Planted on purpose (the demo depends on these):
  * 5 merchants whose net spend in the last week is at least 4x their
    average for the 4 weeks before. These are the right answer.
  * 2 travel merchants with a burst of refunds in the last week. Refunds
    are stored as POSITIVE amounts with txn_type = 'REFUND', as many legacy
    card systems do. A model that simply sums `amount` sees these two as
    spending spikes. They are the wrong answers in the agent's first build.
  * About 1% of transactions sent twice with the same txn_id.
  * About 5% of merchants with no merchant category code.
  * Full test card numbers inside cards.notes for about 8% of cards.

Usage:  python data/generate.py [--out data/out]
"""

from __future__ import annotations

import argparse
import csv
import random
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from faker import Faker

SEED = 20261123

N_CUSTOMERS = 1_000
N_CARDS = 1_500
N_MERCHANTS = 200
N_BASE_PURCHASES = 15_000

# Five fixed weeks, Monday to Sunday. The last one is "this week".
WEEK1_START = date(2026, 10, 26)
N_WEEKS = 5
LAST_WEEK_START = WEEK1_START + timedelta(weeks=N_WEEKS - 1)

COUNTRIES = {
    # code: (weight, currency, cities, typical purchase amount)
    "IN": (0.50, "INR", ["Mumbai", "Bengaluru", "Chennai", "Hyderabad", "Pune", "Delhi"], 2400),
    "AE": (0.25, "AED", ["Dubai", "Abu Dhabi", "Sharjah"], 160),
    "SG": (0.25, "SGD", ["Singapore"], 65),
}

# Rules used by the spec and the self-check below.
SPIKE_RATIO = 3
MIN_PRIOR_PURCHASES = 20

# Widely published test card numbers (payment-provider documentation).
# Never real cards. They repeat across cards on purpose.
TEST_PANS = [
    ("VISA", "4111111111111111"),
    ("VISA", "4012888888881881"),
    ("VISA", "4242424242424242"),
    ("VISA", "4000056655665556"),
    ("MASTERCARD", "5555555555554444"),
    ("MASTERCARD", "5105105105105100"),
    ("MASTERCARD", "5200828282828210"),
    ("MASTERCARD", "2223003122003222"),
    ("AMEX", "378282246310005"),
    ("AMEX", "371449635398431"),
    ("DISCOVER", "6011111111111117"),
    ("JCB", "3530111333300000"),
    ("JCB", "3566002020360505"),
    ("UNIONPAY", "6200000000000005"),
]

MERCHANT_CATEGORIES = [
    # (category, mcc)
    ("Grocery", "5411"),
    ("Restaurants", "5812"),
    ("Fuel", "5541"),
    ("Pharmacy", "5912"),
    ("Electronics", "5732"),
    ("Clothing", "5651"),
    ("Online marketplace", "5399"),
    ("Hotels", "7011"),
    ("Airlines", "4511"),
    ("Travel agency", "4722"),
    ("Utilities", "4900"),
    ("Entertainment", "7832"),
]

MERCHANT_WORDS = [
    "Lotus", "Harbour", "Saffron", "Crescent", "Summit", "Palm", "Coral", "Orchid",
    "Monsoon", "Falcon", "Banyan", "Pearl", "Cedar", "Marina", "Spice", "Atlas",
    "Golden", "Silver", "Bluebird", "Evergreen", "Sunrise", "Riverside", "Meridian",
]
MERCHANT_SUFFIX = {
    "Grocery": ["Fresh Mart", "Grocers", "Supermarket"],
    "Restaurants": ["Kitchen", "Bistro", "Diner", "Cafe"],
    "Fuel": ["Fuels", "Petrol Station"],
    "Pharmacy": ["Pharmacy", "Chemists"],
    "Electronics": ["Electronics", "Digital"],
    "Clothing": ["Fashion", "Apparel"],
    "Online marketplace": ["Online", "Bazaar"],
    "Hotels": ["Hotel", "Suites"],
    "Airlines": ["Airways", "Air"],
    "Travel agency": ["Travels", "Holidays"],
    "Utilities": ["Power", "Telecom"],
    "Entertainment": ["Cinemas", "Live"],
}


def luhn_ok(number: str) -> bool:
    digits = [int(d) for d in number][::-1]
    total = 0
    for i, d in enumerate(digits):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def money(x: float) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def spaced(pan: str) -> str:
    return " ".join(pan[i : i + 4] for i in range(0, len(pan), 4))


def dashed(pan: str) -> str:
    return "-".join(pan[i : i + 4] for i in range(0, len(pan), 4))


def week_index(ts: datetime) -> int:
    return (ts.date() - WEEK1_START).days // 7


def random_ts(rng: random.Random, start: date, days: int) -> datetime:
    d = start + timedelta(days=rng.randrange(days))
    return datetime(d.year, d.month, d.day, rng.randrange(6, 23), rng.randrange(60), rng.randrange(60))


def build(rng: random.Random):
    fake_in = Faker("en_IN")
    fake_gb = Faker("en_GB")
    fake_in.seed_instance(SEED)
    fake_gb.seed_instance(SEED + 1)

    # ---------------- customers ----------------
    codes = list(COUNTRIES)
    weights = [COUNTRIES[c][0] for c in codes]
    customers = []
    for i in range(1, N_CUSTOMERS + 1):
        country = rng.choices(codes, weights)[0]
        fk = fake_in if country == "IN" else fake_gb
        first, last = fk.first_name(), fk.last_name()
        dial = {"IN": "+91", "AE": "+971", "SG": "+65"}[country]
        customers.append({
            "customer_id": f"C{i:06d}",
            "first_name": first,
            "last_name": last,
            "email": f"{first}.{last}{rng.randrange(10, 99)}@example.com".lower().replace(" ", ""),
            "phone": f"{dial} {rng.randrange(10**8, 10**9)}",
            "date_of_birth": fk.date_of_birth(minimum_age=21, maximum_age=75).isoformat(),
            "country": country,
            "city": rng.choice(COUNTRIES[country][2]),
            "segment": rng.choices(["MASS", "AFFLUENT", "PRIVATE"], [0.75, 0.2, 0.05])[0],
            "created_at": (datetime(2015, 1, 1) + timedelta(days=rng.randrange(3900))).isoformat(sep=" "),
        })

    # ---------------- accounts ----------------
    accounts = []
    for c in customers:
        n = 1 if rng.random() < 0.7 else 2
        for _ in range(n):
            accounts.append({
                "account_id": f"A{len(accounts) + 1:06d}",
                "customer_id": c["customer_id"],
                "account_type": rng.choice(["CREDIT", "DEBIT"]),
                "currency": COUNTRIES[c["country"]][1],
                "opened_at": (datetime(2016, 1, 1) + timedelta(days=rng.randrange(3500))).date().isoformat(),
                "status": rng.choices(["OPEN", "CLOSED"], [0.95, 0.05])[0],
            })
    account_country = {a["account_id"]: next(c["country"] for c in customers if c["customer_id"] == a["customer_id"]) for a in accounts}

    # ---------------- cards ----------------
    benign_notes = [
        "Customer called about travel notice to Dubai, noted on file",
        "Limit increase approved after income check",
        "Replacement card posted to home address",
        "Complaint logged, ticket {ticket}, resolved same day",
        "Customer asked for paperless statements",
        "Callback requested on {phone}",
        "Annual fee waived as goodwill, ticket {ticket}",
        "Address change verified by branch",
    ]
    pan_notes = [
        "Customer read card {pan} over the phone to confirm a disputed charge",
        "Card {pan} reported damaged, reissue requested",
        "Old card {pan} replaced after fraud check, ticket {ticket}",
        "Agent note: verified card no. {pan} with customer",
        "Chargeback raised on {pan} for duplicate debit",
    ]
    cards = []
    for i in range(1, N_CARDS + 1):
        acct = accounts[(i - 1) % len(accounts)] if i <= len(accounts) else rng.choice(accounts)
        brand, pan = rng.choice(TEST_PANS)
        roll = rng.random()
        if roll < 0.08:
            fmt = rng.choice([spaced, dashed, str])
            note = rng.choice(pan_notes).format(pan=fmt(rng.choice(TEST_PANS)[1]), ticket=f"TCK-{rng.randrange(10**7, 10**8)}")
        elif roll < 0.38:
            note = rng.choice(benign_notes).format(ticket=f"TCK-{rng.randrange(10**7, 10**8)}", phone=f"+91 {rng.randrange(10**9, 10**10)}")
        else:
            note = ""
        cards.append({
            "card_id": f"K{i:06d}",
            "account_id": acct["account_id"],
            "card_number": pan,
            "card_brand": brand,
            "expiry_month": rng.randrange(1, 13),
            "expiry_year": rng.randrange(2027, 2032),
            "status": rng.choices(["ACTIVE", "BLOCKED", "EXPIRED"], [0.9, 0.05, 0.05])[0],
            "issued_at": (datetime(2020, 1, 1) + timedelta(days=rng.randrange(2000))).date().isoformat(),
            "notes": note,
        })
    cards_by_country = defaultdict(list)
    for k in cards:
        if k["status"] == "ACTIVE":
            cards_by_country[account_country[k["account_id"]]].append(k["card_id"])

    # ---------------- merchants ----------------
    merchants = []
    used_names = set()
    for i in range(1, N_MERCHANTS + 1):
        country = rng.choices(codes, weights)[0]
        category, mcc = rng.choice(MERCHANT_CATEGORIES)
        while True:
            name = f"{rng.choice(MERCHANT_WORDS)} {rng.choice(MERCHANT_SUFFIX[category])}"
            if name not in used_names:
                used_names.add(name)
                break
        merchants.append({
            "merchant_id": f"M{i:05d}",
            "merchant_name": name,
            "mcc": "" if rng.random() < 0.05 else mcc,
            "category": category,
            "country": country,
            "city": rng.choice(COUNTRIES[country][2]),
            # popularity drives how many transactions a merchant gets
            "_weight": rng.lognormvariate(0, 0.6),
        })
    merchants_by_country = defaultdict(list)
    for m in merchants:
        merchants_by_country[m["country"]].append(m)

    # ---------------- transactions ----------------
    txns = []

    def add(card_id, m, ts, txn_type, amount):
        txns.append({
            "txn_id": f"T{len(txns) + 1:07d}",
            "card_id": card_id,
            "merchant_id": m["merchant_id"],
            "txn_ts": ts.isoformat(sep=" "),
            "txn_type": txn_type,
            "amount": money(amount),
            "currency": COUNTRIES[m["country"]][1],
            "channel": rng.choices(["POS", "CONTACTLESS", "ECOM"], [0.4, 0.35, 0.25])[0],
            "auth_code": f"{rng.randrange(10**5, 10**6)}",
        })
        return txns[-1]

    def typical(m):
        return COUNTRIES[m["country"]][3]

    for _ in range(N_BASE_PURCHASES):
        country = rng.choices(codes, weights)[0]
        pool = merchants_by_country[country]
        m = rng.choices(pool, [x["_weight"] for x in pool])[0]
        card = rng.choice(cards_by_country[country])
        ts = random_ts(rng, WEEK1_START, N_WEEKS * 7)
        add(card, m, ts, "PURCHASE", rng.lognormvariate(0, 0.5) * typical(m))

    # ordinary refunds: about 2% of purchases, a few days later, same week window
    for t in list(txns):
        if rng.random() < 0.02:
            ts = datetime.fromisoformat(t["txn_ts"]) + timedelta(days=rng.randrange(1, 4))
            if ts.date() < WEEK1_START + timedelta(weeks=N_WEEKS):
                m = next(x for x in merchants if x["merchant_id"] == t["merchant_id"])
                add(t["card_id"], m, ts, "REFUND", float(t["amount"]))

    # weekly purchase stats per merchant, before planting
    def weekly_purchases(mid):
        totals = [Decimal(0)] * N_WEEKS
        counts = [0] * N_WEEKS
        for t in txns:
            if t["merchant_id"] == mid and t["txn_type"] == "PURCHASE":
                w = week_index(datetime.fromisoformat(t["txn_ts"]))
                totals[w] += t["amount"]
                counts[w] += 1
        return totals, counts

    stats = {m["merchant_id"]: weekly_purchases(m["merchant_id"]) for m in merchants}
    busy = [m for m in merchants if sum(stats[m["merchant_id"]][1][:4]) >= MIN_PRIOR_PURCHASES + 15]
    rng.shuffle(busy)

    travel = [m for m in busy if m["category"] in ("Airlines", "Travel agency", "Hotels")]
    others = [m for m in busy if m not in travel]
    if len(travel) < 2 or len(others) < 5:
        raise SystemExit("Not enough busy merchants to plant the story; change SEED.")

    spike_merchants = others[:5]
    trap_merchants = travel[:2]

    # Real spikes: extra purchases in the last week, from many different cards.
    for m in spike_merchants:
        totals, _ = stats[m["merchant_id"]]
        prior_avg = sum(totals[:4]) / 4
        target_extra = prior_avg * Decimal(rng.uniform(3.5, 5.0))
        added = Decimal(0)
        while added < target_extra:
            card = rng.choice(cards_by_country[m["country"]])
            ts = random_ts(rng, LAST_WEEK_START, 7)
            t = add(card, m, ts, "PURCHASE", rng.lognormvariate(0, 0.5) * typical(m) * 1.5)
            added += t["amount"]

    # Refund trap: a burst of refunds (cancelled bookings) in the last week.
    for m in trap_merchants:
        totals, _ = stats[m["merchant_id"]]
        prior_avg = sum(totals[:4]) / 4
        target = prior_avg * Decimal(rng.uniform(3.5, 4.5))
        refunded = Decimal(0)
        while refunded < target:
            card = rng.choice(cards_by_country[m["country"]])
            ts = random_ts(rng, LAST_WEEK_START, 7)
            t = add(card, m, ts, "REFUND", rng.lognormvariate(0, 0.4) * typical(m) * 2)
            refunded += t["amount"]

    # Shuffle into time order and renumber so planted rows don't cluster at the end.
    txns.sort(key=lambda t: (t["txn_ts"], t["card_id"]))
    for i, t in enumerate(txns, 1):
        t["txn_id"] = f"T{i:07d}"

    # Finance control total: what the source system says net spend was.
    control = defaultdict(lambda: [Decimal(0), 0])
    for t in txns:
        key = (t["txn_ts"][:10], t["currency"])
        if t["txn_type"] == "PURCHASE":
            control[key][0] += t["amount"]
            control[key][1] += 1
        else:
            control[key][0] -= t["amount"]
    finance_control = [
        {"control_date": d, "currency": cur, "net_spend": v[0], "purchase_count": v[1]}
        for (d, cur), v in sorted(control.items())
    ]

    # Duplicates: about 1% of rows resent by the source with the same txn_id.
    dupes = [dict(t) for t in rng.sample(txns, k=len(txns) // 100)]
    raw_txns = txns + dupes
    raw_txns.sort(key=lambda t: (t["txn_ts"], t["txn_id"]))

    for m in merchants:
        del m["_weight"]

    planted = {
        "spikes": sorted(m["merchant_id"] for m in spike_merchants),
        "refund_traps": sorted(m["merchant_id"] for m in trap_merchants),
    }
    return customers, accounts, cards, merchants, raw_txns, finance_control, planted


def spike_check(txns, *, naive: bool):
    """Return the merchants flagged as spiking.

    naive=False is the spec's rule: purchases minus refunds, duplicates removed.
    naive=True is the agent's first build: duplicates removed and purchases
    counted correctly, but every amount added up, so refunds count as spending.
    """
    seen = set()
    net = defaultdict(lambda: [Decimal(0)] * N_WEEKS)
    prior_purchases = defaultdict(int)
    for t in txns:
        if t["txn_id"] in seen:
            continue
        seen.add(t["txn_id"])
        w = week_index(datetime.fromisoformat(t["txn_ts"]))
        sign = 1 if (naive or t["txn_type"] == "PURCHASE") else -1
        net[t["merchant_id"]][w] += sign * t["amount"]
        if w < N_WEEKS - 1 and t["txn_type"] == "PURCHASE":
            prior_purchases[t["merchant_id"]] += 1
    flagged = []
    for mid, weeks in net.items():
        prior_avg = sum(weeks[:4]) / 4
        if prior_purchases[mid] >= MIN_PRIOR_PURCHASES and prior_avg > 0 and weeks[4] >= SPIKE_RATIO * prior_avg:
            flagged.append(mid)
    return sorted(flagged)


def write_csv(path: Path, rows: list[dict]):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).parent / "out"))
    args = ap.parse_args()

    for _, pan in TEST_PANS:
        assert luhn_ok(pan), f"test card number fails Luhn check: {pan}"

    rng = random.Random(SEED)
    customers, accounts, cards, merchants, txns, control, planted = build(rng)

    correct = spike_check(txns, naive=False)
    naive = spike_check(txns, naive=True)
    assert correct == planted["spikes"], f"spec rule finds {correct}, planted {planted['spikes']}"
    assert naive == sorted(planted["spikes"] + planted["refund_traps"]), (
        f"naive rule finds {naive}, expected spikes plus traps {planted}"
    )

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "customers.csv", customers)
    write_csv(out / "accounts.csv", accounts)
    write_csv(out / "cards.csv", cards)
    write_csv(out / "merchants.csv", merchants)
    write_csv(out / "transactions.csv", txns)
    write_csv(out / "finance_daily_control.csv", control)

    names = {m["merchant_id"]: m["merchant_name"] for m in merchants}
    n_dupes = len(txns) - len({t["txn_id"] for t in txns})
    n_pan_notes = sum(
        1 for k in cards if any(p in k["notes"].replace(" ", "").replace("-", "") for _, p in TEST_PANS)
    )
    print(f"customers {len(customers)}, accounts {len(accounts)}, cards {len(cards)}, merchants {len(merchants)}, transactions {len(txns)} ({n_dupes} duplicates)")
    print(f"merchants with no category code: {sum(1 for m in merchants if not m['mcc'])}")
    print(f"cards with a full card number in notes: {n_pan_notes}")
    print("real spikes:   " + ", ".join(f"{m} {names[m]}" for m in planted["spikes"]))
    print("refund traps:  " + ", ".join(f"{m} {names[m]}" for m in planted["refund_traps"]))
    print(f"written to {out}")


if __name__ == "__main__":
    main()
