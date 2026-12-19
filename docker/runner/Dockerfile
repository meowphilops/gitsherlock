FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

RUN pip install --no-cache-dir "pytest>=9.2,<10"

WORKDIR /workspace/repository

CMD ["python", "-m", "pytest", "--version"]
