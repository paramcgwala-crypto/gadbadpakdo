"""Hisaab aur 10 agents. Number sirf code nikalta hai; LLM sirf column pehchaan aur report ke liye."""
import json
import numpy as np
import pandas as pd

FIELDS = {  # naam: (zaroori, milte-julte column naam)
    "date": (True, ["date", "tarikh", "bill_date"]),
    "item": (True, ["item", "product", "material", "sku", "fuel"]),
    "opening": (True, ["opening", "opening_stock", "pehle"]),
    "received": (True, ["received", "purchase", "inward", "aaya"]),
    "sold": (True, ["sold", "sale_qty", "meter_sale", "qty_out", "issued"]),
    "closing": (True, ["closing", "closing_stock", "actual_stock", "dip_stock"]),
    "billed": (False, ["billed", "bill_qty", "invoice_qty"]),
    "rate": (False, ["rate", "price", "mrp"]),
    "cash": (False, ["cash"]),
    "upi": (False, ["upi", "online", "card"]),
    "shift": (False, ["shift", "nozzle", "staff"]),
    "supplier": (False, ["supplier", "vendor"]),
}
NUMS = ["opening", "received", "sold", "closing", "billed", "rate", "cash", "upi"]


def llm(prompt, key, model, system="Jo maanga hai sirf wahi likho."):
    from groq import Groq
    r = Groq(api_key=key, timeout=30).chat.completions.create(
        model=model, temperature=0.1,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}])
    return r.choices[0].message.content


# 1. Column agent
def column_agent(cols, key=None, model=None):
    clean = {str(c).strip().lower().replace(" ", "_"): c for c in cols}
    m = {f: next((clean[a] for a in al if a in clean), None) for f, (_, al) in FIELDS.items()}
    if key and any(FIELDS[f][0] and not m[f] for f in m):
        try:  # sirf column ke naam bheje jaate hain, data nahi
            t = llm(f"Map fields {list(FIELDS)} to these columns {list(map(str, cols))}. "
                    "Reply only JSON {field: column or null}.", key, model)
            for f, c in json.loads(t[t.find("{"):t.rfind("}") + 1]).items():
                if f in m and not m[f] and c in cols:
                    m[f] = c
        except Exception:
            pass
    return m


def prepare(raw, mapping):
    used = [c for c in mapping.values() if c]
    if len(used) != len(set(used)):
        raise ValueError("Ek hi column do jagah chuna gaya hai.")
    d = pd.DataFrame({f: raw[c] for f, c in mapping.items() if c})
    d["row"] = np.arange(2, len(d) + 2)  # Excel wali row number
    for c in NUMS:
        if c in d:
            d[c] = pd.to_numeric(d[c].astype(str).str.replace(",", ""), errors="coerce")
    if pd.api.types.is_numeric_dtype(d["date"]):  # Excel serial date
        d["date"] = pd.to_datetime(d["date"], unit="D", origin="1899-12-30", errors="coerce")
    else:
        d["date"] = pd.to_datetime(d["date"], errors="coerce", dayfirst=True, format="mixed") \
            if not d["date"].astype(str).str.match(r"\d{4}-").all() else pd.to_datetime(d["date"], errors="coerce")
    return d


def finding(agent, r, kind, qty, proof, fix, money=False):
    return dict(agent=agent, row=int(r.row), date=r.date, item=r["item"], kind=kind,
                qty=round(float(qty), 2), money=money, proof=proof, fix=fix,
                shift=r.get("shift"), supplier=r.get("supplier"))


