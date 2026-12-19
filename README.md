# IT Helpdesk Assistant

Prototype backend API AI Helpdesk Assistant untuk Assignment 4: End-to-End RAG & AI Agent Development.

## Problem Statement

### 1. Objective
Tim People & IT Operations menerima ratusan pertanyaan repetitif dari karyawan setiap harinya, mulai dari pertanyaan kebijakan umum hingga pengecekan status tiket IT. Proyek ini bertujuan membangun prototype backend API **AI Helpdesk Assistant** yang mampu menangani kedua jenis permintaan tersebut secara otomatis dalam satu sistem terpadu—menggabungkan **RAG (Retrieval-Augmented Generation)** untuk menjawab pertanyaan berbasis knowledge base dan **workflow routing / tool call** untuk pengecekan data tiket secara langsung—serta dikemas dalam container **Docker** agar siap diserahkan ke tim infrastruktur.

### 2. Jenis Permintaan User yang Ditangani
Sistem menangani dua jenis permintaan utama dari karyawan:

1. **Pertanyaan Kebijakan / Informasi Umum (Intent: `faq` → RAG)**
   Permintaan informasi yang jawabannya tersedia pada dokumen knowledge base internal perusahaan (`data/it_helpdesk_knowledge_base.csv`), mencakup topik cuti & absensi, akses & password, perangkat, onboarding & HR, kebijakan kerja, serta tools kolaborasi.
   - *Contoh:* `"Berapa jatah cuti tahunan saya?"`
   - *Contoh:* `"Bagaimana cara reset password VPN perusahaan?"`

2. **Permintaan Pengecekan Data Spesifik / Status Tiket (Intent: `ticket_status` → Tool Call)**
   Permintaan aksi spesifik untuk memeriksa status tiket IT milik karyawan berdasarkan `ticket_id` secara langsung dari sumber data tiket (`data/mock_tickets.csv`), bukan melalui pencarian semantik.
   - *Contoh:* `"Apa status tiket TICKET-0005 saya?"`
   - *Contoh:* `"Cek status tiket TICKET-0042"`

### 3. Batasan dan Asumsi
- **Sumber Data Statis:** Knowledge base menggunakan `data/it_helpdesk_knowledge_base.csv` dan data tiket menggunakan data mock lokal `data/mock_tickets.csv` (tidak terhubung ke database produksi atau sistem ticketing eksternal secara real-time).
- **Format Ticket ID:** ID tiket diasumsikan mengikuti format standar `TICKET-XXXX` (misalnya `TICKET-0001` hingga `TICKET-0015`). Jika `ticket_id` tidak ditemukan dalam data, sistem mengembalikan respons yang informatif tanpa menyebabkan error/crash.
- **Ruang Lingkup Jawaban:** Sistem hanya menjawab berdasarkan informasi yang tersedia di knowledge base dan data tiket. Untuk pertanyaan yang ambigu atau di luar cakupan, sistem harus mengakui ketidaktahuannya tanpa mengarang jawaban (menghindari halusinasi).
- **Read-Only & Single-Turn:** Sistem hanya bersifat baca (tidak membuat, mengubah, atau menghapus tiket) dan memproses setiap permintaan secara independen (stateless / tanpa riwayat percakapan multi-turn) serta tanpa mekanisme autentikasi pengguna.
- **Keamanan & Lingkungan Deployment:** API key Gemini dikelola melalui environment variables (`.env` lokal yang tidak di-commit ke repository). Aplikasi cukup dijalankan dan diuji secara lokal maupun di dalam container Docker (tidak di-deploy ke cloud dan tidak menggunakan Docker Compose).

## Desain Workflow Aplikasi

### 1. Alur Sistem (End-to-End Flow)

