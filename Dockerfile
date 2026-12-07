FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY carelog ./carelog
COPY web ./web
ENV PYTHONUNBUFFERED=1 PORT=8080
USER 65532
CMD ["sh", "-c", "exec uvicorn carelog.app:app --host 0.0.0.0 --port ${PORT}"]
