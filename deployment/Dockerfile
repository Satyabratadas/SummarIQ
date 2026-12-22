FROM python:3.11-slim

WORKDIR /app

# tesseract: OCR for scanned PDFs. texlive, ghostscript, imagemagick: equation images.
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    texlive-latex-extra \
    texlive-fonts-recommended \
    texlive-pictures \
    ghostscript \
    imagemagick \
    && rm -rf /var/lib/apt/lists/* \
    # Debian blocks ImageMagick from reading PDFs, which breaks equation images.
    && find /etc/ImageMagick-* -name policy.xml \
       -exec sed -i 's/rights="none" pattern="PDF"/rights="read" pattern="PDF"/' {} +

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY deployment/gradio_app.py ./deployment/gradio_app.py

RUN useradd --create-home app
USER app

EXPOSE 8000
CMD ["uvicorn", "src.app:app", "--host", "0.0.0.0", "--port", "8000"]
