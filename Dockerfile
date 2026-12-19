# Dockerfile untuk IT Helpdesk Assistant API
# Mengikuti pola Sesi 14.2: FROM -> WORKDIR -> COPY requirements -> RUN pip -> COPY app -> EXPOSE -> CMD

FROM python:3.11-slim

WORKDIR /app

# Copy requirements.txt terlebih dahulu agar layer dependency di-cache oleh Docker
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy seluruh source code dan data aplikasi ke dalam container
COPY . .

# Expose port 8000 untuk FastAPI/Uvicorn
EXPOSE 8000

# Jalankan aplikasi FastAPI dengan Uvicorn agar dapat diakses dari luar container
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