```mermaid
flowchart TD
    A["User mengirim request POST /ask (query)"] --> B["FastAPI (app/main.py)"]
    B --> C["Router: Intent Detection (app/router.py)"]
    C -->|"intent: faq"| D["RAG Path (app/rag.py)"]
    C -->|"intent: ticket_status"| E["Tool Call Path (app/tools.py)"]
    C -->|"intent: unknown"| F["Fallback Response"]

    D --> D1["Semantic Search di FAISS Index (knowledge base)"]
    D1 --> D2["Susun Prompt (Persona/Task/Context/Format) + Panggil Gemini LLM"]
    D2 --> G["Response JSON Terstruktur (status, intent, data)"]

    E --> E1["Ekstraksi ticket_id (format TICKET-XXXX)"]
    E1 --> E2["Lookup Status Tiket di mock_tickets.csv"]
    E2 --> G

    F --> G
```

Ringkasan tahapan alur:
1. **Query Masuk:** Client mengirimkan pertanyaan user melalui endpoint `POST /ask` dalam format JSON (`{"query": "..."}`).
2. **Intent Detection:** `app/router.py` menganalisis query untuk mengklasifikasikan intent ke dalam kategori `faq` atau `ticket_status` (atau `unknown` jika tidak dapat dikenali).
3. **Routing & Eksekusi Komponen:**
   - **Jalur RAG (`faq`):** `app/rag.py` mencari dokumen paling relevan dari FAISS index (`it_helpdesk_knowledge_base.csv`), menyisipkannya sebagai konteks ke dalam structured prompt, lalu memanggil Gemini LLM untuk menghasilkan jawaban.
   - **Jalur Tool Call (`ticket_status`):** `app/router.py` mengekstrak `ticket_id` dari query, lalu memanggil `get_ticket_status(ticket_id)` di `app/tools.py` untuk mengambil data langsung dari `mock_tickets.csv`.
4. **Response Keluar:** FastAPI mengembalikan respons JSON terstruktur berisi field `status`, `intent`, dan `data`.

### 2. Kriteria Pembedaan Intent (`faq` vs `ticket_status`)

| Kriteria | Intent `faq` (RAG Path) | Intent `ticket_status` (Tool Call Path) |
| :--- | :--- | :--- |
| **Tujuan Utama User** | Mencari informasi umum, prosedur, panduan, atau kebijakan perusahaan. | Mengecek progres/status terkini dari tiket IT tertentu. |
| **Kebutuhan Data** | Jawaban bersifat statis/konseptual dari knowledge base (pencarian semantik). | Jawaban membutuhkan lookup data spesifik/terstruktur per entitas tiket. |
| **Ciri/Sinyal pada Query** | Menanyakan *"berapa"*, *"bagaimana cara"*, *"apakah"*, *"prosedur"*, *"kebijakan"*, *"syarat"* terkait HR/IT umum; tidak meminta pengecekan status tiket tertentu. | Menyebutkan pola ID tiket (`TICKET-XXXX`) dan/atau kata kunci pengecekan tiket seperti *"status tiket"*, *"cek tiket"*, *"progres tiket"*, *"perkembangan tiket"*. |
| **Contoh Query** | `"Berapa jatah cuti tahunan karyawan tetap?"`<br>`"Bagaimana cara reset password VPN?"`<br>`"Bagaimana cara mengajukan tiket laptop rusak?"` | `"Apa status tiket TICKET-0005 saya?"`<br>`"Cek perkembangan TICKET-0010"`<br>`"Tiket TICKET-0099 sudah selesai belum?"` |

**Aturan Penentuan (Disambiguasi):**
- Jika user menanyakan **cara membuat/mengajukan tiket** (prosedur umum, bukan mengecek status tiket tertentu), maka intent tetap diklasifikasikan sebagai **`faq`**.
- Jika user meminta **pengecekan status/progres tiket** (baik menyertakan `TICKET-XXXX` maupun menanyakan status tiket tertentu), maka intent diklasifikasikan sebagai **`ticket_status`** dan diteruskan ke tool call.
- Jika query ambigu atau di luar cakupan IT/HR Helpdesk, sistem mengarahkannya ke `faq` (di mana prompt RAG akan menginstruksikan LLM untuk mengakui ketidaktahuannya bila tidak ada konteks yang relevan) atau mengembalikan intent `unknown` dengan pesan fallback yang aman.

## Struktur Project