def run(d, pct=1.0, min_qty=2.0, min_cash=100.0):
    found, log = [], []
    dup_cols = [c for c in ["date", "item", "shift"] if c in d]
    dup = d.duplicated(dup_cols)
    base = d[~dup]
    limit = lambda x: max(min_qty, abs(x) * pct / 100) if pd.notna(x) else min_qty

    def add(name, items, skipped=None):
        found.extend(items)
        log.append((name, skipped or f"{len(items)} mamle", bool(skipped)))

    # 2. Head agent: jo data hai usi ke hisab se agents chalao
    has = lambda *c: all(x in d for x in c)
    log.append(("Head", "Columns dekh ke jaanch baanti", False))

    # 3. Maal-aavak
    if has("billed"):
        add("Maal-aavak", [finding("Maal-aavak", r, "Bill se kam maal", r.received - r.billed,
            f"Bill {r.billed:g}, mila {r.received:g}", "Receipt aur supplier bill milao")
            for _, r in base.iterrows() if r.billed - r.received > limit(r.billed)])
    else:
        add("Maal-aavak", [], "Bill qty column nahi")

    # 4. Sale
    med = base.groupby("item")["sold"].transform("median")
    add("Sale", [finding("Sale", r, "Sale achanak alag", r.sold - med[i],
        f"Sale {r.sold:g}, aam taur pe {med[i]:g}", "Bada order tha ya entry galat?")
        for i, r in base.iterrows() if med[i] > 0 and (r.sold > 2 * med[i] or r.sold < 0.5 * med[i])])

    # 5. Stock
    out = []
    for _, r in base.iterrows():
        exp = r.opening + r.received - r.sold
        if abs(r.closing - exp) > limit(r.sold):
            out.append(finding("Stock", r, "Stock kam" if r.closing < exp else "Stock zyada", r.closing - exp,
                f"{r.opening:g} + {r.received:g} - {r.sold:g} = {exp:g}, gina {r.closing:g}",
                "Dobara ginti karo, sale entry milao"))
    add("Stock", out)

    # 6. Cash
    if has("rate") and ("cash" in d or "upi" in d):
        out = []
        for _, r in base.iterrows():
            parts = [r[c] for c in ("cash", "upi") if c in d]
            got, due = sum(parts), r.sold * r.rate
            if abs(got - due) > max(min_cash, due * pct / 100):
                out.append(finding("Cash", r, "Paisa kam" if got < due else "Paisa zyada", got - due,
                    f"Banta ₹{due:,.0f}, mila ₹{got:,.0f}", "Udhaar, discount aur cash drawer check karo", True))
        add("Cash", out)
    else:
        add("Cash", [], "Rate ya cash/UPI column nahi")

    # 7. Entry
    out = [finding("Entry", r, "Double entry", 0, "Same date, item, shift dobara", "Extra row hatao")
           for _, r in d[dup].iterrows()]
    need = [c for c in ["date", "item", "opening", "received", "sold", "closing"]]
    for _, r in base.iterrows():
        bad = [c for c in need if pd.isna(r[c]) or (c in NUMS and r[c] < 0)]
        if bad:
            out.append(finding("Entry", r, "Adhoori ya galat entry", 0, "Dikkat: " + ", ".join(bad), "Register se bharo"))
    for _, g in base.sort_values(["item", "date", "row"]).groupby("item"):
        prev = g["closing"].shift()
        for (_, r), p in zip(g.iterrows(), prev):
            if abs(r.opening - p) > min_qty:
                out.append(finding("Entry", r, "Opening match nahi", r.opening - p,
                    f"Pichla closing {p:g}, aaj opening {r.opening:g}", "Beech ki entry check karo"))
    add("Entry", out)

    # 8. Pattern
    patterns = []
    for col in ["item", "shift", "supplier"]:
        keys = [f[col] for f in found if pd.notna(f[col])]
        if keys:
            s = pd.Series(keys).value_counts()
            if s.iloc[0] >= 3 and s.iloc[0] / len(keys) >= 0.5 and base[col].nunique() > 1:
                patterns.append(f"{len(keys)} mein se {s.iloc[0]} mamle {col} '{s.index[0]}' se jude hain")
    log.append(("Pattern", f"{len(patterns)} dohraav", False))

    # 9. Checker: har daava asli row se dobara milao
    rows = set(d["row"])
    ok = [f for f in found if f["row"] in rows and f["proof"] and np.isfinite(f["qty"])]
    log.append(("Checker", f"{len(ok)}/{len(found)} daave pakke", False))
    return ok, patterns, log


