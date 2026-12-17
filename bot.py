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
        timeout=15,
    )
    resp.raise_for_status()
    raw = resp.json()
    # Last candle is currently forming, so exclude it for cleaner closes/levels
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


def build_prompt(d1_data, h4_data, h1_data):
    last_1h_close = h1_data[-1]["c"] if h1_data else None
    prev_day = d1_data[-1] if d1_data else None

    return f"""Tu ek sharp BTCUSD price-action aur liquidity analyst hai.
Neeche closed candles ka data diya hai (oldest to latest).
Last closed 1H price: {last_1h_close}
Previous closed 1D candle: {prev_day}

1D Candles (last 10 closed): {d1_data[-10:]}
4H Candles (last 20 closed): {h4_data[-20:]}
1H Candles (last 24 closed): {h1_data[-24:]}

Sirf neeche diye gaye structure aur exact formatting mein report likh.
Har section ke beech ek khali line rakh taaki mobile par bilkul chipka-chipka na lage aur visually clean dikhe.
Koi lamba essay, disclaimer ya extra bakwas mat likh.

📊 BTCUSD MARKET BRIEF

🕒 TIMEFRAME TRENDS
• 1D (HTF): [Trend + 1 chhoti line reason]

• 4H (MTF): [Trend + 1 chhoti line reason]

• 1H (LTF): [Trend + 1 chhoti line reason]


🎯 IMPORTANT LEVELS
• Resistance / Supply: [Exact price zones]

• Support / Demand: [Exact price zones]

• Key Pivot / Invalidation: [Exact price level(s)]


🟢 BUY KAB SOCHNA HAI
• [Exact level/zone + confirmation jaise sweep/reclaim/candle close + target zone]


🔴 SELL KAB SOCHNA HAI
• [Exact level/zone + confirmation jaise rejection/sweep/breakdown + target zone]"""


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
                timeout=30,
            )
            if resp.status_code == 503 and attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            resp.raise_for_status()
            data = resp.json()
            return data["candidates"][0]["content"]["parts"][0]["text"].strip()
        except requests.exceptions.RequestException as exc:
            last_err = exc
            if attempt < 2:
                time.sleep(3 * (attempt + 1))
                continue
            raise last_err


def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    for i in range(0, len(text), 4000):
        resp = requests.post(
            url,
            json={"chat_id": CHAT_ID, "text": text[i : i + 4000]},
            timeout=15,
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
