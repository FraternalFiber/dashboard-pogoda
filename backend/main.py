from fastapi import FastAPI
import psycopg
from psycopg import OperationalError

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