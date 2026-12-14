FROM python:3.13-slim AS wheels
ARG REQUIREMENTS=requirements-dl.txt
WORKDIR /build
COPY requirements.txt requirements-dl.txt ./
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r "$REQUIREMENTS"

FROM python:3.13-slim
ARG REQUIREMENTS=requirements-dl.txt
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENV OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 TF_NUM_INTRAOP_THREADS=2 TF_NUM_INTEROP_THREADS=2
ENV MPLCONFIGDIR=/tmp/retailiq-matplotlib
WORKDIR /app
COPY requirements.txt requirements-dl.txt ./
RUN --mount=type=bind,from=wheels,source=/wheels,target=/wheels pip install --no-cache-dir --no-index --find-links=/wheels -r "$REQUIREMENTS"
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -r /var/lib/apt/lists/*
RUN groupadd --system retailiq && useradd --system --gid retailiq --home-dir /app retailiq && mkdir data artifacts && chown retailiq:retailiq data artifacts
COPY backend backend
COPY retailiq retailiq
COPY scripts scripts
COPY sql sql
COPY alembic.ini ./
USER retailiq
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
