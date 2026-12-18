import os
import sys
import time
from datetime import datetime, timedelta, timezone
import requests

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
GEMINI_KEY = os.environ["GEMINI_API_KEY"]

BINANCE_KLINES_URL = "https://data-api.binance.vision/api/v3/klines"
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-4-hydrogen:generateContent"
)

IST = timezone(timedelta(hours=5, minutes=30))


def get_closed_klines(symbol="BTCUSDT", interval="1h", limit=36):
    resp = requests.get(
        BINANCE_KLINES_URL,
        params={"symbol": symbol, "interval": interval, "limit": limit},
        timeout=(15, 30),
    )
    resp.raise_for_status()
    raw = resp.json()
    closed = raw[:-1] if len(raw) > 1 else raw
    return [
        {
            "o": round(float(k[1]), 2),
            "h": round(float(k[2]), 2),
            "l": round(float(k[3]), 2),
            "c": round(float(k[4]), 2),
            "v": round(float(k[5]), 2),
        }
        for k in closed
    ]


def compute_metrics(d1_data, h4_data, h1_data, now_ist):
    prev_d1 = d1_data[-1] if d1_data else {}
    prev_day_date = (now_ist - timedelta(days=1)).strftime("%d %b %Y (%a)")

    h4_slice = h4_data[-20:] if h4_data else []
    h1_slice = h1_data[-24:] if h1_data else []

    h4_high = max((c["h"] for c in h4_slice), default=None)
    h4_low = min((c["l"] for c in h4_slice), default=None)
    h1_high = max((c["h"] for c in h1_slice), default=None)
    h1_low = min((c["l"] for c in h1_slice), default=None)

    prev_open = prev_d1.get("o")
    prev_close = prev_d1.get("c")
    prev_change_pct = None
    if prev_open and prev_close:
        prev_change_pct = round(((prev_close - prev_open) / prev_open) * 100, 2)

    fib_07_up = None
    fib_07_down = None
    if h4_high is not None and h4_low is not None and h4_high > h4_low:
        rng = h4_high - h4_low
        fib_07_up = round(h4_low + 0.7 * rng, 2)
        fib_07_down = round(h4_high - 0.7 * rng, 2)

    return {
        "valid_as_of_ist": now_ist.strftime("%d %b %Y, %I:%M %p IST"),
        "prev_day_date": prev_day_date,
        "current_closed_1h_price": h1_slice[-1]["c"] if h1_slice else None,
        "prev_d1": {
            "open": prev_open,
            "high": prev_d1.get("h"),
            "low": prev_d1.get("l"),
            "close": prev_close,
            "change_pct": prev_change_pct,
        },
        "h4_20_high": h4_high,
        "h4_20_low": h4_low,
        "h1_24_high": h1_high,
        "h1_24_low": h1_low,
        "fib_07_up_from_4h_low": fib_07_up,
        "fib_07_down_from_4h_high": fib_07_down,
    }


