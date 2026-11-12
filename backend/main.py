from fastapi import FastAPI, HTTPException
import os
import psycopg
from pydantic import BaseModel
from psycopg import OperationalError
from psycopg.rows import dict_row

# pobieranie danych z .env
DB          = os.environ["DATABASE_URL"]  # adres bazy przychodzi z zewnątrz (Compose)
DB_user     = os.environ["POSTGRES_USER"]
DB_passwd   = os.environ["POSTGRES_PASSWORD"]


class Weather(BaseModel):
    city: str
    day_offset: int
    temperature: float
    feels_like: float
    conditions: str
    wind_speed: float
    humidity: float
    pressure: float

FIELDS = (
    "city, day_offset, temperature, feels_like, conditions, wind_speed, humidity, pressure"
)

# Dane testowe
SEED = [
    ("Poznań", 0, 8.5, 6.0, "Cloudy", 12.0, 78, 1013),
    ("Poznań", 1, 9.0, 7.0, "Rain", 15.0, 85, 1009),
    ("Poznań", 2, 7.0, 4.5, "Rain", 18.0, 88, 1006),
    ("Poznań", 3, 10.0, 8.5, "Sunny", 9.0, 65, 1015),
    ("Warszawa", 0, 10.0, 8.0, "Sunny", 8.0, 60, 1016),
    ("Warszawa", 1, 11.5, 10.0, "Sunny", 7.0, 58, 1018),
    ("Warszawa", 2, 9.0, 6.5, "Cloudy", 14.0, 72, 1012),
    ("Warszawa", 3, 6.5, 3.0, "Snow", 20.0, 90, 1004),
    ("Kraków", 0, 7.0, 5.0, "Fog", 5.0, 92, 1011),
    ("Kraków", 1, 8.0, 6.5, "Cloudy", 10.0, 80, 1010),
    ("Kraków", 2, 12.0, 11.0, "Sunny", 6.0, 55, 1017),
    ("Kraków", 3, 13.0, 12.0, "Sunny", 5.0, 50, 1019),
]


def validate_data(weather: Weather):
    if weather.city.strip() == "":
        raise HTTPException(status_code=400, detail="Nazwa miasta nie może być pusta")
    if weather.conditions.strip() == "":
        raise HTTPException(status_code=400, detail="Opis warunków pogodowych nie może być pusty")
    if weather.day_offset < 0 or weather.day_offset > 3:
        raise HTTPException(status_code=400, detail="Parametr day_offset musi być w zakresie 0-3")
    if weather.temperature < -100 or weather.temperature > 70:
        raise HTTPException(status_code=400, detail="Temperatura musi być w zakresie od -100 do 70 (°C)")
    if weather.feels_like < -100 or weather.feels_like > 70:
        raise HTTPException(status_code=400, detail="Temperatura odczuwalna musi być w zakresie od -100 do 70 (°C)")
    if weather.wind_speed < 0:
        raise HTTPException(status_code=400, detail="Prędkość wiatru nie może być ujemna")
    if weather.humidity < 0 or weather.humidity > 100:
        raise HTTPException(status_code=400, detail="Wilgotność musi być w zakresie 0-100 (%)")
    if weather.pressure < 850 or weather.pressure > 1100:
        raise HTTPException(status_code=400, detail="Ciśnienie musi być w zakresie 850-1100 (hPa)")


with psycopg.connect(DB, row_factory=dict_row) as conn:  # przy starcie tworzenie tabeli, jeśli jej jeszcze nie ma
    with conn.cursor() as cur:
        cur.execute("""
                CREATE TABLE IF NOT EXISTS pogoda (
                    id serial PRIMARY KEY,
                    city text NOT NULL,
                    day_offset integer NOT NULL, 
                    temperature real,
                    feels_like real, 
                    conditions text, 
                    wind_speed real, 
                    humidity real, 
                    pressure real,
                    UNIQUE (city, day_offset)
                )
            """)

        cur.execute("SELECT count(*) FROM pogoda")

        if cur.fetchone()["count"] == 0: # wstawianie danych, jeśli tabela jest pusta
            placeholders = ", ".join(["%s"] * len(SEED[0]))
            cur.executemany(f"INSERT INTO pogoda ({FIELDS}) VALUES ({placeholders})", SEED)


app = FastAPI(title="Dashboard Pogodowy", root_path="/api")

@app.get("/")
def root():
    return {"status": "ok"}

# GET: aktualna pogoda dla wybranego miasta
@app.get("/weather/{city}")
def get_weather(city: str):
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        row = conn.execute("SELECT * FROM pogoda WHERE city = %s AND day_offset = 0", (city,)).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Brak prognozy dla tego miasta")
    return row


# GET: prognoza pogody na 3 dni dla wybranego miasta
@app.get("/weather/{city}/forecast")
def get_forecast(city: str):
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        rows = conn.execute("SELECT * FROM pogoda WHERE city = %s AND day_offset > 0 ORDER BY day_offset",
                            (city,)).fetchall()
        if len(rows) == 0:
            raise HTTPException(status_code=404, detail="Brak prognozy dla tego miasta")
        return rows


# POST: dodanie nowego rekordu do bazy danych
@app.post("/weather")
def post_weather(weather: Weather):
    validate_data(weather)

    placeholders = ", ".join(["%s"] * len(SEED[0]))
    values = tuple(weather.model_dump().values())

    try:
        with psycopg.connect(DB, row_factory=dict_row) as conn:
            row = conn.execute(f"INSERT INTO pogoda ({FIELDS}) VALUES ({placeholders}) RETURNING *", values).fetchone()
    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="Wpis dla tego miasta i dnia już istnieje")
    return row


# DELETE: usunięcie miasta z bazy danych
@app.delete("/weather/{city}")
def delete_weather(city: str):
    with psycopg.connect(DB) as conn:
        result = conn.execute("DELETE FROM pogoda WHERE city = %s", (city,))
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Nie znaleziono takiego miasta")
    return {"status": "deleted"}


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

