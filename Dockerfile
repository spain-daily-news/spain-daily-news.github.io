FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DB_PATH=/data/daily-news.db \
    TZ=Europe/Madrid

WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

RUN useradd --uid 1000 --create-home app && mkdir /data && chown app:app /data
USER 1000
VOLUME /data
EXPOSE 8000

# Por defecto arranca la web; el CronJob sobreescribe el comando con `python -m app.ingest`
CMD ["uvicorn", "app.web:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
