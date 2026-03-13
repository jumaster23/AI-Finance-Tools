# 🤖 AI Finance Tools

Herramientas financieras impulsadas por IA: extractor de recibos + sistema de señales de bolsa con análisis de opciones profesional.

---

## 🚀 Features

### 📈 Señal de Bolsa
- Señales **COMPRAR / VENDER / MANTENER** con nivel de confianza
- **Volatilidad Implícita (IV)** de calls y puts ATM
- **Open Interest** por strike para calls y puts
- **Put/Call Ratio** y sentimiento del mercado
- **Soportes y resistencias** calculados con pivots locales
- **Medias móviles** MA20, MA50, MA200 con indicador precio arriba/abajo
- **Rango 52 semanas** visual
- Fundamentales: P/E, Forward P/E, EPS, Market Cap, objetivo de analistas
- Recomendación de **estrategia de opciones** (Bull Call Spread, Protective Put, Straddle, etc.)

### 🧾 Extractor de Recibos
- Extracción desde **texto** (Groq — rápido)
- Extracción desde **imagen** (Ollama llama3.2-vision — local, sin límites)
- Soporte para **facturas dominicanas** (ITBIS, RD$, NCF)
- Conversión automática a USD para monedas extranjeras
- JSON estructurado listo para apps de finanzas

---

## 🏗️ Stack

| Componente | Tecnología |
|---|---|
| Backend | FastAPI + Python |
| Gestor de paquetes | uv |
| AI texto/análisis | Groq (llama-3.3-70b) |
| AI visión imágenes | Ollama (llama3.2-vision) |
| Datos de mercado | yfinance |
| Rate limiting | slowapi |
| Frontend | HTMX + Tailwind CSS |

---

## 📁 Estructura

```
ai-finance-tools/
├── main.py                    # FastAPI app, rutas y modelos
├── services/
│   ├── gemini_service.py      # Extracción de recibos (texto + imagen)
│   └── stock_service.py       # Análisis de acciones con opciones
├── static/
│   └── index.html             # UI con HTMX + Tailwind
├── .env.example               # Variables de entorno requeridas
├── .gitignore
└── README.md
```

---

## ⚙️ Instalación

### 1. Clonar el repositorio
```bash
git clone https://github.com/tu-usuario/ai-finance-tools.git
cd ai-finance-tools
```

### 2. Instalar uv
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 3. Instalar dependencias
```bash
uv add fastapi uvicorn httpx python-dotenv python-multipart slowapi aiofiles yfinance
```

### 4. Configurar variables de entorno
```bash
cp .env.example .env
```

Edita el `.env` con tus keys:
```env
GROQ_API_KEY=tu_groq_key_aqui
```

Obtén tu API key gratis en: **https://console.groq.com/keys**

### 5. Instalar Ollama (para extracción desde imágenes)
- Descarga desde **https://ollama.com/download**
- Descarga el modelo de visión:
```bash
ollama pull llama3.2-vision
```

### 6. Correr el servidor
```bash
uv run uvicorn main:app --reload
```

Abre **http://localhost:8000** 🎉

---

## 🔌 API Endpoints

### `POST /analyze/stock`
Analiza una acción y devuelve señal Buy/Sell/Hold con datos de opciones.

```bash
curl -X POST http://localhost:8000/analyze/stock \
  -H "Content-Type: application/json" \
  -d '{"ticker": "AAPL"}'
```

**Respuesta:**
```json
{
  "ticker": "AAPL",
  "company_name": "Apple Inc.",
  "current_price": 213.49,
  "signal": "MANTENER",
  "confidence": 65,
  "reasoning": "...",
  "options_strategy": "Covered Call",
  "options_analysis": {
    "iv_atm_calls_pct": 28.5,
    "iv_atm_puts_pct": 31.2,
    "put_call_ratio": 1.15,
    "market_sentiment": "BAJISTA",
    "top_calls": [...],
    "top_puts": [...]
  },
  "technical_levels": {
    "moving_averages": {"MA20": 215.3, "MA50": 221.8, "MA200": 209.4},
    "resistances": [220.5, 225.0],
    "supports": [210.0, 205.5]
  }
}
```

---

### `POST /extract/text`
Extrae datos estructurados de texto de un recibo.

```bash
curl -X POST http://localhost:8000/extract/text \
  -H "Content-Type: application/json" \
  -d '{"text": "Walmart\nLeche x2 $3.98\nPan $2.50\nTotal: $6.48\nVisa"}'
```

---

### `POST /extract/image`
Extrae datos de una imagen de recibo.

```bash
curl -X POST http://localhost:8000/extract/image \
  -F "file=@recibo.jpg"
```

---

## 🛡️ Seguridad

- **Nunca** subas el archivo `.env` a GitHub
- El `.gitignore` ya excluye `.env`
- Regenera tus API keys si las expones accidentalmente

---

## 📝 Variables de entorno

| Variable | Descripción | Requerida |
|---|---|---|
| `GROQ_API_KEY` | API key de Groq para LLM | ✅ Sí |

---

## 🎓 Contexto académico

Este proyecto fue desarrollado como tarea universitaria con el objetivo de integrar:
- **Structured Output** — respuestas JSON con schema garantizado
- **Tool Calling** — loop agéntico donde el modelo invoca herramientas reales (yfinance, conversión de moneda)
- **Visión por IA** — procesamiento de imágenes con modelos multimodales locales

---

## 📄 Licencia

MIT