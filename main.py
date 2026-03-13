from fastapi import FastAPI, File, UploadFile, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from pydantic import BaseModel
import base64
from services.gemini_service import extract_receipt_data
from services.stock_service import analyze_stock

limiter = Limiter(key_func=get_remote_address, default_limits=["20/minute"])

app = FastAPI(
    title="AI Finance Tools",
    description="Receipt Extractor + Stock Watcher with Buy/Sell/Hold signals",
    version="1.0.0"
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")


# ── Models ────────────────────────────────────────────────────────────────────

class TextReceiptRequest(BaseModel):
    text: str

class ReceiptItem(BaseModel):
    name: str
    quantity: float
    unit_price: float
    total_price: float

class ReceiptData(BaseModel):
    store_name: str
    store_address: str | None = None
    date: str | None = None
    time: str | None = None
    items: list[ReceiptItem]
    subtotal: float | None = None
    tax: float | None = None
    discount: float | None = None
    total: float
    total_usd: float | None = None
    currency: str | None = None
    payment_method: str | None = None
    category: str

class StockRequest(BaseModel):
    ticker: str

class StockSignal(BaseModel):
    ticker: str
    company_name: str
    sector: str | None = None
    current_price: float
    signal: str
    confidence: float
    reasoning: str
    options_strategy: str | None = None
    price_action: dict | None = None
    options_analysis: dict | None = None
    technical_levels: dict | None = None
    fundamentals: dict | None = None
    risk_level: str


# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse(url="/static/index.html")


@app.post("/extract/text", response_model=ReceiptData)
@limiter.limit("5/minute")
async def extract_from_text(request: Request, body: TextReceiptRequest):
    try:
        return await extract_receipt_data(text=body.text)
    except HTTPException:
        raise
    except Exception as e:
        print(f"[/extract/text error]: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/extract/image", response_model=ReceiptData)
@limiter.limit("5/minute")
async def extract_from_image(request: Request, file: UploadFile = File(...)):
    allowed = ["image/jpeg", "image/png", "image/webp"]
    if file.content_type not in allowed:
        raise HTTPException(status_code=400, detail=f"Type '{file.content_type}' not supported.")
    try:
        image_bytes = await file.read()
        image_b64 = base64.b64encode(image_bytes).decode("utf-8")
        return await extract_receipt_data(image_b64=image_b64, mime_type=file.content_type)
    except HTTPException:
        raise
    except Exception as e:
        print(f"[/extract/image error]: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/analyze/stock", response_model=StockSignal)
@limiter.limit("5/minute")
async def analyze_stock_endpoint(request: Request, body: StockRequest):
    try:
        return await analyze_stock(body.ticker)
    except HTTPException:
        raise
    except Exception as e:
        print(f"[/analyze/stock error]: {e}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)