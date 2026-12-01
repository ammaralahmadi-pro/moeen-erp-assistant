# Hugging Face Space (SDK: Docker). Paste this file as `Dockerfile` in a new Space.
# Settings -> Variables and secrets: add the secret GEMINI_API_KEY (the key lives only there, never in the repo).
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 user
USER user
ENV PATH=/home/user/.local/bin:$PATH
WORKDIR /home/user/app
# Pull the public repo at build time. Rebuild the Space (Factory rebuild) to pick up newer commits.
RUN git clone --depth 1 https://github.com/ammaralahmadi-pro/moeen-erp-assistant.git .
RUN pip install --no-cache-dir -r requirements.txt
# Real Gemini when the secret exists; if it fails (quota, bad key) the scripted stand-in answers, so the page never breaks.
ENV LLM_PROVIDER=gemini \
    GEMINI_MODEL=gemini-3.1-flash-lite \
    LLM_FALLBACK=scripted \
    MOEEN_RATE_PER_MIN=20
EXPOSE 7860
CMD ["sh", "-c", "[ -n \"$GEMINI_API_KEY\" ] || export LLM_PROVIDER=scripted; exec uvicorn service:app --host 0.0.0.0 --port 7860"]
