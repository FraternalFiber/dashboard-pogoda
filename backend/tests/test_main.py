from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys

import psycopg
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost:5432/test")

import main


class FakeCursor:
    def __init__(self, rows):
        self._rows = rows

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)


class FakeDB:
    def __init__(self):
        self.cities = []
        self.forecasts = []
        self.history = []
        self.next_city_id = 1
        self.next_forecast_id = 1
        self.next_history_id = 1
        self.base_time = datetime(2025, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        self.raise_on_connect = None
        self.raise_unique_violation = False

    def now(self):
        ts = self.base_time + timedelta(seconds=self.next_history_id)
        return ts


class FakeConnection:
    def __init__(self, db: FakeDB):
        self.db = db

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def execute(self, sql, params=()):
        q = " ".join(sql.split())

        if q == "SELECT 1":
            return FakeCursor([(1,)])

        # GET /weather/{city}
        if q.startswith(
            "SELECT c.name AS city, f.* FROM forecasts f JOIN cities c ON f.city_id = c.id "
            "WHERE lower(c.name) = lower(%s) AND f.day_offset = 0"
        ):
            city_name = params[0].lower()
            for f in self.db.forecasts:
                if f["day_offset"] == 0 and not f["deleted"]:
                    c = self._city_by_id(f["city_id"])
                    if c and not c["deleted"] and c["name"].lower() == city_name:
                        return FakeCursor([{"city": c["name"], **f}])
            return FakeCursor([])

        # GET /weather/{city}/forecast
        if q.startswith(
            "SELECT c.name AS city, f.* FROM forecasts f JOIN cities c ON f.city_id = c.id "
            "WHERE lower(c.name) = lower(%s) AND f.day_offset > 0"
        ):
            city_name = params[0].lower()
            rows = []
            for f in self.db.forecasts:
                if f["day_offset"] > 0 and not f["deleted"]:
                    c = self._city_by_id(f["city_id"])
                    if c and not c["deleted"] and c["name"].lower() == city_name:
                        rows.append({"city": c["name"], **f})
            rows.sort(key=lambda r: r["day_offset"])
            return FakeCursor(rows)

        # GET /cities (popularne)
        if q == "SELECT name FROM cities WHERE name = ANY(%s) AND deleted = FALSE":
            allowed = set(params[0])
            rows = [
                {"name": c["name"]}
                for c in self.db.cities
                if c["name"] in allowed and not c["deleted"]
            ]
            return FakeCursor(rows)

        # GET /cities (prefiks)
        if q.startswith("SELECT name FROM cities WHERE starts_with(lower(name), lower(%s))"):
            prefix = params[0].lower()
            rows = [
                {"name": c["name"]}
                for c in self.db.cities
                if not c["deleted"] and c["name"].lower().startswith(prefix)
            ]
            rows.sort(key=lambda r: r["name"])
            return FakeCursor(rows[:5])

        # POST /weather: sprawdzenie miasta
        if q == "SELECT id, deleted FROM cities WHERE name = %s":
            name = params[0]
            for c in self.db.cities:
                if c["name"] == name:
                    return FakeCursor([{"id": c["id"], "deleted": c["deleted"]}])
            return FakeCursor([])

        if q == "INSERT INTO cities (name) VALUES (%s) RETURNING id":
            city = {
                "id": self.db.next_city_id,
                "name": params[0],
                "deleted": False,
            }
            self.db.next_city_id += 1
            self.db.cities.append(city)
            return FakeCursor([{"id": city["id"]}])

        if q == "UPDATE cities SET deleted = FALSE WHERE id = %s":
            c = self._city_by_id(params[0])
            if c:
                c["deleted"] = False
            return FakeCursor([])

        if q == "SELECT id, deleted FROM forecasts WHERE city_id = %s AND day_offset = %s":
            city_id, day_offset = params
            for f in self.db.forecasts:
                if f["city_id"] == city_id and f["day_offset"] == day_offset:
                    return FakeCursor([{"id": f["id"], "deleted": f["deleted"]}])
            return FakeCursor([])

        if q.startswith("INSERT INTO forecasts"):
            if self.db.raise_unique_violation:
                raise psycopg.errors.UniqueViolation("duplicate key")
            (
                city_id,
                day_offset,
                temperature,
                temp_min,
                temp_max,
                feels_like,
                conditions,
                wind_speed,
                humidity,
                pressure,
            ) = params
            forecast = {
                "id": self.db.next_forecast_id,
                "city_id": city_id,
                "day_offset": day_offset,
                "temperature": temperature,
                "temp_min": temp_min,
                "temp_max": temp_max,
                "feels_like": feels_like,
                "conditions": conditions,
                "wind_speed": wind_speed,
                "humidity": humidity,
                "pressure": pressure,
                "deleted": False,
            }
            self.db.next_forecast_id += 1
            self.db.forecasts.append(forecast)
            return FakeCursor([dict(forecast)])

        if q.startswith("UPDATE forecasts SET temperature = %s"):
            if self.db.raise_unique_violation:
                raise psycopg.errors.UniqueViolation("duplicate key")
            (
                temperature,
                temp_min,
                temp_max,
                feels_like,
                conditions,
                wind_speed,
                humidity,
                pressure,
                forecast_id,
            ) = params
            for f in self.db.forecasts:
                if f["id"] == forecast_id:
                    f["temperature"] = temperature
                    f["temp_min"] = temp_min
                    f["temp_max"] = temp_max
                    f["feels_like"] = feels_like
                    f["conditions"] = conditions
                    f["wind_speed"] = wind_speed
                    f["humidity"] = humidity
                    f["pressure"] = pressure
                    if "deleted = FALSE" in q:
                        f["deleted"] = False
                    return FakeCursor([dict(f)])
            return FakeCursor([])

        # PUT / PATCH: pobranie istniejącej prognozy
        if q.startswith("SELECT f.*, c.name AS city_name FROM forecasts f JOIN cities c ON f.city_id = c.id"):
            city_name, day_offset = params
            for f in self.db.forecasts:
                if f["day_offset"] == day_offset and not f["deleted"]:
                    c = self._city_by_id(f["city_id"])
                    if c and not c["deleted"] and c["name"].lower() == city_name.lower():
                        return FakeCursor([{**f, "city_name": c["name"]}])
            return FakeCursor([])

        # DELETE /weather/{city}
        if q.startswith("UPDATE cities SET deleted = TRUE WHERE lower(name) = lower(%s)"):
            city_name = params[0].lower()
            for c in self.db.cities:
                if c["name"].lower() == city_name and not c["deleted"]:
                    c["deleted"] = True
                    return FakeCursor([{"id": c["id"], "name": c["name"]}])
            return FakeCursor([])

        if q.startswith("UPDATE forecasts SET deleted = TRUE WHERE city_id = %s"):
            city_id = params[0]
            deleted_rows = []
            for f in self.db.forecasts:
                if f["city_id"] == city_id and not f["deleted"]:
                    f["deleted"] = True
                    deleted_rows.append({"id": f["id"], "day_offset": f["day_offset"]})
            return FakeCursor(deleted_rows)

        # INSERT INTO history (bez forecast_id)
        if q.startswith("INSERT INTO history (city_id, action, changed_by, details)"):
            city_id, changed_by, details = params
            action = self._extract_action(q)
            self.db.history.append(
                {
                    "id": self.db.next_history_id,
                    "city_id": city_id,
                    "forecast_id": None,
                    "action": action,
                    "changed_by": changed_by,
                    "changed_at": self.db.now(),
                    "details": details,
                }
            )
            self.db.next_history_id += 1
            return FakeCursor([])

        # INSERT INTO history (z forecast_id)
        if q.startswith("INSERT INTO history (city_id, forecast_id, action, changed_by, details)"):
            city_id, forecast_id, changed_by, details = params
            action = self._extract_action(q)
            self.db.history.append(
                {
                    "id": self.db.next_history_id,
                    "city_id": city_id,
                    "forecast_id": forecast_id,
                    "action": action,
                    "changed_by": changed_by,
                    "changed_at": self.db.now(),
                    "details": details,
                }
            )
            self.db.next_history_id += 1
            return FakeCursor([])

        # GET /{city}/history: wyszukanie miasta
        if q == "SELECT id, name FROM cities WHERE lower(name) = lower(%s)":
            city_name = params[0].lower()
            for c in self.db.cities:
                if c["name"].lower() == city_name:
                    return FakeCursor([{"id": c["id"], "name": c["name"]}])
            return FakeCursor([])

        # GET /history oraz GET /{city}/history
        if q.startswith("SELECT h.id, COALESCE(h.city_id, f.city_id) AS city_id"):
            target_city_id = params[0] if params else None
            rows = []
            for h in self.db.history:
                f = self._forecast_by_id(h["forecast_id"]) if h["forecast_id"] is not None else None
                eff_city_id = h["city_id"] if h["city_id"] is not None else (f["city_id"] if f else None)
                if target_city_id is not None and eff_city_id != target_city_id:
                    continue
                c = self._city_by_id(h["city_id"]) if h["city_id"] is not None else None
                fc = self._city_by_id(f["city_id"]) if f is not None else None
                city_name = c["name"] if c else (fc["name"] if fc else None)
                rows.append(
                    {
                        "id": h["id"],
                        "city_id": eff_city_id,
                        "city": city_name,
                        "forecast_id": h["forecast_id"],
                        "day_offset": f["day_offset"] if f else None,
                        "action": h["action"],
                        "changed_by": h["changed_by"],
                        "changed_at": h["changed_at"],
                        "details": h["details"],
                    }
                )
            rows.sort(key=lambda r: (r["changed_at"], r["id"]), reverse=True)
            return FakeCursor(rows)

        # GET /forecasts
        if q.startswith(
            "SELECT f.id, c.name AS city, f.day_offset, f.temperature, f.conditions "
            "FROM forecasts f JOIN cities c ON f.city_id = c.id"
        ):
            filter_city = params[0].lower() if params else None
            rows = []
            for f in self.db.forecasts:
                if f["deleted"]:
                    continue
                c = self._city_by_id(f["city_id"])
                if not c or c["deleted"]:
                    continue
                if filter_city is not None and c["name"].lower() != filter_city:
                    continue
                rows.append(
                    {
                        "id": f["id"],
                        "city": c["name"],
                        "day_offset": f["day_offset"],
                        "temperature": f["temperature"],
                        "conditions": f["conditions"],
                    }
                )
            if filter_city is not None:
                rows.sort(key=lambda r: r["day_offset"])
            else:
                rows.sort(key=lambda r: (r["city"], r["day_offset"]))
            return FakeCursor(rows)

        # DELETE /forecasts/{forecast_id}
        if q.startswith("UPDATE forecasts f SET deleted = TRUE FROM cities c WHERE f.id = %s"):
            forecast_id = params[0]
            for f in self.db.forecasts:
                if f["id"] == forecast_id and not f["deleted"]:
                    c = self._city_by_id(f["city_id"])
                    if c and not c["deleted"]:
                        f["deleted"] = True
                        return FakeCursor(
                            [
                                {
                                    "id": f["id"],
                                    "city_id": c["id"],
                                    "day_offset": f["day_offset"],
                                    "city": c["name"],
                                }
                            ]
                        )
            return FakeCursor([])

        raise AssertionError(f"Nieobsłużone zapytanie SQL w teście: {q}")

    def _city_by_id(self, city_id):
        for c in self.db.cities:
            if c["id"] == city_id:
                return c
        return None

    def _forecast_by_id(self, forecast_id):
        for f in self.db.forecasts:
            if f["id"] == forecast_id:
                return f
        return None

    @staticmethod
    def _extract_action(q: str) -> str:
        for action in ("INSERT", "UPDATE", "DELETE"):
            if f"'{action}'" in q:
                return action
        raise AssertionError(f"Brak akcji w zapytaniu historii: {q}")


@pytest.fixture
def fake_db(monkeypatch):
    db = FakeDB()

    def fake_connect(*args, **kwargs):
        if db.raise_on_connect is not None:
            raise db.raise_on_connect
        return FakeConnection(db)

    monkeypatch.setattr(main.psycopg, "connect", fake_connect)
    return db


@pytest.fixture
def client(fake_db):
    return TestClient(main.app)


def make_payload(**overrides):
    data = {
        "city": "Poznań",
        "day_offset": 0,
        "temperature": 12.5,
        "temp_min": 8.0,
        "temp_max": 16.0,
        "feels_like": 11.0,
        "conditions": "Sunny",
        "wind_speed": 10.0,
        "humidity": 60.0,
        "pressure": 1015.0,
        "changed_by": "tester",
    }
    data.update(overrides)
    return data


# === ENDPOINTY SYSTEMOWE ===

def test_root(client):
    res = client.get("/")
    assert res.status_code == 200
    assert res.json() == {"status": "ok"}


def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"condition": "service_healthy"}


