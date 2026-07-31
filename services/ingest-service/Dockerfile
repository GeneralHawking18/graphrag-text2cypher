FROM python:3.13-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock* ./
RUN uv sync --no-dev

COPY src ./src
COPY scripts ./scripts

EXPOSE 8000

CMD ["uv", "run", "--no-dev", "--frozen", "uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
