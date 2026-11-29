FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 KEMA_DEMO_AUTH=0
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY scripts ./scripts

COPY entrypoint.sh .
RUN chmod +x entrypoint.sh && useradd --system --uid 10001 kema && chown -R kema /srv
USER kema

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/api/livez'%os.environ.get('PORT','8000'),timeout=4)" || exit 1

ENTRYPOINT ["./entrypoint.sh"]