def test_db_test_success(client):
    res = client.get("/db-test")
    assert res.status_code == 200
    assert res.json() == {"status": "connected"}


def test_db_test_error(client, fake_db):
    fake_db.raise_on_connect = RuntimeError("connection refused")
    res = client.get("/db-test")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "err"
    assert "connection refused" in body["message"]


# === POST /weather (SUKCES + WSZYSTKIE BŁĘDY) ===

def test_post_weather_success_and_restore(client):
    res = client.post("/weather", json=make_payload(city="Poznań", day_offset=0))
    assert res.status_code == 200
    data = res.json()
    assert data["city"] == "Poznań"
    assert data["temperature"] == 12.5

    # Soft-delete miasta, a następnie przywrócenie przez POST
    del_res = client.delete("/weather/Poznań", params={"changed_by": "admin"})
    assert del_res.status_code == 200

    restore_res = client.post(
        "/weather",
        json=make_payload(city="Poznań", day_offset=0, temperature=15.0, changed_by="admin"),
    )
    assert restore_res.status_code == 200
    assert restore_res.json()["temperature"] == 15.0


def test_post_weather_duplicate_409(client):
    assert client.post("/weather", json=make_payload()).status_code == 200
    dup = client.post("/weather", json=make_payload())
    assert dup.status_code == 409
    assert "już istnieje" in dup.json()["detail"]


