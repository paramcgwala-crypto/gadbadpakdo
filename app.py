from urllib.parse import quote

import pandas as pd
import plotly.express as px
import streamlit as st
import engine

st.set_page_config(page_title="GadbadPakdo", page_icon="🔎", layout="wide")
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Hind:wght@400;500;700&display=swap');
html, body, [class*="st-"]:not([data-testid="stIconMaterial"]):not(span) {font-family:'Hind',sans-serif}
.head{background:#1f2a5c;color:#fff;padding:22px 26px;border-left:10px solid #d7263d;border-radius:4px}
.head h1{color:#fff;margin:0;padding:0}
[data-testid="stMetric"]{border-top:3px solid #1f2a5c;background:#fff;padding:12px}
.ag{border-bottom:1px solid #cfd6ea;padding:6px 0;color:#17203f}
</style><div class="head"><h1>GadbadPakdo <small style="font-size:1rem">Version 2</small></h1>Maal aur paise ka milaan, saboot ke saath</div>""",
            unsafe_allow_html=True)


def secret(k, default=None):
    try:
        return st.secrets[k]
    except Exception:
        return default


KEY, MODEL = secret("GROQ_API_KEY"), secret("GROQ_MODEL", "openai/gpt-oss-120b")

with st.sidebar:
    st.header("Data daalo")
    file = st.file_uploader("Excel ya CSV", type=["csv", "xlsx", "xlsb", "xls", "ods"])
    demo = st.toggle("Sample kirana data dekho", value=False)
    st.header("Alert ki limit")
    pct = st.slider("Kitne % farq tak theek", 0.0, 10.0, 1.0, 0.5)
    min_qty = st.number_input("Kam se kam maal ka farq", 0.0, value=2.0)
    min_cash = st.number_input("Kam se kam paise ka farq (₹)", 0.0, value=100.0)
    st.header("AI madad")
    typed = st.text_input("Groq API key", type="password", placeholder="gsk_...",
                          help="console.groq.com pe free key banao. App ise file mein save nahi karta.")
    KEY = typed.strip() or KEY
    use_ai = st.toggle("AI madad (Groq)", value=bool(KEY), disabled=not KEY)
key = KEY if use_ai else None

try:
    if file:
        if file.name.lower().endswith(".csv"):
            raw = pd.read_csv(file)
        else:
            book = pd.ExcelFile(file, engine="calamine")
            raw = book.parse(st.sidebar.selectbox("Sheet", book.sheet_names))
    elif demo:
        raw = engine.sample()
    else:
        st.info("Baayi taraf file daalo, ya sample data on karo. Zaroori: date, item, opening, received, sold, closing.")
        st.download_button("Sample CSV download karo", engine.sample().to_csv(index=False), "sample_kirana.csv")
        st.stop()
    if raw.empty:
        st.warning("File mein koi row nahi hai."); st.stop()
    raw.columns = raw.columns.astype(str)
except Exception as e:
    st.error(f"File padh nahi paaye. Pehli row mein column ke naam rakho. ({e})"); st.stop()

sig = f"{file.file_id}-{raw.columns.tolist()}" if file else "demo"
if st.session_state.get("sig") != sig:
    st.session_state.sig = sig
    st.session_state.auto = engine.column_agent(list(raw.columns), key, MODEL)

with st.expander("Columns check karo", expanded=bool(file)):
    st.dataframe(raw.head(5), hide_index=True)
    opts, mapping, grid = [None] + list(raw.columns), {}, st.columns(4)
    for i, (f, (need, _)) in enumerate(engine.FIELDS.items()):
        mapping[f] = grid[i % 4].selectbox(f + (" *" if need else ""), opts,
            index=opts.index(st.session_state.auto.get(f)), format_func=lambda x: x or "nahi hai", key=f"{sig}{f}")

missing = [f for f, (need, _) in engine.FIELDS.items() if need and not mapping[f]]
if missing:
    st.warning("Ye columns chuno: " + ", ".join(missing)); st.stop()
if not st.checkbox("Columns sahi hain, jaanch karo", value=demo and not file, key=f"ok{sig}"):
    st.stop()

try:
    data = engine.prepare(raw, mapping)
    with st.spinner("10 agents jaanch rahe hain"):
        found, patterns, log = engine.run(data, pct, min_qty, min_cash)
except Exception as e:
    st.error(f"Jaanch ruk gayi: {e}"); st.stop()

df = pd.DataFrame(found)
count = lambda k: int((df["kind"] == k).sum()) if found else 0
a, b, c, d = st.columns(4)
a.metric("Kul mamle", len(found))
b.metric("Stock kam (maatra)", f"{-df[df.kind == 'Stock kam'].qty.sum():g}" if found else "0")
c.metric("Paisa kam", f"₹{-df[df.kind == 'Paisa kam'].qty.sum():,.0f}" if found else "₹0")
d.metric("Entry ki dikkat", int((df.agent == "Entry").sum()) if found else 0)

t0, t1, t2, t3 = st.tabs(["💬 Agent se baat", "Saboot", "Graph", "Agents"])
with t0:
    chat = st.session_state.setdefault(f"chat{sig}", [])
    box = st.container()
    with box:
        if not chat:
            st.chat_message("assistant").write("Item ya gadbad ke baare mein poochho, jaise: paisa kahan kam hai?")
        for who, text in chat:
            st.chat_message(who).markdown(text)
q = st.chat_input("Agent se poochho...")
if q:
    chat.append(("user", q))
    chat.append(("assistant", engine.chat(chat, found, data["item"].dropna().astype(str).unique().tolist(), key, MODEL)))
    st.rerun()
with t1:
    for p in patterns:
        st.warning(p)
    if found:
        view = df[["date", "item", "kind", "qty", "proof", "fix", "row"]].sort_values("date")
        view["date"] = view["date"].dt.date
        view.columns = ["Tarikh", "Item", "Gadbad", "Farq", "Saboot", "Ab ye check karo", "File row"]
        st.dataframe(view, hide_index=True, width="stretch")
        st.download_button("Report CSV download karo", view.to_csv(index=False), "gadbad_report.csv")
    else:
        st.success("Is limit pe koi gadbad nahi mili.")
    text = engine.report_agent(found, patterns).replace("**", "")
    if len(text) > 1500:  # lamba link browser mein toot sakta hai
        text = text[:1500] + "...\n(Poori report CSV mein hai)"
    body = quote("GadbadPakdo report\n\n" + text)
    s1, s2, _ = st.columns([1, 1, 3])
    s1.link_button("WhatsApp pe bhejo", f"https://wa.me/?text={body}")
    s2.link_button("Gmail se bhejo", f"https://mail.google.com/mail/?view=cm&fs=1&su=GadbadPakdo%20report&body={body}")
    if st.button("Saar report banao"):
        st.markdown(engine.report_agent(found, patterns, key, MODEL))
with t2:
    if found:
        g = df.groupby(["item", "kind"], as_index=False).size()
        st.plotly_chart(px.bar(g, x="item", y="size", color="kind", labels={"size": "Mamle"}), width="stretch")
with t3:
    steps = [("Column", "Columns pehchaane, aapne confirm kiye", False)] + log + [("Report", "Button dabane pe", False)]
    for n, (name, note, skip) in enumerate(steps, 1):
        st.markdown(f"<div class='ag'>{'⏭️' if skip else '✅'} <b>{n}. {name}</b>: {note}</div>", unsafe_allow_html=True)
