import os
import requests

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
GEMINI_KEY = os.environ["GEMINI_API_KEY"]

def get_klines(symbol="BTCUSDT", interval="4h", limit=30):
    url = "https://data-api.binance.vision/api/v3/klines"

    resp = requests.get(url, params={"symbol": symbol, "interval": interval, "limit": limit}, timeout=15)
    resp.raise_for_status()
    return [
        {"o": float(k[1]), "h": float(k[2]), "l": float(k[3]), "c": float(k[4]), "v": float(k[5])}
        for k in resp.json()
    ]

def analyze_with_gemini(d1_data, h4_data, h1_data):
    prompt = f"""
Tu ek sharp crypto price-action aur liquidity analyst hai. Niche BTCUSDT ka pichla data diya hai (oldest to latest).
Iske basis par bata aaj price kaise perform kar sakta hai:
1. Overall Bias (Bullish / Bearish / Range-bound) & reason
2. Key Support / Demand levels aur Resistance / Supply levels (exact price zones)
3. Liquidity sweeps / breakouts ka scenario (agar upar sweep kare toh kya, niche sweep kare toh kya)
4. Trade invalidation level

Keep it crisp, structured, and easy to read on mobile. No financial advice disclaimer fluff.

1D Candles (last 10): {d1_data[-10:]}
4H Candles (last 20): {h4_data[-20:]}
1H Candles (last 24): {h1_data[-24:]}
"""
    url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-4-hydrogen:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": GEMINI_KEY,
    }
    resp = requests.post(url, headers=headers, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    return data["candidates"][0]["content"]["parts"][0]["text"]

def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    for i in range(0, len(text), 4000):
        resp = requests.post(url, json={"chat_id": CHAT_ID, "text": text[i:i+4000]}, timeout=15)
        resp.raise_for_status()

def main():
    d1 = get_klines("BTCUSDT", "1d", 15)
    h4 = get_klines("BTCUSDT", "4h", 30)
    h1 = get_klines("BTCUSDT", "1h", 36)
    report = analyze_with_gemini(d1, h4, h1)
    send_telegram("📊 BTCUSD Morning Market Outlook\n\n" + report)

if __name__ == "__main__":
    main()
