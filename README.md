# GadbadPakdo
Maal aur paise ke hisaab mein gadbad pakadne wala multi-agent app.

## Chalao
    pip install -r requirements.txt
    streamlit run app.py

## AI (optional)
`.streamlit/secrets.toml` banao (GitHub pe mat daalo):

    GROQ_API_KEY = "apni_key"
    GROQ_MODEL = "openai/gpt-oss-120b"

## 10 agents
Column, Head, Maal-aavak, Sale, Stock, Cash, Entry, Pattern, Checker, Report.
Imaandari se: LLM sirf Column (zaroorat ho tab) mein hai. Report samet baaki sab rule-based code hain.

## Data
Ek row = ek din, ek item (ya ek shift). Zaroori: date, item, opening, received, sold, closing.
Optional: billed, rate, cash, upi, shift, supplier. rate aur cash/upi usi row ki sale ke hon.

## Deploy
GitHub pe push karo, share.streamlit.io pe app.py chuno, secrets wahan daalo.
Public app pe login ke bina asli business data mat daalo.