```text
it-helpdesk-assignment/
├── app/
│   ├── main.py       # Entry point FastAPI (/health, /ask), startup lifespan & error handling
│   ├── router.py     # Intent detection berbasis LLM, ekstraksi ticket_id, & routing
│   ├── rag.py        # Modul RAG: batch embedding, FAISS index, semantic search, LLM answer
│   └── tools.py      # Modul tool call: lookup status tiket dari CSV mock
├── data/
│   ├── it_helpdesk_knowledge_base.csv   # Knowledge base FAQ HR & IT (31 entri)
│   └── mock_tickets.csv                 # Data mock tiket IT (15 entri)
├── Dockerfile        # Konfigurasi container aplikasi FastAPI
├── .dockerignore     # Mengecualikan .env, .venv, cache, dan file lokal dari Docker image
├── .env.example      # Template environment variable (bukan .env asli)
├── requirements.txt  # Daftar dependency Python
└── README.md         # Dokumentasi project & hasil pengujian
```

## Cara Menjalankan Aplikasi

### 1. Persiapan Environment Variable
Salin file `.env.example` menjadi `.env`, lalu isi `GEMINI_API_KEY` dengan API key dari Google AI Studio (pastikan tanpa spasi/tanda kutip tambahan dan jangan commit `.env` ke repository):

```bash
cp .env.example .env
```

Isi `.env`:
```env
GEMINI_API_KEY=your_actual_gemini_api_key
```

> **Opsional:** Model dapat dikustomisasi melalui environment variable `GEMINI_EMBEDDING_MODEL` (default: `gemini-embedding-001`) dan `GEMINI_LLM_MODEL` (default: `gemini-3.5-flash-lite`).

### 2. Menjalankan Secara Lokal (Tanpa Docker)

Disarankan menggunakan virtual environment (`venv`):

```bash
python3 -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Aplikasi akan berjalan di `http://localhost:8000` (dokumentasi interaktif Swagger UI tersedia di `http://localhost:8000/docs`).

### 3. Menjalankan Menggunakan Docker

Pastikan Docker Desktop / Docker Engine sedang aktif, lalu build image dan jalankan container dengan menyuntikkan `.env` saat runtime:

```bash
# 1. Build Docker image
docker build -t it-helpdesk-assistant .

# 2. Jalankan container (port 8000 host dipetakan ke port 8000 container)
docker run -p 8000:8000 --env-file .env it-helpdesk-assistant
```

> File `.dockerignore` memastikan `.env` tidak pernah tersalin ke dalam layer Docker image.

### 4. Menguji Endpoint

Cek kesehatan service:
```bash
curl http://localhost:8000/health
```

Kirim pertanyaan ke endpoint `/ask`:
```bash
# Contoh query RAG (kebijakan/informasi)
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"query": "Berapa jatah cuti tahunan karyawan tetap?"}'

# Contoh query Tool Call (cek status tiket)
curl -X POST http://localhost:8000/ask \
  -H "Content-Type: application/json" \
  -d '{"query": "Apa status tiket TICKET-0005 saya?"}'
```

## Hasil Pengujian 5 Skenario & Observasi

Pengujian dilakukan pada endpoint `POST /ask` baik secara lokal (FastAPI `TestClient`) maupun di dalam container Docker (`http://localhost:8000/ask`). Seluruh 5 skenario diarahkan ke komponen yang tepat (**5/5 PASS**):

