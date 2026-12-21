# Dashboard pogodowy

Projekt na studia (temat 39). Skonteneryzowana aplikacja do sprawdzania aktualnej pogody i prognozy na 3 dni dla polskich miast, z panelem do zarządzania wpisami oraz historią zmian w bazie.

## Kontenery

| Usługa | Kontener | Technologie | Porty | Opis |
|---|---|---|---|---|
| `frontend` | `frontend` | Nginx, HTML, CSS, JS | `8080:80` | Interfejs użytkownika i proxy dla `/api` |
| `backend` | `backend` | Python 3.12, FastAPI, Psycopg, Uvicorn | – | REST API, walidacja i logowanie historii (tylko w sieci wewnętrznej) |
| `db` | `postgres_db` | PostgreSQL 16 (`alpine`) | – | Baza danych (tylko w sieci wewnętrznej) |
| `redis` | `redis_cache` | Redis 7 (`alpine`) | – | Cache dla odpowiedzi pogodowych (tylko w sieci wewnętrznej) |

Komunikacja jest rozdzielona na dwie sieci: `web_net` (`frontend` ↔ `backend`) oraz `db_net` (`backend` ↔ `db` oraz `backend` ↔ `redis`), więc frontend nie ma bezpośredniego dostępu do bazy ani do cache. Dane PostgreSQL trzymane są w wolumenie `pgdata`.

## Uruchomienie

Wymagany jest Docker oraz Docker Compose.

1. Skopiuj plik ze zmiennymi środowiskowymi:

   ```bash
   cp .env.example .env
   ```

2. Zbuduj i uruchom kontenery:

   ```bash
   docker compose up --build
   ```

Po uruchomieniu aplikacja działa pod adresem: http://localhost:8080

Przydatne komendy:
- `docker compose watch` – automatyczna synchronizacja zmian we `frontend/data`
- `docker compose down` – zatrzymanie kontenerów (dodaj `-v`, żeby wyczyścić bazę)

## Struktura projektu

```text
.
├── backend
│   ├── Dockerfile
│   ├── main.py             # API FastAPI i modele danych
│   └── requirements.txt
├── database
│   ├── Dockerfile
│   └── init.sql            # Schemat bazy i dane startowe
├── frontend
│   ├── data
│   │   ├── index.html      # Aktualna pogoda
│   │   ├── forecast.html   # Prognoza na 3 dni
│   │   ├── panel.html      # Dodawanie i usuwanie prognoz
│   │   ├── history.html    # Historia zmian
│   │   ├── kamien.html
│   │   ├── script.js
│   │   └── style.css
│   ├── Dockerfile
│   └── nginx.conf
├── docker-compose.yml
├── .env.example
├── README.md
└── test_api.sh
```

## Format danych i walidacja

### Model JSON (`POST /weather`)

```python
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
```

W `PUT /weather/{city}` pomijane jest pole `city` (idzie w URL), a w `PATCH /weather/{city}` wszystkie pola poza `day_offset` (domyślnie `0`) są opcjonalne. Autora zmiany można podać w polu `changed_by` albo nagłówku `X-User` (domyślnie `anonymous`).

**Opis pól:**
- `city` – nazwa miasta
- `day_offset` – dzień prognozy (`0` – dzisiaj, `1` – jutro, `2` – pojutrze, `3` – za 3 dni)
- `temperature` – średnia temperatura [°C]
- `temp_min`, `temp_max` – temperatura minimalna i maksymalna [°C]
- `feels_like` – temperatura odczuwalna [°C]
- `conditions` – opis warunków (np. `Sunny`, `Cloudy`, `Rain`, `Snow`, `Fog`, `Windy`)
- `wind_speed` – prędkość wiatru [km/h]
- `humidity` – wilgotność [%]
- `pressure` – ciśnienie atmosferyczne [hPa]

### Walidacja (kod `400`)

Backend odrzuca zapytanie, jeśli:
- `city` lub `conditions` jest puste,
- `day_offset` jest poza zakresem `0–3`,
- `temperature`, `temp_min`, `temp_max` lub `feels_like` jest poza zakresem `-100` do `70` °C,
- `temp_min > temp_max`,
- `wind_speed < 0`,
- `humidity` jest poza zakresem `0–100` %,
- `pressure` jest poza zakresem `850–1100` hPa.

## Endpointy

Wszystkie ścieżki w FastAPI mają `root_path="/api"` (przez Nginx dostępne pod `/api/...`).

