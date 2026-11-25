# Unitpool-Mailassistant – Server-Image
FROM python:3.13-slim

# Zeitzone, damit Zeitpläne (z. B. Mo 09:00) deutscher Zeit folgen
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*

# Optional: Claude-Assistent in der Oberfläche (docker compose build --build-arg WITH_CLAUDE=1)
ARG WITH_CLAUDE=0
RUN if [ "$WITH_CLAUDE" = "1" ]; then pip install --no-cache-dir anthropic; fi

RUN useradd --create-home --uid 10001 unitpool && mkdir /data && chown unitpool /data
WORKDIR /app
COPY unitpool_mail ./unitpool_mail

ENV UNITPOOL_HOST=0.0.0.0 \
    UNITPOOL_PORT=8080 \
    UNITPOOL_DATA=/data \
    UNITPOOL_HTTPS=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Europe/Berlin

USER unitpool
VOLUME /data
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/api/health',timeout=4).status==200 else 1)"
CMD ["python", "-m", "unitpool_mail"]
