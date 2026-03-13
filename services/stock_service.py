import json
import httpx
import yfinance as yf
from fastapi import HTTPException
from dotenv import load_dotenv
import os

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "llama-3.3-70b-versatile"

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_stock_data",
            "description": "Obtiene precio actual, datos fundamentales y métricas de volatilidad histórica.",
            "parameters": {
                "type": "object",
                "properties": {
                    "ticker": {"type": "string"}
                },
                "required": ["ticker"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_options_data",
            "description": "Obtiene open interest, volatilidad implícita de calls y puts para los strikes más importantes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "ticker": {"type": "string"}
                },
                "required": ["ticker"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_support_resistance",
            "description": "Calcula niveles de soporte y resistencia con medias móviles.",
            "parameters": {
                "type": "object",
                "properties": {
                    "ticker": {"type": "string"}
                },
                "required": ["ticker"]
            }
        }
    }
]


def get_stock_data(ticker: str) -> dict:
    try:
        stock = yf.Ticker(ticker.upper())
        info  = stock.info
        hist  = stock.history(period="30d")

        closes = hist["Close"].tolist() if not hist.empty else []
        vols   = hist["Volume"].tolist() if not hist.empty else []

        change_7d  = round(((closes[-1] - closes[-7])  / closes[-7])  * 100, 2) if len(closes) >= 7 else None
        change_30d = round(((closes[-1] - closes[0])   / closes[0])   * 100, 2) if len(closes) >= 2 else None
        avg_vol    = round(sum(vols) / len(vols)) if vols else None

        hist_vol = None
        if len(closes) >= 2:
            returns  = [(closes[i] - closes[i-1]) / closes[i-1] for i in range(1, len(closes))]
            avg_r    = sum(returns) / len(returns)
            variance = sum((r - avg_r) ** 2 for r in returns) / len(returns)
            hist_vol = round((variance ** 0.5) * (252 ** 0.5) * 100, 2)

        return {
            "ticker": ticker.upper(),
            "company_name": info.get("longName", ticker),
            "sector": info.get("sector"),
            "current_price": info.get("currentPrice") or info.get("regularMarketPrice"),
            "previous_close": info.get("previousClose"),
            "day_high": info.get("dayHigh"),
            "day_low": info.get("dayLow"),
            "week_52_high": info.get("fiftyTwoWeekHigh"),
            "week_52_low": info.get("fiftyTwoWeekLow"),
            "volume": info.get("volume"),
            "avg_volume_30d": avg_vol,
            "market_cap": info.get("marketCap"),
            "pe_ratio": info.get("trailingPE"),
            "forward_pe": info.get("forwardPE"),
            "eps": info.get("trailingEps"),
            "beta": info.get("beta"),
            "analyst_target": info.get("targetMeanPrice"),
            "analyst_low": info.get("targetLowPrice"),
            "analyst_high": info.get("targetHighPrice"),
            "change_7d_pct": change_7d,
            "change_30d_pct": change_30d,
            "historical_volatility_pct": hist_vol,
        }
    except Exception as e:
        return {"error": str(e)}