def test_post_weather_unique_violation_409(client, fake_db):
    fake_db.raise_unique_violation = True
    res = client.post("/weather", json=make_payload())
    assert res.status_code == 409
    assert "już istnieje" in res.json()["detail"]


@pytest.mark.parametrize(
    "field, value",
    [
        ("city", "   "),
        ("conditions", "   "),
        ("day_offset", -1),
        ("day_offset", 4),
        ("temperature", -101),
        ("temperature", 71),
        ("temp_min", -101),
        ("temp_min", 71),
        ("temp_max", -101),
        ("temp_max", 71),
        ("feels_like", -101),
        ("feels_like", 71),
        ("wind_speed", -0.1),
        ("humidity", -1),
        ("humidity", 101),
        ("pressure", 849.9),
        ("pressure", 1100.1),
    ],
)
def test_post_weather_validation_errors_400(client, field, value):
    res = client.post("/weather", json=make_payload(**{field: value}))
    assert res.status_code == 400


def test_post_weather_temp_min_greater_than_max_400(client):
    res = client.post("/weather", json=make_payload(temp_min=20.0, temp_max=10.0))
    assert res.status_code == 400
    assert "minimalna nie może być większa" in res.json()["detail"]


def test_post_weather_invalid_schema_422(client):
    res = client.post("/weather", json={"city": "Poznań"})
    assert res.status_code == 422


