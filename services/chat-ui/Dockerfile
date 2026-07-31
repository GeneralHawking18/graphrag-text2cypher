# services/chat-ui/Dockerfile
FROM python:3.13-slim

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock* ./
# No [dependency-groups] dev section exists in this service (no test suite,
# no LangChain/DB clients), so there is nothing for --no-dev to exclude here
# the way the FastAPI services do at build time.
RUN uv sync

COPY app.py chainlit.md ./

EXPOSE 8000

# --frozen at container start (mirrors the FastAPI services' corrected CMD)
# stops uv from re-resolving/re-locking against the network on every
# container boot; the env was already synced from the committed uv.lock in
# the RUN step above. --headless stops chainlit from trying to open a
# browser inside the container.
CMD ["uv", "run", "--frozen", "chainlit", "run", "app.py", "--headless", "--host", "0.0.0.0", "--port", "8000"]
