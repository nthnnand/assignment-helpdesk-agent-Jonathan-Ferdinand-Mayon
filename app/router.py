"""
Router — menentukan apakah query user butuh RAG (informasi/kebijakan)
atau tool call (aksi spesifik, misal cek status tiket).

Pola ini mengikuti workflow router yang sudah dipelajari di Sesi 12.4:
  user input -> intent detection -> jika butuh data -> retrieval (RAG)
                                  -> jika butuh aksi -> tool call
"""

import os
import re
from dotenv import load_dotenv
from google import genai
from google.genai import types

from app.rag import answer_from_knowledge_base
from app.tools import get_ticket_status

load_dotenv()

LLM_MODEL = os.environ.get("GEMINI_LLM_MODEL", "gemini-3.5-flash-lite")

_client = None


def _get_client() -> genai.Client:
    """Inisialisasi lazy Gemini client menggunakan GEMINI_API_KEY dari environment."""
    global _client
    if _client is None:
        load_dotenv()
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("Environment variable GEMINI_API_KEY belum diatur.")
        _client = genai.Client(api_key=api_key)
    return _client


async def detect_intent(query: str) -> str:
    """
    Menentukan intent dari query user menggunakan Gemini LLM.
    Mengembalikan salah satu dari:
      - "faq"           -> pertanyaan informasi/kebijakan HR & IT umum (RAG)
      - "ticket_status" -> permintaan cek status/progres tiket tertentu (Tool Call)
      - "unknown"       -> pertanyaan ambigu atau di luar cakupan layanan Helpdesk
    """
    if not query or not query.strip():
        return "unknown"

    prompt = f"""Anda adalah classifier intent untuk AI Helpdesk Assistant internal tim People & IT Operations perusahaan.
Klasifikasikan pertanyaan user ke dalam TEPAT SATU kategori berikut:

1. ticket_status
   - User ingin mengecek status, progres, perkembangan, atau detail dari tiket IT tertentu.
   - Biasanya menyebut nomor tiket (format TICKET-XXXX) atau menanyakan status tiket miliknya.
   - Contoh: "Apa status tiket TICKET-0005 saya?", "Cek TICKET-0042", "Apakah tiket IT saya sudah selesai?"

2. faq
   - User menanyakan informasi umum, prosedur, panduan, atau kebijakan perusahaan terkait HR & IT (cuti, absensi, izin sakit, akses sistem, reset password, VPN, perangkat/laptop, onboarding, slip gaji/payroll, asuransi, reimbursement, kebijakan kerja hybrid, lembur, tools kolaborasi).
   - Termasuk pertanyaan umum tentang *cara membuat/mengajukan tiket* (bukan mengecek status tiket tertentu).
   - Contoh: "Berapa jatah cuti tahunan saya?", "Bagaimana cara reset password VPN?", "Bagaimana cara mengajukan tiket laptop rusak?"

3. unknown
   - Pertanyaan benar-benar di luar cakupan HR & IT perusahaan (misalnya cuaca, resep makanan, berita, olahraga, tebak-tebakan) atau terlalu singkat/ambigu sehingga maksudnya tidak bisa dipahami.
   - Contoh: "Bagaimana cuaca hari ini?", "Siapa pemenang Piala Dunia?", "Halo???"

Jawab HANYA dengan satu kata persis: faq, ticket_status, atau unknown. Tanpa penjelasan tambahan.

Pertanyaan user: {query}
Kategori:"""

    client = _get_client()
    response = client.models.generate_content(
        model=LLM_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.0),
    )

    if not response or not response.text:
        raise RuntimeError("LLM gagal mengembalikan hasil klasifikasi intent.")

    raw_intent = response.text.strip().lower()
    cleaned_intent = re.sub(r"[^a-z_]", "", raw_intent)

    if cleaned_intent in {"faq", "ticket_status", "unknown"}:
        return cleaned_intent

    return "unknown"


def extract_ticket_id(query: str) -> str:
    """
    Mengekstrak ticket_id dari teks query user.
    Format standar ticket_id pada mock_tickets.csv adalah 'TICKET-XXXX'.
    Mengembalikan string kosong jika ticket_id tidak ditemukan di query.
    """
    if not query:
        return ""

    match = re.search(r"\bTICKET[-\s]?(\d+)\b", query, re.IGNORECASE)
    if match:
        return f"TICKET-{match.group(1)}"

    return ""


async def handle_query(query: str) -> dict:
    """
    Fungsi utama yang dipanggil oleh endpoint /ask.
    Menjalankan intent detection, lalu merutekan ke RAG atau tool call yang sesuai.
    """
    intent = await detect_intent(query)

    if intent == "ticket_status":
        ticket_id = extract_ticket_id(query)
        data = get_ticket_status(ticket_id)
        return {"status": "success", "intent": "ticket_status", "data": data}

    elif intent == "faq":
        data = await answer_from_knowledge_base(query)
        return {"status": "success", "intent": "faq", "data": data}

    else:
        return {
            "status": "error",
            "intent": "unknown",
            "data": (
                "Maaf, saya tidak memahami permintaan Anda atau pertanyaan tersebut "
                "berada di luar cakupan layanan IT & HR Helpdesk. Saya dapat membantu "
                "pertanyaan seputar kebijakan HR/IT perusahaan atau pengecekan status "
                "tiket (contoh: TICKET-0001)."
            ),
        }
