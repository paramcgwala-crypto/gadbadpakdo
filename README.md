# GadbadPakdo

Find stock, cash and data entry mismatches in a local business's records, with row-level proof.

**Live demo:** https://gadbadpakdo.streamlit.app/

## The problem

Small businesses often match stock, supplier bills and daily cash by hand. A shortage can go unnoticed, and finding the exact day and item takes time.

## What it does

- Upload CSV, XLSX, XLS, XLSB or ODS files and confirm the column mapping
- Checks stock balance, short deliveries, cash/UPI gaps, unusual sales and entry errors
- Shows the date, item, calculation and file row for each mismatch
- Chat about the findings (with a Groq API key)
- Download the report as CSV, or share a text summary through WhatsApp or Gmail

## Try it

1. Open the live demo and turn on **Sample kirana data dekho**.
2. To use AI features, paste your own Groq API key in the sidebar.

## How it works

The pipeline has 10 named steps ("agents"):

| Step       | Role                                           | Type                |
| ---------- | ---------------------------------------------- | ------------------- |
| Column     | Maps file columns                              | Rules, LLM fallback |
| Head       | Starts the checks                              | Rules               |
| Maal-aavak | Bill vs received quantity                      | Rules               |
| Sale       | Unusual sales                                  | Rules               |
| Stock      | Expected vs counted stock                      | Rules               |
| Cash       | Sale amount vs cash + UPI                      | Rules               |
| Entry      | Missing, duplicate and broken entries          | Rules               |
| Pattern    | Repeated item, shift or supplier               | Rules               |
| Checker    | Keeps findings that have a valid row and proof | Rules               |
| Report     | Writes the summary                             | Rules               |

The mismatch checks are deterministic code. The LLM is used for column mapping (when needed) and chat.

## Data format

One row per day per item (or per shift).

- Required: `date, item, opening, received, sold, closing`
- Optional: `billed, rate, cash, upi, shift, supplier`

## Testing

On a self-built sample dataset with 6 planted errors, all 6 were detected. This is a small synthetic test, not a measure of accuracy on real business data.

## Run locally

```bash
pip install -r requirements.txt
python -m streamlit run app.py
```

## Privacy

With AI turned on, column names, chat messages, item names and finding details are sent to Groq. Do not upload real business data to the public demo without the owner's permission.

## Limitations

- No photo or PDF upload yet
- No raw material to finished goods ratio for factories
- A mismatch is a lead to check, not proof of wrongdoing

## Tech stack

Python, pandas, NumPy, Streamlit, Plotly, Groq LLM