# === GET /weather/{city} i GET /weather/{city}/forecast ===

def test_get_current_weather_success_and_404(client):
    # Brak miasta -> 404
    assert client.get("/weather/Nieznane").status_code == 404

    # Tylko day_offset=1 -> dla aktualnej pogody (day_offset=0) nadal 404
    client.post("/weather", json=make_payload(city="Gdańsk", day_offset=1))
    assert client.get("/weather/Gdańsk").status_code == 404

    # Dodanie day_offset=0 -> 200 (case-insensitive)
    client.post("/weather", json=make_payload(city="Gdańsk", day_offset=0))
    res = client.get("/weather/gdańsk")
    assert res.status_code == 200
    assert res.json()["city"] == "Gdańsk"
    assert res.json()["day_offset"] == 0


def test_get_forecast_success_and_404(client):
    assert client.get("/weather/Kraków/forecast").status_code == 404

    # Tylko day_offset=0 -> brak prognozy na kolejne dni -> 404
    client.post("/weather", json=make_payload(city="Kraków", day_offset=0))
    assert client.get("/weather/Kraków/forecast").status_code == 404

    # Dodanie dni 2 i 1 -> wynik posortowany po day_offset
    client.post("/weather", json=make_payload(city="Kraków", day_offset=2))
    client.post("/weather", json=make_payload(city="Kraków", day_offset=1))
    res = client.get("/weather/kraków/forecast")
    assert res.status_code == 200
    days = [item["day_offset"] for item in res.json()]
    assert days == [1, 2]


