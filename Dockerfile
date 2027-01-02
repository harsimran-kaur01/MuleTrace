FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend backend
COPY frontend frontend
COPY scripts scripts
RUN python -m scripts.build_models
RUN useradd --create-home app && mkdir data && chown app data
USER app
# keep memory low enough for a 512 MB free host
ENV MALLOC_ARENA_MAX=2 OMP_NUM_THREADS=1
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
