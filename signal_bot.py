import os
import json
import urllib.request

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
TELEGRAM_CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]

SYMBOL = "BTCUSDT"
TV_SYMBOL = "BINANCE:BTCUSDT"
GEMINI_MODEL = "gemini-3.8-flash"

# --- BUDGET AT RISK RULES MO ---
BUDGET_USD = 500          # Total trading budget mo (USD)
MAX_RISK_PCT = 0.01       # 1% Risk Rule (Max loss bawat trade)
RISK_REWARD_1 = 2.0       # TP1 = 1:2 Risk-to-Reward
RISK_REWARD_2 = 3.0       # TP2 = 1:3 Risk-to-Reward
ATR_MULTIPLIER = 1.5      # Stop-Loss distance base sa 14-day ATR


def get_market_data():
    url = f"https://api.binance.com/api/v3/klines?symbol={SYMBOL}&interval=1d&limit=100"
    with urllib.request.urlopen(url, timeout=30) as r:
        data = json.loads(r.read().decode())

    highs = [float(c[2]) for c in data]
    lows = [float(c[3]) for c in data]
    closes = [float(c[4]) for c in data]

    price = closes[-1]
    ma100 = sum(closes) / len(closes)

    support_30d = min(lows[-30:])
    resistance_30d = max(highs[-30:])

    trs = []
    for i in range(-14, 0):
        high = highs[i]
        low = lows[i]
        prev_close = closes[i - 1]
        tr = max(high - low, abs(high - prev_close), abs(low - prev_close))
        trs.append(tr)
    atr_14 = sum(trs) / len(trs)

    return price, ma100, support_30d, resistance_30d, atr_14


def calculate_trade_plan(price, atr_14):
    max_loss_usd = BUDGET_USD * MAX_RISK_PCT
    entry = price
    stop_loss = entry - (atr_14 * ATR_MULTIPLIER)
    risk_per_unit = entry - stop_loss

    tp1 = entry + (risk_per_unit * RISK_REWARD_1)
    tp2 = entry + (risk_per_unit * RISK_REWARD_2)

    units_to_buy = max_loss_usd / risk_per_unit if risk_per_unit > 0 else 0
    position_value_usd = units_to_buy * entry

    if position_value_usd > BUDGET_USD:
        position_value_usd = BUDGET_USD
        units_to_buy = position_value_usd / entry

    return {
        "entry": entry,
        "stop_loss": stop_loss,
        "tp1": tp1,
        "tp2": tp2,
        "max_loss_usd": max_loss_usd,
        "units": units_to_buy,
        "position_usd": position_value_usd,
    }


def get_tradingview_news():
    url = f"https://news-headlines.tradingview.com/v2/headlines?client=overview&lang=en&symbol={TV_SYMBOL}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.loads(r.read().decode())
        items = data.get("items", [])[:5]
        if not items:
            return "Walang bagong news sa TradingView ngayon."
        return "\n".join(f"- {item.get('title', '')}" for item in items)
    except Exception as e:
        return f"Hindi makuha ang TradingView news: {e}"


def ask_gemini_claude_style(prompt):
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}"
    )
    system_instruction = (
        "Act as a calm, objective, disciplined Claude-style trading research analyst. "
        "No hype, no guaranteed-win claims, spot-only mindset, strict risk discipline. "
        "Write in short, clear Taglish (maximum 6 lines)."
    )
    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"parts": [{"text": prompt}]}],
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.loads(r.read().decode())
    return res["candidates"][0]["content"]["parts"][0]["text"]


def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": text}
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        r.read()


if __name__ == "__main__":
    price, ma100, support, resistance, atr = get_market_data()
    plan = calculate_trade_plan(price, atr)
    news = get_tradingview_news()

    trend = (
        "ABOVE 100-day MA (Bullish Trend)"
        if price > ma100
        else "BELOW 100-day MA (Bearish/Wait)"
    )

    prompt = (
        f"Pair: {SYMBOL}\n"
        f"Price: ${price:,.2f} | 100-day MA: ${ma100:,.2f} | Trend: {trend}\n"
        f"30d Support: ${support:,.2f} | 30d Resistance: ${resistance:,.2f}\n"
        f"Entry: ${plan['entry']:,.2f} | Stop-Loss: ${plan['stop_loss']:,.2f}\n"
        f"TP1 (1:2): ${plan['tp1']:,.2f} | TP2 (1:3): ${plan['tp2']:,.2f}\n"
        f"Latest TradingView News:\n{news}\n\n"
        "Give:\n"
        "1. News sentiment (Positive/Negative/Neutral)\n"
        "2. Clear stance (BUY WATCH / WAIT / AVOID)\n"
        "3. One practical risk or support/resistance note."
    )
    analysis = ask_gemini_claude_style(prompt)

    msg = (
        f"🚨 SIGNAL CHECK: {SYMBOL}\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"💰 Price: ${price:,.2f}\n"
        f"📈 100-day MA: ${ma100:,.2f}\n"
        f"🧭 Trend: {trend}\n"
        f"🧱 30d Support: ${support:,.2f}\n"
        f"🚧 30d Resistance: ${resistance:,.2f}\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"🎯 TRADE PLAN (Spot Only)\n"
        f"• Entry Point: ${plan['entry']:,.2f}\n"
        f"• Stop-Loss (SL): ${plan['stop_loss']:,.2f}\n"
        f"• Take-Profit 1 (1:2): ${plan['tp1']:,.2f}\n"
        f"• Take-Profit 2 (1:3): ${plan['tp2']:,.2f}\n"
        f"• Position Size: ${plan['position_usd']:,.2f} ({plan['units']:.6f} BTC)\n"
        f"• Max Loss (1% Rule): ${plan['max_loss_usd']:,.2f}\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"📰 TradingView News:\n{news}\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"🧠 Analyst Note:\n{analysis}"
    )
    send_telegram(msg)
    print("Signal sent to Telegram!")