# === GET /cities ===

def test_get_cities(client):
    for city in ["Gdańsk", "Warszawa", "Wrocław", "Poznań", "Kraków", "Katowice", "Kielce", "Koszalin", "Konin", "Kalisz", "Koło"]:
        client.post("/weather", json=make_payload(city=city, day_offset=0))

    # Puste q -> popularne miasta w kolejności POPULAR_CITIES
    res_popular = client.get("/cities")
    assert res_popular.status_code == 200
    assert res_popular.json() == ["Warszawa", "Poznań", "Kraków", "Wrocław", "Gdańsk"]

    # Wyszukiwanie po prefiksie (case-insensitive, limit 5, alfabetycznie)
    res_prefix = client.get("/cities", params={"q": "k"})
    assert res_prefix.status_code == 200
    assert len(res_prefix.json()) == 5
    assert res_prefix.json() == ["Kalisz", "Katowice", "Kielce", "Konin", "Koszalin"]

    # Brak dopasowań
    res_empty = client.get("/cities", params={"q": "xyz"})
    assert res_empty.status_code == 200
    assert res_empty.json() == []


# === PUT /weather/{city} ===

def test_put_weather_success_and_errors(client):
    put_body = make_payload(day_offset=0, temperature=22.0, temp_min=15.0, temp_max=25.0)
    put_body.pop("city")

    # Brak rekordu -> 404
    assert client.put("/weather/Warszawa", json=put_body).status_code == 404

    client.post("/weather", json=make_payload(city="Warszawa", day_offset=0))

    # Błąd walidacji -> 400
    bad_body = dict(put_body, pressure=500.0)
    assert client.put("/weather/Warszawa", json=bad_body).status_code == 400

    # Błąd schematu -> 422
    assert client.put("/weather/Warszawa", json={"temperature": 20.0}).status_code == 422

    # Sukces -> 200
    res = client.put("/weather/warszawa", json=put_body)
    assert res.status_code == 200
    assert res.json()["temperature"] == 22.0
    assert res.json()["city"] == "Warszawa"


# === PATCH /weather/{city} ===

def test_patch_weather_success_and_errors(client):
    # Brak rekordu -> 404
    assert client.patch("/weather/Wrocław", json={"day_offset": 0, "temperature": 18.0}).status_code == 404

    client.post("/weather", json=make_payload(city="Wrocław", day_offset=0, temp_min=5.0, temp_max=15.0))

    # Błąd walidacji po scaleniu (temp_min > istniejącego temp_max=15.0) -> 400
    res_400 = client.patch("/weather/Wrocław", json={"day_offset": 0, "temp_min": 18.0})
    assert res_400.status_code == 400

    # Sukces bez zmian wartości -> 200
    res_noop = client.patch("/weather/Wrocław", json={"day_offset": 0})
    assert res_noop.status_code == 200

    # Sukces ze zmianą -> 200
    res_ok = client.patch("/weather/wrocław", json={"day_offset": 0, "temperature": 19.5, "conditions": "Cloudy"})
    assert res_ok.status_code == 200
    assert res_ok.json()["temperature"] == 19.5
    assert res_ok.json()["conditions"] == "Cloudy"


# === GET /forecasts oraz DELETE /forecasts/{id} i DELETE /weather/{city} ===

