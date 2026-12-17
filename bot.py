import os
import time
import requests

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
GEMINI_KEY = os.environ["GEMINI_API_KEY"]

BINANCE_KLINES_URL = "https://data-api.binance.vision/api/v3/klines"
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-4-hydrogen:generateContent"
)


def get_closed_klines(symbol="BTCUSDT", interval="4h", limit=30):
    resp = requests.get(
        BINANCE_KLINES_URL,
        params={"symbol": symbol, "interval": interval, "limit": limit},
        timeout=(15, 30),
    )
    resp.raise_for_status()
    raw = resp.json()
    # Exclude the last candle because it is still forming and not yet closed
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


def compute_key_metrics(d1_data, h4_data, h1_data):
    prev_d1 = d1_data[-1] if d1_data else {}
    h4_slice = h4_data[-20:] if h4_data else []
    h1_slice = h1_data[-24:] if h1_data else []

    h4_high = max((c["h"] for c in h4_slice), default=None)
    h4_low = min((c["l"] for c in h4_slice), default=None)
    h1_high = max((c["h"] for c in h1_slice), default=None)
    h1_low = min((c["l"] for c in h1_slice), default=None)

    fib_07_from_low = None
    fib_07_from_high = None
    if h4_high is not None and h4_low is not None and h4_high > h4_low:
        rng = h4_high - h4_low
        # 0.7 retracement upward from range low and downward from range high
        fib_07_from_low = round(h4_low + 0.7 * rng, 2)
        fib_07_from_high = round(h4_high - 0.7 * rng, 2)

    return {
        "last_1h_close": h1_slice[-1]["c"] if h1_slice else None,
        "prev_1d_high": prev_d1.get("h"),
        "prev_1d_low": prev_d1.get("l"),
        "prev_1d_close": prev_d1.get("c"),
        "h4_20_high": h4_high,
        "h4_20_low": h4_low,
        "h1_24_high": h1_high,
        "h1_24_low": h1_low,
        "fib_07_up_from_4h_low": fib_07_from_low,
        "fib_07_down_from_4h_high": fib_07_from_high,
    }


def build_prompt(d1_data, h4_data, h1_data):
    metrics = compute_key_metrics(d1_data, h4_data, h1_data)

    return f"""Tu ek sharp BTCUSD price-action aur liquidity analyst hai.
Neeche sirf closed candles ka data aur Python se nikle exact reference levels diye gaye hain.
Inhi numbers ke aas-paas crisp, practical analysis likh. Koi extra intro/outro ya lamba paragraph mat likh.

Calculated Reference Metrics: {metrics}

1D Candles (last 10 closed): {d1_data[-10:]}
4H Candles (last 20 closed): {h4_data[-20:]}
1H Candles (last 24 closed): {h1_data[-24:]}

Har section ke beech ek khali line rakh taaki Telegram par clean spacing dikhe. Bilkul isi format mein likh:

📊 BTCUSD MARKET BRIEF

🕒 TIMEFRAME TRENDS
• 1D (HTF): [Trend + crisp reason]

• 4H (MTF): [Trend + crisp reason]

• 1H (LTF): [Trend + crisp reason]


🎯 IMPORTANT LEVELS
• Resistance / Supply: [Key levels/zones]

• Support / Demand: [Key levels/zones]

• Key Pivot / Invalidation: [Key invalidation level(s)]


🟢 BUY KAB SOCHNA HAI
• [Exact zone + confirmation like sweep/reclaim/close + target zone]


🔴 SELL KAB SOCHNA HAI
• [Exact zone + confirmation like sweep/rejection/breakdown + target zone]"""


def analyze_with_gemini(d1_data, h4_data, h1_data):
    prompt = build_prompt(d1_data, h4_data, h1_data)
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_KEY,
    }
    payload = {
        "contents": [{"parts": [{"text": prompt}]}]
    }

    last_err = None
    for attempt in range(3):
        try:
            resp = requests.post(
                GEMINI_URL,
                headers=headers,
                json=payload,
                timeout=(15, 75),
            )
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(5 * (attempt + 1))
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
            if attempt < 2:
                time.sleep(5 * (attempt + 1))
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
    d1 = get_closed_klines("BTCUSDT", "1d", 15)
    h4 = get_closed_klines("BTCUSDT", "4h", 30)
    h1 = get_closed_klines("BTCUSDT", "1h", 36)
    report = analyze_with_gemini(d1, h4, h1)
    send_telegram(report)


if __name__ == "__main__":
    main()
