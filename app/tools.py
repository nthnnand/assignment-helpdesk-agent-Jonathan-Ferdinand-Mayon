"""
Modul Tools — fungsi-fungsi "aksi" yang dipanggil router ketika intent
BUKAN pertanyaan informasi/kebijakan, melainkan permintaan spesifik
yang butuh pengecekan data langsung (bukan retrieval semantik).

Pola ini mengikuti konsep Tool Integration di Sesi 12.3.
"""

from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
MOCK_TICKETS_PATH = BASE_DIR / "data" / "mock_tickets.csv"


def get_ticket_status(ticket_id: str) -> str:
    """
    Mencari status tiket berdasarkan ticket_id pada data mock_tickets.csv.
    Mengembalikan ringkasan status tiket jika ditemukan, atau pesan informatif
    jika ticket_id kosong/tidak ditemukan tanpa membuat aplikasi crash.
    """
    if not ticket_id or not str(ticket_id).strip():
        return (
            "Nomor tiket tidak terdeteksi dalam permintaan Anda. "
            "Mohon sertakan ID tiket yang valid (contoh: TICKET-0001)."
        )

    normalized_id = str(ticket_id).strip().upper()

    try:
        df = pd.read_csv(MOCK_TICKETS_PATH)
    except FileNotFoundError:
        return "Maaf, data tiket saat ini tidak tersedia. Silakan hubungi tim IT Support."
    except Exception:
        return "Maaf, terjadi kendala saat membaca data tiket. Silakan coba lagi nanti."

    matches = df[df["ticket_id"].astype(str).str.strip().str.upper() == normalized_id]

    if matches.empty:
        return (
            f"Tiket dengan ID '{normalized_id}' tidak ditemukan dalam sistem. "
            "Pastikan nomor tiket sudah benar (format: TICKET-XXXX) atau hubungi tim IT Support."
        )

    ticket = matches.iloc[0]
    return (
        f"Informasi Status Tiket {ticket['ticket_id']}:\n"
        f"- Pelapor: {ticket['employee_name']}\n"
        f"- Kategori: {ticket['category']}\n"
        f"- Subjek: {ticket['subject']}\n"
        f"- Status: {ticket['status']}\n"
        f"- Pembaruan Terakhir: {ticket['last_update']}"
    )
