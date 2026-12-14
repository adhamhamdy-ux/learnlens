FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .

RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --retries 10 --timeout 120 torch --index-url https://download.pytorch.org/whl/cpu

RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --retries 10 --timeout 120 -r requirements.txt

# Reinstall the packages that came out corrupted, bypassing the pip cache
RUN pip install --force-reinstall --no-cache-dir --retries 10 --timeout 120 "uvicorn[standard]" fastapi starlette pydantic

# Fail the build early if the key imports are broken
RUN python -c "import uvicorn.main, fastapi, qdrant_client, sentence_transformers, fitz, faiss, sqlalchemy, jwt, bcrypt, openai, edge_tts; print('imports ok')"

COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]