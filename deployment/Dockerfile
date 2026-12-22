FROM python:3.11-slim

WORKDIR /app

# OCR for scanned PDFs
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY deployment/gradio_app.py ./deployment/gradio_app.py

RUN useradd --create-home app && mkdir /data && chown app /data
ENV SUMMARIQ_DB_PATH=/data/summariq.db
USER app

EXPOSE 8000
CMD ["uvicorn", "src.app:app", "--host", "0.0.0.0", "--port", "8000"]