# 10. Report: code se banti hai, taaki item, tarikh aur number galat na hon
def report_agent(found, patterns, key=None, model=None):
    if not found:
        return "Chuni hui limit ke andar koi gadbad nahi mili."
    order = ["Paisa kam", "Stock kam", "Bill se kam maal"]
    groups = {}
    for f in found:
        groups.setdefault((f["kind"], f["item"]), []).append(f)
    lines = []
    for (kind, item), g in sorted(groups.items(), key=lambda x: order.index(x[0][0]) if x[0][0] in order else 9):
        days = ", ".join(f"{f['date']:%d %b}" if pd.notna(f["date"]) else f"row {f['row']}" for f in g)
        total = sum(abs(f["qty"]) for f in g)
        amount = f", kul ₹{total:,.0f}" if g[0]["money"] else (f", kul farq {total:g}" if total else "")
        lines.append(f"- **{item}: {kind}** ({len(g)} baar: {days}{amount}). {g[0]['fix']}.")
    return "\n".join(lines + [f"\n{p}." for p in patterns])


# Sawaal: AI/keyword sirf item aur gadbad ka type chunta hai; jawab code deta hai
def ask(q, found, items, key=None, model=None):
    words = {"Stock kam": ["stock"], "Paisa kam": ["paisa", "paise", "cash", "upi"],
             "Bill se kam maal": ["bill", "supplier"], "Double entry": ["double", "dobara"]}
    low = q.lower()
    item = next((i for i in items if str(i).lower() in low), None)
    kind = next((k for k, w in words.items() if any(x in low for x in w)), None)
    if key and not (item or kind):
        try:
            kinds = sorted({f["kind"] for f in found})
            t = llm(f'Sawaal: "{q}". Items: {list(map(str, items))}. Types: {kinds}. '
                    'Reply only JSON {"item": value or null, "kind": value or null, "all": true if it asks '
                    'for every problem, else false}.', key, model)
            j = json.loads(t[t.find("{"):t.rfind("}") + 1])
            item = next((i for i in items if str(i) == j.get("item")), None)
            kind = j.get("kind") if j.get("kind") in kinds else None
            if j.get("all"):
                return report_agent(found, [])
        except Exception:
            pass
    if not (item or kind) and not any(w in low for w in ["sab", "kul", "all", "gadbad"]):
        return "Sawaal samajh nahi aaya. Item ya gadbad likho, jaise: Tel mein kya gadbad hai?"
    hits = [f for f in found if (item is None or f["item"] == item) and (kind is None or f["kind"] == kind)]
    return report_agent(hits, []) if hits else "Is sawaal se juda koi mamla nahi mila."


# Chat: key ho to AI se baatcheet (sirf jaanch ke facts par), warna simple jawab
def chat(history, found, items, key=None, model=None):
    q = history[-1][1]
    if not key:
        return ask(q, found, items)
    facts = "\n".join(f"- {f['date']}, {f['item']}: {f['kind']}, {f['proof']}. Check: {f['fix']}"
                      for f in found[:50]) or "Koi gadbad nahi mili."
    talk = "\n".join(f"{who}: {text}" for who, text in history[-6:])
    system = ("Tum ek dostana AI sahayak ho. Aasaan Hinglish mein chhota jawab do. Aam sawaal (dukaan, "
              "stock sambhalna, hisaab) pe apni jaankari se madad karo. Is dukaan ke data ke baare mein "
              "sirf neeche ke facts use karo; jo facts mein nahi, saaf bolo pata nahi. Kisi pe ilzaam mat lagao.\n"
              f"Items: {items}\nFacts:\n{facts}")
    try:
        return llm(talk, key, model, system)
    except Exception as e:
        return f"AI se jawab nahi aaya ({type(e).__name__}).\n\n" + ask(q, found, items)


def sample():
    rng = np.random.default_rng(7)
    rows = []
    for item, rate, stock in [("Chawal", 60, 500), ("Tel", 150, 300), ("Cheeni", 45, 400)]:
        for n in range(30):
            sold = int(rng.integers(20, 31))
            got = 200 if n % 8 == 4 else 0
            billed, closing = got, stock + got - sold
            money = sold * rate
            if item == "Tel" and n in (9, 17, 25): closing -= 14          # stock kam
            if item == "Chawal" and n == 12: billed = got + 20            # kam delivery
            if item == "Cheeni" and n == 20: money -= 600                 # paisa kam
            rows.append(dict(date=str((pd.Timestamp("2026-11-01") + pd.Timedelta(days=n)).date()), item=item,
                             opening=stock, received=got, billed=billed, sold=sold, closing=closing,
                             rate=rate, cash=money // 2, upi=money - money // 2))
            stock = closing
    rows.append(dict(rows[5]))                                             # double entry
    return pd.DataFrame(rows)
