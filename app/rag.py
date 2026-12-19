"""
Modul RAG — mengubah knowledge base menjadi embedding, menyimpannya ke FAISS,
melakukan semantic search, lalu menghasilkan jawaban menggunakan LLM.

Alur ini serupa dengan yang sudah dibangun di Assignment 3 (Semantic Search &
LLM Application) dan Sesi 11 (Building a Simple RAG System) — di assignment ini,
alur tersebut dibungkus menjadi fungsi yang dipanggil oleh router.py.
"""

import os
from pathlib import Path
import pandas as pd
import numpy as np
import faiss
from dotenv import load_dotenv
from google import genai

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent
KNOWLEDGE_BASE_PATH = BASE_DIR / "data" / "it_helpdesk_knowledge_base.csv"

EMBEDDING_MODEL = os.environ.get("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
LLM_MODEL = os.environ.get("GEMINI_LLM_MODEL", "gemini-3.5-flash-lite")

_client = None
_index = None
_documents = None
_df = None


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


def _get_embedding(text: str) -> list[float]:
    """Menghasilkan vector embedding untuk satu teks menggunakan Gemini API."""
    client = _get_client()
    result = client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=text,
    )
    return result.embeddings[0].values


def _get_embeddings_batch(texts: list[str]) -> list[list[float]]:
    """Menghasilkan vector embedding untuk daftar teks secara batch."""
    client = _get_client()
    result = client.models.embed_content(
        model=EMBEDDING_MODEL,
        contents=texts,
    )
    return [emb.values for emb in result.embeddings]


def build_index():
    """
    Memuat knowledge base CSV, menyusun unit dokumen retrievable,
    membuat embedding, dan membangun index FAISS (cosine similarity).
    Hasil disimpan dalam cache memori agar tidak dibangun ulang di setiap request.
    """
    global _index, _documents, _df

    if _index is not None:
        return _index

    _df = pd.read_csv(KNOWLEDGE_BASE_PATH)
    _documents = [
        (
            f"Kategori: {row['category']}\n"
            f"Pertanyaan: {row['question']}\n"
            f"Jawaban: {row['answer']}"
        )
        for _, row in _df.iterrows()
    ]

    embeddings = np.array(_get_embeddings_batch(_documents), dtype="float32")
    faiss.normalize_L2(embeddings)

    dimension = embeddings.shape[1]
    index = faiss.IndexFlatIP(dimension)
    index.add(embeddings)

    _index = index
    return _index


def semantic_search(query: str, top_k: int = 3) -> list[dict]:
    """
    Mencari top_k dokumen paling relevan dari FAISS index berdasarkan
    cosine similarity terhadap embedding query.
    """
    if _index is None:
        build_index()

    query_embedding = np.array([_get_embedding(query)], dtype="float32")
    faiss.normalize_L2(query_embedding)

    k = min(top_k, len(_documents))
    scores, indices = _index.search(query_embedding, k)

    results = []
    for score, idx in zip(scores[0], indices[0]):
        if idx < 0:
            continue
        row = _df.iloc[idx]
        results.append(
            {
                "faq_id": int(row["faq_id"]),
                "category": str(row["category"]),
                "question": str(row["question"]),
                "answer": str(row["answer"]),
                "document": _documents[idx],
                "score": float(score),
            }
        )
    return results


def _build_prompt(query: str, retrieved_docs: list[dict]) -> str:
    """
    Menyusun structured prompt dengan kerangka Persona / Task / Context / Format.
    """
    context_blocks = []
    for i, doc in enumerate(retrieved_docs, start=1):
        context_blocks.append(
            f"[Dokumen {i} | Skor Relevansi: {doc['score']:.2f}]\n{doc['document']}"
        )
    context_text = "\n\n".join(context_blocks) if context_blocks else "Tidak ada konteks relevan."

    return f"""[PERSONA]
Anda adalah AI Helpdesk Assistant internal untuk tim People & IT Operations perusahaan. Anda ramah, profesional, objektif, dan membantu karyawan dengan informasi yang akurat.

[TASK]
Jawab pertanyaan karyawan HANYA berdasarkan informasi yang tersedia pada bagian [CONTEXT] di bawah ini.
- Jika informasi pada [CONTEXT] tidak relevan atau tidak cukup untuk menjawab pertanyaan (misalnya pertanyaan ambigu atau di luar cakupan kebijakan HR/IT perusahaan), nyatakan secara jujur bahwa Anda tidak memiliki informasi tersebut dan sarankan karyawan untuk menghubungi tim HR atau IT Support secara langsung.
- Jangan mengarang, menambahkan asumsi, atau memberikan informasi di luar [CONTEXT].

[CONTEXT]
{context_text}

[FORMAT]
- Gunakan Bahasa Indonesia yang jelas, ringkas, dan sopan.
- Sajikan jawaban secara langsung; gunakan poin bernomor atau bullet jika menjelaskan beberapa langkah/ketentuan.
- Jangan menyebut istilah teknis internal seperti "konteks", "FAISS", atau "skor relevansi" kepada user.

Pertanyaan User: {query}
Jawaban:"""


async def answer_from_knowledge_base(query: str) -> str:
    """
    Fungsi yang dipanggil router.py ketika intent = 'faq'.
    Menjalankan semantic search, menyusun prompt (Persona/Task/Context/Format),
    lalu memanggil Gemini LLM untuk menghasilkan jawaban.
    """
    retrieved_docs = semantic_search(query, top_k=3)
    prompt = _build_prompt(query, retrieved_docs)

    client = _get_client()
    response = client.models.generate_content(
        model=LLM_MODEL,
        contents=prompt,
    )

    if not response or not response.text:
        raise RuntimeError("LLM tidak mengembalikan teks jawaban.")

    return response.text.strip()
