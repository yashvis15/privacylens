# Build from the repo root:  docker build -f backend/Dockerfile .
FROM python:3.12-slim

ARG INSTALL_ML=true
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    DATA_DIR=/app/data EVAL_DIR=/app/eval PROMPTS_DIR=/app/backend/prompts \
    DB_PATH=/var/lib/privacylens/privacylens.db CHROMA_PATH=/var/lib/privacylens/chroma \
    HF_HOME=/var/lib/privacylens/hf

WORKDIR /app/backend
COPY backend/requirements.txt backend/requirements-ml.txt ./
RUN pip install -r requirements.txt \
 && if [ "$INSTALL_ML" = "true" ]; then \
      pip install --extra-index-url "$TORCH_INDEX" torch torchvision && pip install -r requirements-ml.txt; \
    fi

COPY backend/app ./app
COPY backend/prompts ./prompts
COPY data /app/data
COPY eval/results /app/eval/results
COPY eval/charts /app/eval/charts

RUN useradd --create-home --uid 1000 app && mkdir -p /var/lib/privacylens && chown -R app /var/lib/privacylens
USER app

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=60s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').status==200 else 1)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
