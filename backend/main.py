from fastapi import FastAPI, HTTPException, Header
import os
from typing import Optional
import psycopg
from pydantic import BaseModel
from psycopg.rows import dict_row

DB = os.environ["DATABASE_URL"]


class Weather(BaseModel):
    city: str
    day_offset: int
    temperature: float
    temp_min: float
    temp_max: float
    feels_like: float
    conditions: str
    wind_speed: float
    humidity: float
    pressure: float
    changed_by: Optional[str] = None


def get_changed_by(changed_by: Optional[str], x_user: Optional[str]) -> str:
    user = (changed_by or x_user or "anonymous").strip()
    return user if user else "anonymous"


def validate_data(weather: Weather):
    if weather.city.strip() == "":
        raise HTTPException(status_code=400, detail="Nazwa miasta nie może być pusta")
    if weather.conditions.strip() == "":
        raise HTTPException(status_code=400, detail="Opis warunków pogodowych nie może być pusty")
    if weather.day_offset < 0 or weather.day_offset > 3:
        raise HTTPException(status_code=400, detail="Parametr day_offset musi być w zakresie 0-3")
    if weather.temperature < -100 or weather.temperature > 70:
        raise HTTPException(status_code=400, detail="Temperatura musi być w zakresie od -100 do 70 (°C)")
    if weather.temp_min < -100 or weather.temp_min > 70:
        raise HTTPException(status_code=400, detail="Temperatura minimalna musi być w zakresie od -100 do 70 (°C)")
    if weather.temp_max < -100 or weather.temp_max > 70:
        raise HTTPException(status_code=400, detail="Temperatura maksymalna musi być w zakresie od -100 do 70 (°C)")
    if weather.temp_min > weather.temp_max:
        raise HTTPException(status_code=400, detail="Temperatura minimalna nie może być większa niż maksymalna")
    if weather.feels_like < -100 or weather.feels_like > 70:
        raise HTTPException(status_code=400, detail="Temperatura odczuwalna musi być w zakresie od -100 do 70 (°C)")
    if weather.wind_speed < 0:
        raise HTTPException(status_code=400, detail="Prędkość wiatru nie może być ujemna")
    if weather.humidity < 0 or weather.humidity > 100:
        raise HTTPException(status_code=400, detail="Wilgotność musi być w zakresie 0-100 (%)")
    if weather.pressure < 850 or weather.pressure > 1100:
        raise HTTPException(status_code=400, detail="Ciśnienie musi być w zakresie 850-1100 (hPa)")


app = FastAPI(title="Dashboard Pogodowy", root_path="/api")


@app.get("/")
def root():
    return {"status": "ok"}


# GET: aktualna pogoda dla wybranego miasta
@app.get("/weather/{city}")
def get_weather(city: str):
    sql = """
        SELECT c.name AS city, f.*
        FROM forecasts f
        JOIN cities c ON f.city_id = c.id
        WHERE lower(c.name) = lower(%s)
          AND f.day_offset = 0
          AND c.deleted = FALSE
          AND f.deleted = FALSE
    """
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        row = conn.execute(sql, (city,)).fetchone()

    if row is None:
        raise HTTPException(status_code=404, detail="Brak prognozy dla tego miasta")
    return row


# GET: prognoza pogody na kolejne 3 dni dla wybranego miasta
@app.get("/weather/{city}/forecast")
def get_forecast(city: str):
    sql = """
        SELECT c.name AS city, f.*
        FROM forecasts f
        JOIN cities c ON f.city_id = c.id
        WHERE lower(c.name) = lower(%s)
          AND f.day_offset > 0
          AND c.deleted = FALSE
          AND f.deleted = FALSE
        ORDER BY f.day_offset
    """
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        rows = conn.execute(sql, (city,)).fetchall()

    if len(rows) == 0:
        raise HTTPException(status_code=404, detail="Brak prognozy dla tego miasta")
    return rows


POPULAR_CITIES = ["Warszawa", "Poznań", "Kraków", "Wrocław", "Gdańsk"]


