FROM python:3.12-slim
WORKDIR /app
COPY server.py /app/server.py
ENTRYPOINT ["python", "-u", "/app/server.py"]