| Metoda | Adres | Opis | Kody odpowiedzi |
|---|---|---|---|
| `GET` | `/` | Status API | `200` |
| `GET` | `/weather/{city}` | Aktualna pogoda dla miasta (`day_offset = 0`) | `200`, `404` |
| `GET` | `/weather/{city}/forecast` | Prognoza na 3 kolejne dni (`day_offset` 1–3) | `200`, `404` |
| `GET` | `/cities?q=...` | Podpowiedzi miast do wyszukiwarki (max 5 lub lista popularnych przy pustym `q`) | `200` |
| `GET` | `/forecasts?city=...` | Lista aktywnych prognoz (opcjonalnie filtr po mieście) | `200` |
| `POST` | `/weather` | Dodanie prognozy (i miasta, jeśli nie istnieje; przywraca też soft-delete) | `200`, `400`, `409`, `422` |
| `PUT` | `/weather/{city}` | Pełna aktualizacja prognozy dla danego `day_offset` | `200`, `400`, `404`, `422` |
| `PATCH` | `/weather/{city}` | Częściowa aktualizacja wybranych pól prognozy | `200`, `400`, `404`, `422` |
| `DELETE` | `/weather/{city}` | Soft-delete miasta i jego prognoz | `200`, `404` |
| `DELETE` | `/forecasts/{forecast_id}` | Soft-delete pojedynczej prognozy po ID | `200`, `404` |
| `GET` | `/history` | Pełna historia zmian | `200` |
| `GET` | `/weather/{city}/history` | Historia zmian dla miasta (alias: `GET /{city}/history`) | `200`, `404` |
| `GET` | `/health` | Healthcheck dla Dockera | `200` |
| `GET` | `/db-test` | Sprawdzenie połączenia z bazą danych | `200` |

## Baza danych

Przy pierwszym starcie kontenera `db` wykonywany jest plik `database/init.sql`, który tworzy poniższe tabele oraz ładuje dane startowe dla 13 polskich miast (po 4 dni prognozy `day_offset` 0–3). Usuwanie rekordów działa jako soft-delete (`deleted = TRUE`), z kaskadowym usuwaniem po kluczach obcych (`ON DELETE CASCADE`).

| Tabela | Kolumny | Opis |
|---|---|---|
| `cities` | `id`, `name`, `deleted` | Lista miast z unikalną nazwą i flagą usunięcia |
| `forecasts` | `id`, `city_id`, `day_offset`, `temperature`, `temp_min`, `temp_max`, `feels_like`, `conditions`, `wind_speed`, `humidity`, `pressure`, `deleted` | Prognozy powiązane z `cities.id` (unikalna para `city_id` + `day_offset`) |
| `history` | `id`, `city_id`, `forecast_id`, `action`, `changed_by`, `changed_at`, `details` | Dziennik operacji (`INSERT`, `UPDATE`, `DELETE`) z autorem i znacznikiem czasu |

## Cache
W ramach modułu bonusowego zaimplementowano prosty cache w pamięci z użyciem kontenera `redis` (`redis:7-alpine`), działającego wyłącznie w wewnętrznej sieci `db_net`.

- **Zakres cache**: odpowiedzi z endpointów `GET /weather/{city}` oraz `GET /weather/{city}/forecast` (czas życia wpisu `TTL = 60 s`).
- **Inwalidacja cache**: każda operacja modyfikująca dane miasta lub prognozy automatycznie usuwa powiązane klucze z Redisa, aby zapobiec zwracaniu nieaktualnych danych.
- W razie niedostępności Redisa backend nie przerywa działania i pobiera dane bezpośrednio z PostgreSQL.
- Odpowiedzi z endpointów `GET` zwracają nagłówek `X-Cache: MISS` (pobranie z bazy i zapis do cache) lub `X-Cache: HIT` (odczyt bezpośrednio z Redisa).

Sprawdzenie działania w terminalu:
```bash
curl -i http://localhost:8080/api/weather/Poznań
docker compose exec redis redis-cli KEYS "*"
```


## Testy - Wspomagane AI
Ze względu na dużą ilość możliwych błędów wsparte testami, które generowało AI

```bash
docker compose run --rm --build backend-test
```

## Wykorzystanie AI

Podczas pracy nad projektem narzędzia AI pomagały po stronie frontendu (pisanie `style.css` oraz skryptów, m.in. obsługi pola wyszukiwania) i backendu (część funkcji w Pythonie). Dodatkowo przy użyciu AI przygotowano przykładowe dane do bazy oraz zweryfikowano plik `init.sql` pod kątem poprawności.

##### Projekt może zawierać orzechy
