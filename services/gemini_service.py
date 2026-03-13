import os
import json
import httpx
from fastapi import HTTPException
from dotenv import load_dotenv

load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
OLLAMA_URL = "http://localhost:11434/api/chat"

GROQ_MODEL = "llama-3.3-70b-versatile"
VISION_MODEL = "llama3.2-vision"

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_exchange_rate",
            "description": "Obtiene la tasa de cambio cuando el recibo está en moneda extranjera.",
            "parameters": {
                "type": "object",
                "properties": {
                    "from_currency": {
                        "type": "string",
                        "description": "Código de moneda ej: DOP, MXN, EUR"
                    }
                },
                "required": ["from_currency"]
            }
        }
    }
]


def get_exchange_rate(from_currency: str) -> dict:
    rates = {
        "DOP": 0.017, "MXN": 0.058, "EUR": 1.08,
        "GBP": 1.27,  "CAD": 0.74,  "COP": 0.00025,
        "ARS": 0.001, "BRL": 0.20,
    }
    rate = rates.get(from_currency.upper(), 1.0)
    return {
        "from_currency": from_currency.upper(),
        "to_currency": "USD",
        "rate": rate,
        "note": f"1 {from_currency.upper()} = {rate} USD"
    }


def build_text_prompt(text: str) -> str:
    return (
        "Eres un experto en extracción de datos de recibos y facturas. "
        "Extrae TODA la información y devuelve ÚNICAMENTE un JSON válido sin markdown ni explicación.\n\n"
        "Si el recibo está en moneda extranjera (no USD), llama a get_exchange_rate para incluir el equivalente en USD.\n\n"
        "Estructura exacta requerida:\n"
        "{\n"
        '  "store_name": "string",\n'
        '  "store_address": "string o null",\n'
        '  "date": "YYYY-MM-DD o null",\n'
        '  "time": "HH:MM o null",\n'
        '  "items": [{"name": "string", "quantity": number, "unit_price": number, "total_price": number}],\n'
        '  "subtotal": number o null,\n'
        '  "tax": number o null,\n'
        '  "discount": number o null,\n'
        '  "total": number,\n'
        '  "total_usd": number o null,\n'
        '  "currency": "USD u otro código",\n'
        '  "payment_method": "string o null",\n'
        '  "category": "grocery|restaurant|pharmacy|electronics|clothing|fuel|other"\n'
        "}\n\n"
        "REGLAS:\n"
        "- Todos los precios como números planos sin símbolos (3.98 no '$3.98')\n"
        "- Copia los precios EXACTOS del recibo sin modificarlos\n"
        "- Si no hay cantidad visible, usa 1\n"
        "- Para facturas de RD: el ITBIS es el impuesto (tax), moneda DOP\n"
        "- Devuelve SOLO el JSON\n\n"
        f"RECIBO:\n{text}"
    )


def build_image_prompt() -> str:
    return (
        "Eres un experto en facturas de República Dominicana. "
        "Extrae TODOS los datos de esta factura y devuelve ÚNICAMENTE el siguiente JSON sin explicación:\n"
        '{"store_name":"","store_address":"","date":"","time":null,"items":[{"name":"","quantity":1,"unit_price":0,"total_price":0}],"subtotal":0,"tax":0,"discount":0,"total":0,"total_usd":null,"currency":"DOP","payment_method":null,"category":""}\n\n'
        "Reglas importantes:\n"
        "- La moneda es RD$ (pesos dominicanos), usa currency: DOP\n"
        "- El impuesto en RD se llama ITBIS (18%), extráelo como tax\n"
        "- Números sin símbolo de moneda (usa 8673.00 no RD$8,673.00)\n"
        "- total_usd = total * 0.017 (tasa aproximada DOP a USD)\n"
        "- date en formato YYYY-MM-DD\n"
        "- category: grocery/restaurant/pharmacy/electronics/clothing/fuel/other\n"
        "- Si hay NCF ponlo en store_address\n"
        "- Devuelve SOLO el JSON, sin texto adicional"
    )