def get_options_data(ticker: str) -> dict:
    try:
        stock = yf.Ticker(ticker.upper())
        current_price = stock.info.get("currentPrice") or stock.info.get("regularMarketPrice", 0)
        expirations = stock.options
        if not expirations:
            return {"error": "No hay datos de opciones disponibles"}

        def process_chain(exp):
            chain  = stock.option_chain(exp)
            calls  = chain.calls
            puts   = chain.puts
            margin = current_price * 0.15

            calls_near = calls[(calls["strike"] >= current_price - margin) & (calls["strike"] <= current_price + margin)].nlargest(5, "openInterest")
            puts_near  = puts[(puts["strike"]   >= current_price - margin) & (puts["strike"]  <= current_price + margin)].nlargest(5, "openInterest")

            total_call_oi = int(calls["openInterest"].sum())
            total_put_oi  = int(puts["openInterest"].sum())
            pcr = round(total_put_oi / total_call_oi, 3) if total_call_oi > 0 else None

            atm_calls = calls[(calls["strike"] - current_price).abs() < current_price * 0.03]
            atm_puts  = puts[(puts["strike"]   - current_price).abs() < current_price * 0.03]
            iv_calls  = round(float(atm_calls["impliedVolatility"].mean()) * 100, 2) if not atm_calls.empty else None
            iv_puts   = round(float(atm_puts["impliedVolatility"].mean())  * 100, 2) if not atm_puts.empty  else None

            def rows(df):
                result = []
                for _, r in df.iterrows():
                    result.append({
                        "strike": round(r["strike"], 2),
                        "open_interest": int(r["openInterest"]) if r["openInterest"] == r["openInterest"] else 0,
                        "iv_pct": round(float(r["impliedVolatility"]) * 100, 2) if r["impliedVolatility"] == r["impliedVolatility"] else None,
                        "last_price": round(r["lastPrice"], 2) if r["lastPrice"] == r["lastPrice"] else None,
                        "volume": int(r["volume"]) if r["volume"] == r["volume"] else 0,
                    })
                return result

            return {
                "expiration": exp,
                "total_call_oi": total_call_oi,
                "total_put_oi": total_put_oi,
                "put_call_ratio": pcr,
                "iv_atm_calls_pct": iv_calls,
                "iv_atm_puts_pct": iv_puts,
                "top_calls": rows(calls_near),
                "top_puts": rows(puts_near),
            }

        result = {
            "ticker": ticker.upper(),
            "current_price": round(current_price, 2),
            "nearest_expiration": process_chain(expirations[0]),
        }
        if len(expirations) > 1:
            result["next_expiration"] = process_chain(expirations[1])
        return result

    except Exception as e:
        return {"error": str(e)}


def get_support_resistance(ticker: str) -> dict:
    try:
        stock   = yf.Ticker(ticker.upper())
        hist_90 = stock.history(period="90d")
        hist_1y = stock.history(period="1y")
        current = float(hist_90["Close"].iloc[-1])

        def find_levels(hist):
            highs = hist["High"].tolist()
            lows  = hist["Low"].tolist()
            resistances, supports = [], []
            for i in range(2, len(highs) - 2):
                if highs[i] > highs[i-1] and highs[i] > highs[i-2] and highs[i] > highs[i+1] and highs[i] > highs[i+2]:
                    resistances.append(round(highs[i], 2))
                if lows[i] < lows[i-1] and lows[i] < lows[i-2] and lows[i] < lows[i+1] and lows[i] < lows[i+2]:
                    supports.append(round(lows[i], 2))

            def cluster(levels, tol=0.012):
                if not levels: return []
                levels = sorted(set(levels))
                out = [levels[0]]
                for lvl in levels[1:]:
                    if abs(lvl - out[-1]) / out[-1] > tol:
                        out.append(lvl)
                return out

            return {
                "resistances": sorted([r for r in cluster(resistances) if r > current])[:5],
                "supports":    sorted([s for s in cluster(supports)    if s < current], reverse=True)[:5],
            }

        closes_90 = hist_90["Close"].tolist()
        closes_1y = hist_1y["Close"].tolist()
        ma20  = round(sum(closes_90[-20:])  / 20,  2) if len(closes_90) >= 20  else None
        ma50  = round(sum(closes_1y[-50:])  / 50,  2) if len(closes_1y) >= 50  else None
        ma200 = round(sum(closes_1y[-200:]) / 200, 2) if len(closes_1y) >= 200 else None

        levels_90 = find_levels(hist_90)
        levels_1y = find_levels(hist_1y)

        return {
            "ticker": ticker.upper(),
            "current_price": round(current, 2),
            "moving_averages": {"MA20": ma20, "MA50": ma50, "MA200": ma200},
            "resistances_90d": levels_90["resistances"],
            "supports_90d":    levels_90["supports"],
            "resistances_1y":  levels_1y["resistances"],
            "supports_1y":     levels_1y["supports"],
            "week_52_high": round(float(hist_1y["High"].max()), 2),
            "week_52_low":  round(float(hist_1y["Low"].min()),  2),
        }

    except Exception as e:
        return {"error": str(e)}


def handle_tool(name: str, args: dict) -> str:
    if name == "get_stock_data":         return json.dumps(get_stock_data(**args))
    if name == "get_options_data":       return json.dumps(get_options_data(**args))
    if name == "get_support_resistance": return json.dumps(get_support_resistance(**args))
    return json.dumps({"error": "Herramienta desconocida"})


