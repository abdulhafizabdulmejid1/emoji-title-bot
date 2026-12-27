FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=7860

# Install Ethiopic, Latin, Arabic, Persian, Devanagari, Cyrillic, CJK & Symbol fonts + ffmpeg
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    fonts-dejavu-core \
    fonts-liberation \
    fonts-noto-core \
    fonts-sil-abyssinica \
    fonts-wqy-zenhei \
    && rm -rf /var/lib/apt/lists/*

# Run as non-root UID 1000
RUN useradd -m -u 1000 user
WORKDIR /app

# Default to lightweight Static PNG stack (safe for 256 MiB free tiers like AletCloud Solo).
# On >= 512 MiB plans, swap requirements-lite.txt -> requirements.txt for Animated VP9 WebM.
COPY --chown=user:user requirements-lite.txt .
RUN pip install --no-cache-dir -r requirements-lite.txt

COPY --chown=user:user . .
RUN mkdir -p /app/data /app/fonts && chown -R user:user /app

USER user
EXPOSE 7860

CMD ["python", "run.py"]