# GET: lista miast do wyszukiwarki (podpowiedzi)
@app.get("/cities")
def get_cities(q: str = ""):
    q = q.strip()

    with psycopg.connect(DB, row_factory=dict_row) as conn:
        if q == "":
            rows = conn.execute(
                "SELECT name FROM cities WHERE name = ANY(%s) AND deleted = FALSE",
                (POPULAR_CITIES,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT name FROM cities
                WHERE starts_with(lower(name), lower(%s))
                  AND deleted = FALSE
                ORDER BY name
                LIMIT 5
                """,
                (q,),
            ).fetchall()

    names = [row["name"] for row in rows]

    if q == "":
        names.sort(key=POPULAR_CITIES.index)

    return names


# POST: dodanie nowego rekordu do bazy danych + zapis do historii
@app.post("/weather")
def post_weather(
    weather: Weather,
    x_user: Optional[str] = Header(default=None, alias="X-User"),
):
    validate_data(weather)
    user = get_changed_by(weather.changed_by, x_user)

    try:
        with psycopg.connect(DB, row_factory=dict_row) as conn:
            # 1. Sprawdzenie / dodanie / przywrócenie miasta
            city_row = conn.execute(
                "SELECT id, deleted FROM cities WHERE name = %s",
                (weather.city,),
            ).fetchone()

            if city_row is None:
                city_row = conn.execute(
                    "INSERT INTO cities (name) VALUES (%s) RETURNING id",
                    (weather.city,),
                ).fetchone()
                city_id = city_row["id"]
                conn.execute(
                    "INSERT INTO history (city_id, action, changed_by, details) VALUES (%s, 'INSERT', %s, %s)",
                    (city_id, user, f"Dodano miasto {weather.city}"),
                )
            else:
                city_id = city_row["id"]
                if city_row["deleted"]:
                    conn.execute(
                        "UPDATE cities SET deleted = FALSE WHERE id = %s",
                        (city_id,),
                    )
                    conn.execute(
                        "INSERT INTO history (city_id, action, changed_by, details) VALUES (%s, 'UPDATE', %s, %s)",
                        (city_id, user, f"Przywrócono miasto {weather.city}"),
                    )

            # 2. Sprawdzenie czy wpis pogody dla (city_id, day_offset) już istnieje
            existing_forecast = conn.execute(
                "SELECT id, deleted FROM forecasts WHERE city_id = %s AND day_offset = %s",
                (city_id, weather.day_offset),
            ).fetchone()

            if existing_forecast is not None:
                if not existing_forecast["deleted"]:
                    raise HTTPException(status_code=409, detail="Wpis dla tego miasta i dnia już istnieje")

                # Jeśli rekord był wcześniej usunięty (deleted = TRUE), przywracamy go z nowymi danymi
                sql = """
                    UPDATE forecasts
                    SET temperature = %s,
                        temp_min = %s,
                        temp_max = %s,
                        feels_like = %s,
                        conditions = %s,
                        wind_speed = %s,
                        humidity = %s,
                        pressure = %s,
                        deleted = FALSE
                    WHERE id = %s
                    RETURNING *
                """
                values = (
                    weather.temperature,
                    weather.temp_min,
                    weather.temp_max,
                    weather.feels_like,
                    weather.conditions,
                    weather.wind_speed,
                    weather.humidity,
                    weather.pressure,
                    existing_forecast["id"],
                )
                row = conn.execute(sql, values).fetchone()
                conn.execute(
                    """
                    INSERT INTO history (city_id, forecast_id, action, changed_by, details)
                    VALUES (%s, %s, 'INSERT', %s, %s)
                    """,
                    (
                        city_id,
                        row["id"],
                        user,
                        f"Dodano (przywrócono) prognozę dla {weather.city}, day_offset={weather.day_offset}",
                    ),
                )
            else:
                # 3. Wstawiamy nową pogodę dla city_id
                sql = """
                    INSERT INTO forecasts (
                        city_id, day_offset, temperature, temp_min, temp_max,
                        feels_like, conditions, wind_speed, humidity, pressure
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                """
                values = (
                    city_id,
                    weather.day_offset,
                    weather.temperature,
                    weather.temp_min,
                    weather.temp_max,
                    weather.feels_like,
                    weather.conditions,
                    weather.wind_speed,
                    weather.humidity,
                    weather.pressure,
                )
                row = conn.execute(sql, values).fetchone()
                conn.execute(
                    """
                    INSERT INTO history (city_id, forecast_id, action, changed_by, details)
                    VALUES (%s, %s, 'INSERT', %s, %s)
                    """,
                    (
                        city_id,
                        row["id"],
                        user,
                        f"Dodano prognozę dla {weather.city}, day_offset={weather.day_offset}",
                    ),
                )

            row["city"] = weather.city
            return row

    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="Wpis dla tego miasta i dnia już istnieje")


# DELETE: soft-delete miasta i jego prognoz + zapis do historii
@app.delete("/weather/{city}")
def delete_weather(
    city: str,
    changed_by: Optional[str] = None,
    x_user: Optional[str] = Header(default=None, alias="X-User"),
):
    user = get_changed_by(changed_by, x_user)

    with psycopg.connect(DB, row_factory=dict_row) as conn:
        city_row = conn.execute(
            """
            UPDATE cities
            SET deleted = TRUE
            WHERE lower(name) = lower(%s) AND deleted = FALSE
            RETURNING id, name
            """,
            (city,),
        ).fetchone()

        if city_row is None:
            raise HTTPException(status_code=404, detail="Nie znaleziono takiego miasta")

        city_id = city_row["id"]

        deleted_forecasts = conn.execute(
            """
            UPDATE forecasts
            SET deleted = TRUE
            WHERE city_id = %s AND deleted = FALSE
            RETURNING id, day_offset
            """,
            (city_id,),
        ).fetchall()

        conn.execute(
            "INSERT INTO history (city_id, action, changed_by, details) VALUES (%s, 'DELETE', %s, %s)",
            (city_id, user, f"Usunięto miasto {city_row['name']}"),
        )

        for forecast in deleted_forecasts:
            conn.execute(
                """
                INSERT INTO history (city_id, forecast_id, action, changed_by, details)
                VALUES (%s, %s, 'DELETE', %s, %s)
                """,
                (
                    city_id,
                    forecast["id"],
                    user,
                    f"Usunięto prognozę dla {city_row['name']}, day_offset={forecast['day_offset']}",
                ),
            )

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
