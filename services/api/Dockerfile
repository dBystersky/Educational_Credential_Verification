FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

# System deps:
#   libimage-exiftool-perl -> Module 1 metadata extraction (ExifTool)
#   tesseract-ocr(+eng)    -> Module 4 OCR
#   libgl1/libglib2.0-0    -> OpenCV runtime (Module 3, when ML extras are on)
RUN apt-get update && apt-get install -y --no-install-recommends \
        libimage-exiftool-perl \
        tesseract-ocr \
        tesseract-ocr-eng \
        libgl1 \
        libglib2.0-0 \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt requirements-ml.txt ./

# Heavy ML wheels are opt-in so the everyday dev image stays small and fast.
ARG INSTALL_ML=false
RUN pip install --upgrade pip && \
    pip install -r requirements.txt && \
    if [ "$INSTALL_ML" = "true" ]; then pip install -r requirements-ml.txt; fi

COPY . .

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
