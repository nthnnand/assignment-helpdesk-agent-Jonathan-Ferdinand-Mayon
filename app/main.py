"""
Entry point aplikasi FastAPI — IT Helpdesk Assistant.

Alur endpoint utama:
  1. Menerima pertanyaan/permintaan dari user
  2. Meneruskan ke router (router.py) untuk menentukan intent
  3. Router memanggil RAG (rag.py) atau tool (tools.py) sesuai intent
  4. Mengembalikan response terstruktur ke client
"""

from contextlib import asynccontextmanager
import logging

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import JSONResponse
from google.genai.errors import APIError
from pydantic import BaseModel, Field

from app.rag import build_index
from app.router import handle_query

load_dotenv()

logger = logging.getLogger(__name__)

VALID_INTENTS = {"faq", "ticket_status", "unknown"}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Membangun FAISS index saat startup aplikasi agar request pertama lebih cepat."""
    try:
        build_index()
        logger.info("FAISS knowledge base index berhasil dibangun saat startup.")
    except Exception as exc:
        logger.warning(
            "Gagal membangun FAISS index saat startup (akan dicoba ulang secara lazy): %s",
            exc,
        )
    yield


app = FastAPI(
    title="IT Helpdesk Assistant API",
    description=(
        "Backend API AI Helpdesk Assistant yang mengintegrasikan RAG (FAISS + Gemini) "
        "dan workflow routing / tool call untuk pengecekan status tiket."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


class AskRequest(BaseModel):
    query: str = Field(..., description="Pertanyaan kebijakan HR/IT atau permintaan cek status tiket.")


class AskResponse(BaseModel):
    status: str
    intent: str
    data: str


@app.get("/health")
async def health():
    """Endpoint sederhana untuk memastikan service berjalan."""
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
async def ask(request: AskRequest):
    """
    Endpoint utama. Menerima pertanyaan bebas dari user (bisa berupa
    pertanyaan informasi/kebijakan ATAU permintaan cek status tiket),
    lalu meneruskannya ke router untuk diproses.
    """
    query = request.query.strip()
    if not query:
        return JSONResponse(
            status_code=400,
            content=AskResponse(
                status="error",
                intent="unknown",
                data=(
                    "Pertanyaan tidak boleh kosong. Silakan masukkan pertanyaan "
                    "seputar kebijakan HR/IT atau pengecekan status tiket."
                ),
            ).model_dump(),
        )

    try:
        result = await handle_query(query)
    except (APIError, ValueError, RuntimeError, TimeoutError, ConnectionError) as exc:
        logger.error("LLM/Service gagal merespons untuk query '%s': %s", query, exc)
        return JSONResponse(
            status_code=503,
            content=AskResponse(
                status="error",
                intent="error",
                data=(
                    "Maaf, layanan AI saat ini gagal merespons. "
                    "Silakan coba beberapa saat lagi atau hubungi tim IT Support."
                ),
            ).model_dump(),
        )
    except Exception as exc:
        logger.exception("Kesalahan tidak terduga saat memproses query '%s': %s", query, exc)
        return JSONResponse(
            status_code=500,
            content=AskResponse(
                status="error",
                intent="error",
                data="Maaf, terjadi kesalahan internal pada server. Silakan coba lagi nanti.",
            ).model_dump(),
        )

    intent = result.get("intent", "unknown")
    if intent not in VALID_INTENTS:
        return AskResponse(
            status="error",
            intent="unknown",
            data="Maaf, intent permintaan Anda tidak dapat dikenali oleh sistem.",
        )

    return AskResponse(**result)