def test_forecasts_and_deletes_success_and_404(client):
    p1 = client.post("/weather", json=make_payload(city="Łódź", day_offset=0)).json()
    p2 = client.post("/weather", json=make_payload(city="Łódź", day_offset=1)).json()
    client.post("/weather", json=make_payload(city="Szczecin", day_offset=0))

    # Wszystkie aktywne prognozy
    res_all = client.get("/forecasts")
    assert res_all.status_code == 200
    assert len(res_all.json()) == 3

    # Filtrowanie po mieście
    res_city = client.get("/forecasts", params={"city": "łódź"})
    assert res_city.status_code == 200
    assert [r["day_offset"] for r in res_city.json()] == [0, 1]

    # Usunięcie pojedynczej prognozy po ID
    del_one = client.delete(f"/forecasts/{p1['id']}", params={"changed_by": "moderator"})
    assert del_one.status_code == 200
    assert del_one.json() == {"status": "deleted", "id": p1["id"]}

    # Ponowne usunięcie tej samej prognozy / nieistniejące ID -> 404
    assert client.delete(f"/forecasts/{p1['id']}").status_code == 404
    assert client.delete("/forecasts/99999").status_code == 404

    # Usunięcie miasta (soft-delete miasta i pozostałej prognozy p2)
    del_city = client.delete("/weather/Łódź")
    assert del_city.status_code == 200
    assert del_city.json() == {"status": "deleted"}

    # Ponowne usunięcie tego samego / nieistniejącego miasta -> 404
    assert client.delete("/weather/Łódź").status_code == 404
    assert client.delete("/weather/Nieistniejące").status_code == 404

    # Po usunięciu miasta nie można już usunąć prognozy p2 ani pobrać prognoz
    assert client.delete(f"/forecasts/{p2['id']}").status_code == 404
    assert client.get("/weather/Łódź").status_code == 404


# === HISTORIA ZMIAN OD KLIENTA (GET /history, GET /weather/{city}/history, GET /{city}/history) ===

def test_client_changes_history_flow(client):
    # Pusta historia na start
    assert client.get("/history").json() == []
    assert client.get("/weather/Toruń/history").status_code == 404
    assert client.get("/Toruń/history").status_code == 404

    # 1. Klient dodaje prognozę (changed_by w body)
    post_res = client.post(
        "/weather",
        json=make_payload(city="Toruń", day_offset=0, temperature=10.0, changed_by="klient_jan"),
    )
    assert post_res.status_code == 200
    forecast_id = post_res.json()["id"]

    # 2. Klient modyfikuje prognozę (użytkownik przekazany w nagłówku X-User)
    patch_res = client.patch(
        "/weather/Toruń",
        headers={"X-User": "klient_ania"},
        json={"day_offset": 0, "temperature": 14.0, "conditions": "Rain"},
    )
    assert patch_res.status_code == 200

    # 3. Klient usuwa prognozę (domyślny anonymous, gdy brak changed_by i X-User)
    del_res = client.delete(f"/forecasts/{forecast_id}")
    assert del_res.status_code == 200

    # Sprawdzenie globalnej historii i endpointu dla miasta
    hist_all = client.get("/history")
    hist_city_1 = client.get("/weather/Toruń/history")
    hist_city_2 = client.get("/toruń/history")

    assert hist_all.status_code == 200
    assert hist_city_1.status_code == 200
    assert hist_city_2.status_code == 200

    entries = hist_city_1.json()
    assert entries == hist_city_2.json()
    assert len(entries) == 4  # DELETE prognozy, UPDATE prognozy, INSERT prognozy, INSERT miasta (od najnowszej)

    assert entries[0]["action"] == "DELETE"
    assert entries[0]["changed_by"] == "anonymous"
    assert entries[0]["forecast_id"] == forecast_id

    assert entries[1]["action"] == "UPDATE"
    assert entries[1]["changed_by"] == "klient_ania"
    assert "temperature: 10.0 -> 14.0" in entries[1]["details"]
    assert "conditions: Sunny -> Rain" in entries[1]["details"]

    assert entries[2]["action"] == "INSERT"
    assert entries[2]["changed_by"] == "klient_jan"
    assert entries[2]["forecast_id"] == forecast_id

    assert entries[3]["action"] == "INSERT"
    assert entries[3]["changed_by"] == "klient_jan"
    assert entries[3]["forecast_id"] is None