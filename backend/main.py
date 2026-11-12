from fastapi import FastAPI
import os
import psycopg
from psycopg import OperationalError

# pobieranie danych z .env
DB          = os.environ["DATABASE_URL"]  # adres bazy przychodzi z zewnątrz (Compose)
DB_user     = os.environ["POSTGRES_USER"]
DB_passwd   = os.environ["POSTGRES_PASSWORD"]



with psycopg.connect(DB) as conn:  # przy starcie: tabela, jeśli jej jeszcze nie ma
    conn.execute("CREATE TABLE IF NOT EXISTS pomiary (id serial, city text, temperature real, condition text)")


app = FastAPI(title="Dashboard Pogodowy", root_path="/api")

@app.get("/")
def root():
    return {"status": "ok"}

@app.get("/weather")
def get_weather():
    return [
        {"id": 1, "city": "Poznań", "temperature": 15.5, "condition": "Cloudy"},
        {"id": 2, "city": "Warszawa", "temperature": 18.0, "condition": "Sunny"}
    ]

@app.get("/db-test")
def test_database():
    try:
        with psycopg.connect(DB) as conn:
            conn.execute("SELECT 1")
        return {"status": "connected"}
    except Exception as e:
        return {"status": "err", "message": str(e)}

@app.get("/health")
def health_check():
    return {"condition": "service_healthy"}

