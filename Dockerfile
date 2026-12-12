FROM python:3.11-slim

WORKDIR /app
COPY . /app
ENV PYTHONPATH=/app/src
EXPOSE 24362
CMD ["python3", "-m", "medbatch", "--db", "/data/custody.db", "serve", "--host", "0.0.0.0", "--port", "24362"]