def clean_numbers(data: dict) -> dict:
    def to_float(val):
        if val is None:
            return None
        if isinstance(val, str):
            cleaned = val.replace('$', '').replace(',', '').replace('RD$', '').replace('RD', '').strip()
            try:
                return float(cleaned)
            except ValueError:
                return 0.0
        return val

    for item in data.get("items", []):
        item["unit_price"]  = to_float(item.get("unit_price",  0)) or 0.0
        item["total_price"] = to_float(item.get("total_price", 0)) or 0.0
        item["quantity"]    = to_float(item.get("quantity",    1)) or 1.0

    for field in ["subtotal", "tax", "discount", "total", "total_usd"]:
        if field in data:
            data[field] = to_float(data[field])

    return data


def parse_json_response(content: str) -> dict:
    content = content.strip()
    # Buscar primer { y último } para extraer solo el JSON
    start = content.find('{')
    end   = content.rfind('}')
    if start != -1 and end != -1:
        content = content[start:end+1]
    return json.loads(content)


# ── TEXT: Groq ────────────────────────────────────────────────────────────────
async def extract_from_text(text: str) -> dict:
    if not GROQ_API_KEY:
        raise HTTPException(status_code=500, detail="GROQ_API_KEY no configurado en .env")

    headers  = {"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"}
    messages = [{"role": "user", "content": build_text_prompt(text)}]
    payload  = {
        "model": GROQ_MODEL,
        "messages": messages,
        "tools": TOOLS,
        "tool_choice": "auto",
        "temperature": 0.1,
    }

    async with httpx.AsyncClient(timeout=60) as client:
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
                result = get_exchange_rate(**fn_args) if fn_name == "get_exchange_rate" else {"error": "unknown"}
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(result)
                })
            payload["messages"] = messages
            resp = await client.post(GROQ_URL, json=payload, headers=headers)
            resp.raise_for_status()
            message = resp.json()["choices"][0]["message"]

        content = message.get("content", "")
        try:
            return clean_numbers(parse_json_response(content))
        except json.JSONDecodeError as e:
            print(f"[JSON error] Raw: {content}")
            raise HTTPException(status_code=500, detail=f"No se pudo parsear respuesta de Groq: {e}")


# ── IMAGE: Ollama llama3.2-vision (local) ─────────────────────────────────────
async def extract_from_image(image_b64: str, mime_type: str) -> dict:
    payload = {
        "model": VISION_MODEL,
        "messages": [
            {
                "role": "user",
                "content": build_image_prompt(),
                "images": [image_b64]
            }
        ],
        "stream": False
    }

    async with httpx.AsyncClient(timeout=300) as client:
        try:
            resp = await client.post(OLLAMA_URL, json=payload)
            if resp.status_code >= 400:
                print(f"[Ollama error {resp.status_code}]: {resp.text}")
            resp.raise_for_status()

            content = resp.json()["message"]["content"]
            print(f"[Ollama raw]: {content[:400]}")

            return clean_numbers(parse_json_response(content))

        except httpx.ConnectError:
            raise HTTPException(status_code=500, detail="No se puede conectar a Ollama. Asegúrate de que esté corriendo.")
        except httpx.TimeoutException:
            raise HTTPException(status_code=500, detail="Ollama tardó demasiado. Intenta de nuevo.")
        except json.JSONDecodeError as e:
            print(f"[JSON error] Raw: {content}")
            raise HTTPException(status_code=500, detail=f"No se pudo parsear respuesta de Ollama: {e}")
        except Exception as e:
            print(f"[Ollama exception] {type(e).__name__}: {e}")
            raise HTTPException(status_code=500, detail=f"Error de Ollama: {e}")


# ── Entrada unificada ─────────────────────────────────────────────────────────
async def extract_receipt_data(
    text: str | None = None,
    image_b64: str | None = None,
    mime_type: str = "image/jpeg"
) -> dict:
    if image_b64:
        return await extract_from_image(image_b64, mime_type)
    if text:
        return await extract_from_text(text)
    raise HTTPException(status_code=400, detail="Debes enviar texto o imagen.")