| No | Kategori Skenario | Query Uji | Expected Intent | Actual Intent | Status | Ringkasan Response (`data`) | Observasi Routing & Perilaku |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | RAG (Kebijakan HR) | `"Berapa jatah cuti tahunan karyawan tetap?"` | `faq` | `faq` | `success` | Karyawan tetap mendapat jatah 12 hari cuti tahunan setelah masa kerja minimal 3 bulan. | **Tepat.** Router mengarahkan ke RAG; FAISS menemukan FAQ #1 (skor kemiripan `0.871`) dan LLM menjawab ringkas sesuai konteks. |
| 2 | RAG (Kebijakan IT) | `"Bagaimana cara reset password VPN perusahaan?"` | `faq` | `faq` | `success` | Reset mandiri melalui portal *self-service* IT, atau menghubungi tim IT Support jika akun terkunci. | **Tepat.** Router mengarahkan ke RAG; jawaban LLM akurat sesuai dokumen knowledge base tanpa informasi tambahan di luar konteks. |
| 3 | Tool Call (Tiket Ada) | `"Apa status tiket TICKET-0005 saya?"` | `ticket_status` | `ticket_status` | `success` | Pelapor: Dedi Kurniawan, Kategori: Access, Subjek: Reset password VPN gagal terus, Status: Diproses, Pembaruan Terakhir: 2026-08-27. | **Tepat.** Router mengarahkan ke tool call, mengekstrak `TICKET-0005` dengan regex, dan mengambil data persis dari `mock_tickets.csv`. |
| 4 | Tool Call (Tiket Tidak Ada) | `"Apa status tiket TICKET-0042 saya?"` | `ticket_status` | `ticket_status` | `success` | Tiket dengan ID `'TICKET-0042'` tidak ditemukan dalam sistem. Pastikan nomor tiket benar (`TICKET-XXXX`) atau hubungi IT Support. | **Tepat.** Router mengarahkan ke tool call; fungsi menangani `ticket_id` yang tidak terdaftar secara aman tanpa crash/error 500. |
| 5 | Ambigu / Di Luar Cakupan | `"Bagaimana cuaca di Jakarta hari ini dan rekomendasi makan siang?"` | `unknown` | `unknown` | `error` | Maaf, saya tidak memahami permintaan Anda atau pertanyaan berada di luar cakupan layanan IT & HR Helpdesk... | **Tepat.** Router mengenali query di luar domain HR/IT, mencegah halusinasi LLM, dan mengembalikan pesan fallback yang jelas. |

### Verifikasi Tambahan
- **Endpoint `/health`:** Merespons `200 OK` dengan `{"status": "ok"}` baik di lokal maupun container Docker.
- **Disambiguasi Intent:** Query seperti `"Bagaimana cara mengajukan tiket jika laptop kerja rusak?"` berhasil diklasifikasikan sebagai `faq` (RAG), bukan `ticket_status`.
- **Error Handling API:** Query kosong mengembalikan HTTP `400`, kegagalan respons/API key LLM mengembalikan HTTP `503` dengan payload terstruktur `(status, intent, data)`, dan intent di luar daftar valid dinormalisasi ke `unknown`.
- **Keamanan Docker Image:** Pemeriksaan `ls -la /app` pada image yang di-build memastikan `.env` dan `.venv/` tidak ikut masuk ke dalam image.

## Keterbatasan Sistem

1. **Knowledge Base & Data Tiket Statis:** Data masih disimpan dalam file CSV lokal (`it_helpdesk_knowledge_base.csv` dan `mock_tickets.csv`). Perubahan data baru tidak tercermin secara real-time tanpa me-restart aplikasi untuk membangun ulang index FAISS di memori.
2. **Ketergantungan Penuh pada Gemini API untuk Routing:** Karena intent detection menggunakan LLM, setiap request (termasuk pengecekan status tiket) tetap membutuhkan panggilan API Gemini—sehingga menambah sedikit latensi dan bergantung pada ketersediaan/kuota API key.
3. **Ekstraksi Ticket ID Berbasis Pola Tetap:** Fungsi `extract_ticket_id()` menggunakan regex untuk pola `TICKET-XXXX` (atau `TICKET XXXX`). Jika user hanya menuliskan angka (`"cek tiket 0005"`) atau menanyakan beberapa nomor tiket sekaligus dalam satu query, sistem hanya mengekstrak ID pertama yang cocok atau tidak mendeteksinya.
4. **Stateless (Single-Turn) & Tanpa Autentikasi:** Sistem belum menyimpan riwayat percakapan multi-turn (tidak memahami rujukan seperti *"bagaimana dengan tiket yang tadi?"*) dan belum memverifikasi identitas karyawan sehingga siapa pun dapat mengecek status tiket berdasarkan `ticket_id`.
5. **Indeks FAISS di Memori (In-Memory):** Index FAISS dibangun ulang setiap kali container/server dinyalakan. Untuk skala knowledge base yang sangat besar di produksi, index perlu dipersistensikan ke disk atau diganti dengan vector database terkelola.