def build_prompt(mode, d1_data, h4_data, h1_data, now_ist):
    metrics = compute_metrics(d1_data, h4_data, h1_data, now_ist)
    valid_str = metrics["valid_as_of_ist"]
    prev_date = metrics["prev_day_date"]

    if mode == "pre":
        return f"""Tu ek sharp BTCUSD market analyst hai.
Neeche diye gaye closed data ke basis pe sirf previous day ({prev_date}) ka performance aur aaj ke session ke liye clean pre-brief likh.
Har section ke beech ek khali line rakh. Extra bakwas mat likh.

Metrics: {metrics}
1D Candles (last 7 closed): {d1_data[-7:]}
4H Candles (last 12 closed): {h4_data[-12:]}

Bilkul isi format mein likh:

🌅 BTCUSD PRE-SESSION BRIEF
• Previous Day Date: {prev_date}
• Valid as of: {valid_str}


📉 PREVIOUS DAY PERFORMANCE ({prev_date})
• Open / High / Low / Close: [Exact numbers + % move]
• Verdict: [Bullish / Bearish / Range-bound + 1 line reason]


🧱 MAIN 4H & 1H LEVELS (Carry-Forward)
• Resistance (4H / 1H): [Key levels]
• Support (4H / 1H): [Key levels]


🎯 Aaj Ka Focus
• [Kis side ka sweep/reaction dekhna hai aur kya avoid karna hai]"""

    return f"""Tu ek strict, no-nonsense BTCUSD session trader/analyst hai.
Rule: Sirf wahi trade setup "TRADE LO" ya "WORTH IT" maana jayega jiska Risk:Reward KAM SE KAM 1:1.5 ho.
Agar 1:1.5 RR clean nahi ban raha ya price mid-range/choppy hai, toh saaf "NO TRADE" bol.
Har section ke beech ek khali line rakh. Extra bakwas mat likh.

Metrics: {metrics}
4H Candles (last 16 closed): {h4_data[-16:]}
1H Candles (last 20 closed): {h1_data[-20:]}

Bilkul isi format mein likh:

⚡ BTCUSD SESSION BRIEF
• Valid as of: {valid_str}
• Current Price (Last 1H Close): [Exact price]


🧱 MAIN SUPPORT & RESISTANCE (MAX 4H & 1H)
• 4H Resistance / Support: [Main R]  |  [Main S]
• 1H Resistance / Support: [Main R]  |  [Main S]


🧭 SESSION DECISION
• Trade Leni Hai?: [YES (min 1:1.5 RR) / NO TRADE]
• Direction: [BUY / SELL / WAIT]
• Kab & Kaise Leni Hai: [Exact trigger — sweep, reclaim, rejection, 1H close]


📐 TRADE PLAN (ONLY IF RR >= 1:1.5)
• Entry Zone: [Exact price/zone]
• Stop-Loss (SL): [Exact price]
• Target (TG): [Exact price — verify RR >= 1:1.5]
• Est. RR: [e.g. 1:1.8 ya N/A]


⚖️ FINAL VERDICT
• [WORTH IT / NOT WORTH IT] — [1-2 line exact reason]"""


def analyze_with_gemini(mode, d1_data, h4_data, h1_data, now_ist):
    prompt = build_prompt(mode, d1_data, h4_data, h1_data, now_ist)
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_KEY,
    }
    payload = {"contents": [{"parts": [{"text": prompt}]}]}

    last_err = None
    for attempt in range(4):
        try:
            resp = requests.post(
                GEMINI_URL,
                headers=headers,
                json=payload,
                timeout=(15, 75),
            )
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                time.sleep(6 * (attempt + 1))
                continue
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates") or []
            parts = candidates[0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts).strip()
            if not text:
                raise ValueError("Empty text response from Gemini")
            return text
        except (requests.exceptions.RequestException, KeyError, IndexError, ValueError) as exc:
            last_err = exc
            if attempt < 3:
                time.sleep(6 * (attempt + 1))
                continue
            raise last_err


def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    for i in range(0, len(text), 4000):
        resp = requests.post(
            url,
            json={"chat_id": CHAT_ID, "text": text[i : i + 4000]},
            timeout=(15, 25),
        )
        resp.raise_for_status()


def main():
    mode = os.environ.get("BOT_MODE", "session").strip().lower()
    if len(sys.argv) > 1:
        mode = sys.argv[1].strip().lower()
    if mode not in ("pre", "session"):
        mode = "session"

    now_ist = datetime.now(IST)
    d1 = get_closed_klines("BTCUSDT", "1d", 10)
    h4 = get_closed_klines("BTCUSDT", "4h", 24)
    h1 = get_closed_klines("BTCUSDT", "1h", 30)

    report = analyze_with_gemini(mode, d1, h4, h1, now_ist)
    send_telegram(report)


if __name__ == "__main__":
    main()
