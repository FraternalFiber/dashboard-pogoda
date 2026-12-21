from fastapi import FastAPI, HTTPException, Header, Response
from fastapi.encoders import jsonable_encoder
import json
import os
from typing import Optional
import psycopg
from pydantic import BaseModel
from psycopg.rows import dict_row
import redis

DB = os.environ["DATABASE_URL"]
REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")
CACHE_TTL = 60

redis_client = redis.Redis.from_url(
    REDIS_URL,
    decode_responses=True,
    socket_connect_timeout=0.5,
    socket_timeout=0.5,
)

def cache_get(key: str):
    try:
        data = redis_client.get(key)
        return json.loads(data) if data else None
    except redis.RedisError:
        return None

def cache_set(key: str, value, ttl: int = CACHE_TTL):
    try:
        redis_client.setex(key, ttl, json.dumps(jsonable_encoder(value)))
    except redis.RedisError:
        pass

def cache_invalidate_city(city: str):
    try:
        name = city.strip().lower()
        redis_client.delete(f"weather:{name}", f"forecast:{name}")
    except redis.RedisError:
        pass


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


class WeatherPut(BaseModel):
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


class WeatherPatch(BaseModel):
    day_offset: int = 0
    temperature: Optional[float] = None
    temp_min: Optional[float] = None
    temp_max: Optional[float] = None
    feels_like: Optional[float] = None
    conditions: Optional[str] = None
    wind_speed: Optional[float] = None
    humidity: Optional[float] = None
    pressure: Optional[float] = None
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
def get_weather(city: str, response: Response):
    cache_key = f"weather:{city.strip().lower()}"
    cached = cache_get(cache_key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return cached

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

    cache_set(cache_key, row)
    response.headers["X-Cache"] = "MISS"

    return row


# GET: prognoza pogody na kolejne 3 dni dla wybranego miasta
@app.get("/weather/{city}/forecast")
def get_forecast(city: str, response: Response):
    cache_key = f"forecast:{city.strip().lower()}"
    cached = cache_get(cache_key)
    if cached is not None:
        response.headers["X-Cache"] = "HIT"
        return cached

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

    cache_set(cache_key, rows)
    response.headers["X-Cache"] = "MISS"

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

            existing_forecast = conn.execute(
                "SELECT id, deleted FROM forecasts WHERE city_id = %s AND day_offset = %s",
                (city_id, weather.day_offset),
            ).fetchone()

            if existing_forecast is not None:
                if not existing_forecast["deleted"]:
                    raise HTTPException(status_code=409, detail="Wpis dla tego miasta i dnia już istnieje")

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
            cache_invalidate_city(weather.city)
            return row

    except psycopg.errors.UniqueViolation:
        raise HTTPException(status_code=409, detail="Wpis dla tego miasta i dnia już istnieje")


# PUT: pełna aktualizacja prognozy dla miasta + zapis do historii
@app.put("/weather/{city}")
def put_weather(
    city: str,
    payload: WeatherPut,
    x_user: Optional[str] = Header(default=None, alias="X-User"),
):
    validate_data(
        Weather(
            city=city,
            day_offset=payload.day_offset,
            temperature=payload.temperature,
            temp_min=payload.temp_min,
            temp_max=payload.temp_max,
            feels_like=payload.feels_like,
            conditions=payload.conditions,
            wind_speed=payload.wind_speed,
            humidity=payload.humidity,
            pressure=payload.pressure,
        )
    )
    user = get_changed_by(payload.changed_by, x_user)

    with psycopg.connect(DB, row_factory=dict_row) as conn:
        existing = conn.execute(
            """
            SELECT f.*, c.name AS city_name
            FROM forecasts f
            JOIN cities c ON f.city_id = c.id
            WHERE lower(c.name) = lower(%s)
              AND f.day_offset = %s
              AND c.deleted = FALSE
              AND f.deleted = FALSE
            """,
            (city, payload.day_offset),
        ).fetchone()

        if existing is None:
            raise HTTPException(status_code=404, detail="Nie znaleziono prognozy dla tego miasta i dnia")

        row = conn.execute(
            """
            UPDATE forecasts
            SET temperature = %s,
                temp_min = %s,
                temp_max = %s,
                feels_like = %s,
                conditions = %s,
                wind_speed = %s,
                humidity = %s,
                pressure = %s
            WHERE id = %s
            RETURNING *
            """,
            (
                payload.temperature,
                payload.temp_min,
                payload.temp_max,
                payload.feels_like,
                payload.conditions.strip(),
                payload.wind_speed,
                payload.humidity,
                payload.pressure,
                existing["id"],
            ),
        ).fetchone()

        conn.execute(
            """
            INSERT INTO history (city_id, forecast_id, action, changed_by, details)
            VALUES (%s, %s, 'UPDATE', %s, %s)
            """,
            (
                existing["city_id"],
                existing["id"],
                user,
                f"Zaktualizowano prognozę (PUT) dla {existing['city_name']}, day_offset={payload.day_offset}",
            ),
        )

        row["city"] = existing["city_name"]
        cache_invalidate_city(existing["city_name"])
        return row


# PATCH: częściowa aktualizacja prognozy dla miasta + zapis do historii
@app.patch("/weather/{city}")
def patch_weather(
    city: str,
    payload: WeatherPatch,
    x_user: Optional[str] = Header(default=None, alias="X-User"),
):
    user = get_changed_by(payload.changed_by, x_user)

    with psycopg.connect(DB, row_factory=dict_row) as conn:
        existing = conn.execute(
            """
            SELECT f.*, c.name AS city_name
            FROM forecasts f
            JOIN cities c ON f.city_id = c.id
            WHERE lower(c.name) = lower(%s)
              AND f.day_offset = %s
              AND c.deleted = FALSE
              AND f.deleted = FALSE
            """,
            (city, payload.day_offset),
        ).fetchone()

        if existing is None:
            raise HTTPException(status_code=404, detail="Nie znaleziono prognozy dla tego miasta i dnia")

        fields = [
            "temperature",
            "temp_min",
            "temp_max",
            "feels_like",
            "conditions",
            "wind_speed",
            "humidity",
            "pressure",
        ]

        updated = {}
        changes = []
        for field in fields:
            new_val = getattr(payload, field)
            if new_val is not None:
                if isinstance(new_val, str):
                    new_val = new_val.strip()
                if new_val != existing[field]:
                    changes.append(f"{field}: {existing[field]} -> {new_val}")
                updated[field] = new_val
            else:
                updated[field] = existing[field]

        validate_data(
            Weather(
                city=existing["city_name"],
                day_offset=payload.day_offset,
                **updated,
            )
        )

        row = conn.execute(
            """
            UPDATE forecasts
            SET temperature = %s,
                temp_min = %s,
                temp_max = %s,
                feels_like = %s,
                conditions = %s,
                wind_speed = %s,
                humidity = %s,
                pressure = %s
            WHERE id = %s
            RETURNING *
            """,
            (
                updated["temperature"],
                updated["temp_min"],
                updated["temp_max"],
                updated["feels_like"],
                updated["conditions"],
                updated["wind_speed"],
                updated["humidity"],
                updated["pressure"],
                existing["id"],
            ),
        ).fetchone()

        details = (
            f"Zmieniono ({', '.join(changes)}) dla {existing['city_name']}, day_offset={payload.day_offset}"
            if changes
            else f"Zaktualizowano prognozę (PATCH, bez zmian wartości) dla {existing['city_name']}, day_offset={payload.day_offset}"
        )

        conn.execute(
            """
            INSERT INTO history (city_id, forecast_id, action, changed_by, details)
            VALUES (%s, %s, 'UPDATE', %s, %s)
            """,
            (existing["city_id"], existing["id"], user, details),
        )

        row["city"] = existing["city_name"]
        cache_invalidate_city(existing["city_name"])
        return row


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

    cache_invalidate_city(city_row["name"])
    return {"status": "deleted"}


# GET: cała historia zmian
@app.get("/history")
def get_all_history():
    sql = """
        SELECT
            h.id,
            COALESCE(h.city_id, f.city_id) AS city_id,
            COALESCE(c.name, fc.name) AS city,
            h.forecast_id,
            f.day_offset,
            h.action,
            h.changed_by,
            h.changed_at,
            h.details
        FROM history h
        LEFT JOIN forecasts f ON h.forecast_id = f.id
        LEFT JOIN cities c ON h.city_id = c.id
        LEFT JOIN cities fc ON f.city_id = fc.id
        ORDER BY h.changed_at DESC, h.id DESC
    """
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        rows = conn.execute(sql).fetchall()
    return rows


# GET: historia zmian dla konkretnego miasta
@app.get("/weather/{city}/history")
@app.get("/{city}/history")
def get_city_history(city: str):
    with psycopg.connect(DB, row_factory=dict_row) as conn:
        city_row = conn.execute(
            "SELECT id, name FROM cities WHERE lower(name) = lower(%s)",
            (city,),
        ).fetchone()

        if city_row is None:
            raise HTTPException(status_code=404, detail="Nie znaleziono takiego miasta")

        sql = """
            SELECT
                h.id,
                COALESCE(h.city_id, f.city_id) AS city_id,
                COALESCE(c.name, fc.name) AS city,
                h.forecast_id,
                f.day_offset,
                h.action,
                h.changed_by,
                h.changed_at,
                h.details
            FROM history h
            LEFT JOIN forecasts f ON h.forecast_id = f.id
            LEFT JOIN cities c ON h.city_id = c.id
            LEFT JOIN cities fc ON f.city_id = fc.id
            WHERE COALESCE(h.city_id, f.city_id) = %s
            ORDER BY h.changed_at DESC, h.id DESC
        """
        rows = conn.execute(sql, (city_row["id"],)).fetchall()

    return rows

# GET: lista wszystkich aktywnych prognoz (do listy wyboru w panelu)
@app.get("/forecasts")
def get_all_forecasts(city: Optional[str] = None):
    if city is not None and city.strip() != "":
        sql = """
            SELECT f.id, c.name AS city, f.day_offset, f.temperature, f.conditions
            FROM forecasts f
            JOIN cities c ON f.city_id = c.id
            WHERE f.deleted = FALSE
              AND c.deleted = FALSE
              AND lower(c.name) = lower(%s)
            ORDER BY f.day_offset
        """
        params = (city.strip(),)
    else:
        sql = """
            SELECT f.id, c.name AS city, f.day_offset, f.temperature, f.conditions
            FROM forecasts f
            JOIN cities c ON f.city_id = c.id
            WHERE f.deleted = FALSE AND c.deleted = FALSE
            ORDER BY c.name, f.day_offset
        """
        params = ()

    with psycopg.connect(DB, row_factory=dict_row) as conn:
        rows = conn.execute(sql, params).fetchall()
    return rows

# DELETE: soft-delete pojedynczej prognozy po ID + zapis do historii
@app.delete("/forecasts/{forecast_id}")
def delete_forecast_by_id(
    forecast_id: int,
    changed_by: Optional[str] = None,
    x_user: Optional[str] = Header(default=None, alias="X-User"),
):
    user = get_changed_by(changed_by, x_user)

    with psycopg.connect(DB, row_factory=dict_row) as conn:
        row = conn.execute(
            """
            UPDATE forecasts f
            SET deleted = TRUE
            FROM cities c
            WHERE f.id = %s
              AND f.city_id = c.id
              AND f.deleted = FALSE
              AND c.deleted = FALSE
            RETURNING f.id, f.city_id, f.day_offset, c.name AS city
            """,
            (forecast_id,),
        ).fetchone()

        if row is None:
            raise HTTPException(status_code=404, detail="Nie znaleziono takiego wpisu")

        conn.execute(
            """
            INSERT INTO history (city_id, forecast_id, action, changed_by, details)
            VALUES (%s, %s, 'DELETE', %s, %s)
            """,
            (
                row["city_id"],
                row["id"],
                user,
                f"Usunięto prognozę dla {row['city']}, day_offset={row['day_offset']}",
            ),
        )

    cache_invalidate_city(row["city"])
    return {"status": "deleted", "id": row["id"]}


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
