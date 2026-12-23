FROM python:3.11-slim

WORKDIR /app

# OCR for scanned PDFs
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY deployment/gradio_app.py deployment/server.py ./deployment/

RUN useradd --create-home app && mkdir /data && chown app /data
ENV SUMMARIQ_DB_PATH=/data/summariq.db GRADIO_ANALYTICS_ENABLED=False
USER app

# The page and the API together. Docker Compose starts them one by one.
EXPOSE 7860
CMD ["python", "-m", "deployment.server"]