def build_prompt(ticker: str) -> str:
    return f"""Eres un analista institucional experto en opciones y análisis técnico con 20+ años de experiencia en Wall Street.
Analiza {ticker.upper()} de forma exhaustiva usando las tres herramientas disponibles.

PASOS OBLIGATORIOS:
1. get_stock_data — datos de precio, fundamentales y volatilidad histórica
2. get_options_data — open interest, IV de calls y puts
3. get_support_resistance — soportes, resistencias y medias móviles

Devuelve SOLO un JSON con esta estructura exacta — sin markdown ni texto adicional:

{{
  "ticker": "string",
  "company_name": "string",
  "sector": "string o null",
  "current_price": number,
  "signal": "COMPRAR" o "VENDER" o "MANTENER",
  "confidence": number 0-100,
  "reasoning": "Análisis profesional 3-4 oraciones integrando opciones, técnico y fundamental",
  "options_strategy": "Estrategia concreta recomendada ej: Bull Call Spread, Covered Call, Protective Put, Straddle, etc.",
  "price_action": {{
    "change_7d_pct": number,
    "change_30d_pct": number,
    "vs_52w_high_pct": number,
    "vs_52w_low_pct": number,
    "beta": number o null,
    "avg_volume_30d": number o null
  }},
  "options_analysis": {{
    "nearest_expiration": "string",
    "iv_atm_calls_pct": number o null,
    "iv_atm_puts_pct": number o null,
    "historical_volatility_pct": number o null,
    "iv_vs_hv": "ALTA" o "NORMAL" o "BAJA",
    "total_call_oi": number,
    "total_put_oi": number,
    "put_call_ratio": number,
    "market_sentiment": "ALCISTA" o "BAJISTA" o "NEUTRO",
    "top_calls": [{{"strike": number, "open_interest": number, "iv_pct": number}}],
    "top_puts": [{{"strike": number, "open_interest": number, "iv_pct": number}}]
  }},
  "technical_levels": {{
    "moving_averages": {{"MA20": number, "MA50": number, "MA200": number}},
    "resistances": [number],
    "supports": [number],
    "week_52_high": number,
    "week_52_low": number
  }},
  "fundamentals": {{
    "pe_ratio": number o null,
    "forward_pe": number o null,
    "eps": number o null,
    "market_cap": number o null,
    "analyst_target": number o null,
    "analyst_low": number o null,
    "analyst_high": number o null
  }},
  "risk_level": "BAJO" o "MEDIO" o "ALTO"
}}"""


async def analyze_stock(ticker: str) -> dict:
    if not GROQ_API_KEY:
        raise HTTPException(status_code=500, detail="GROQ_API_KEY no configurado en .env")

    headers = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    messages = [{"role": "user", "content": build_prompt(ticker)}]
    payload  = {
        "model": GROQ_MODEL,
        "messages": messages,
        "tools": TOOLS,
        "tool_choice": "auto",
        "temperature": 0.1,
    }

    async with httpx.AsyncClient(timeout=300) as client:
        resp = await client.post(GROQ_URL, json=payload, headers=headers)
        if resp.status_code >= 400:
            print(f"[Groq error {resp.status_code}]: {resp.text}")
        resp.raise_for_status()
        message = resp.json()["choices"][0]["message"]

        while message.get("tool_calls"):
            messages.append(message)
            for tc in message["tool_calls"]:
                fn_name = tc["function"]["name"]
                fn_args = json.loads(tc["function"]["arguments"])
                print(f"[Tool] {fn_name}({fn_args})")
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": handle_tool(fn_name, fn_args)
                })
            payload["messages"] = messages
            resp = await client.post(GROQ_URL, json=payload, headers=headers)
            resp.raise_for_status()
            message = resp.json()["choices"][0]["message"]

        content = message.get("content", "").strip()
        if "```" in content:
            content = content.split("```")[1]
            if content.startswith("json"):
                content = content[4:]

        try:
            return json.loads(content.strip())
        except json.JSONDecodeError as e:
            print(f"[JSON error] Raw: {content}")
            raise HTTPException(status_code=500, detail=f"No se pudo parsear la respuesta: {e}")