# 1. Wspólne
FROM python:3.12-slim AS base
WORKDIR /app

RUN apt-get update && apt-get install -y curl && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt


# 2. Testy
FROM base AS test
RUN pip install --no-cache-dir pytest httpx2
COPY . .
CMD ["pytest", "-v", "-p", "no:cacheprovider", "-W", "ignore:The opentelemetry._logs module is deprecated:DeprecationWarning"]


# 3. Obraz produkcyjny
FROM base AS prod
COPY main.py .

RUN useradd --create-home app
USER app

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
