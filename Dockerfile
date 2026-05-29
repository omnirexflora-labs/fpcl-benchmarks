FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /workspace

COPY pyproject.toml README.md ./
RUN python -m pip install --no-cache-dir -U pip \
    && python -m pip install --no-cache-dir -e .

COPY benchmarks ./benchmarks
COPY scripts ./scripts

RUN chmod +x scripts/*.sh

CMD ["bash", "scripts/run_benchmarks.sh"]
