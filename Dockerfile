FROM node:22-slim AS page
WORKDIR /page
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3.11-slim

WORKDIR /app

# OCR for scanned PDFs
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY deployment/web.py deployment/server.py ./deployment/
COPY --from=page /page/dist ./frontend/dist

RUN useradd --create-home app && mkdir /data && chown app /data
ENV SUMMARIQ_DB_PATH=/data/summariq.db
USER app

# The page and the API together.
EXPOSE 7860
CMD ["python", "-m", "deployment.server"]
