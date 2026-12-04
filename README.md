# Dashboard pogodowy

39. Dashboard danych pogodowych


## Format wymiany danych w .JSON
### Struktura
```python
class Weather(BaseModel):
    city: str
    day_offset: int
    temperature: float
    feels_like: float
    conditions: str
    wind_speed: float
    humidity: float
    pressure: float
```
### Opis
- `city` - nazwa miasta, którego dane pobieramy
- `day_offset` - uwzględnia dla jakiego dnia pogoda jest wyświetlana (0 - dzisiaj, 1 - jutro itd.)
- `temperature` - średnia temperatura [°C]
- `temp_min` - temperatura minimalna [°C]
- `temp_max` - temperatura maksymalna [°C]
- `feels_like` - temperatura odczuwalna [°C]
- `conditions` - słowny opis warunków
- `wind_speed` - prędkość wiatru [m/s]
- `humidity` - wilotność [%]
- `pressure` - ciśnienie atmosferyczne [hPa]

## Endpointy
 
| Metoda | Adres                      | Co robi                                                                                                                                   | Kody odpowiedzi                                                          |
|--------|----------------------------|-------------------------------------------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------------|
| GET    | `/weather/{city}`          | Zwraca aktualną pogodę dla podanego miasta                                                                                                | 200, 404 (brak miasta)                                                   |
| GET    | `/weather/{city}/forecast` | Zwraca prognozę pogody na 3 kolejne dni dla podanego miasta                                                                               | 200, 404 (brak prognozy)                                                 |
| GET    | `/cities?q=...`            | Zwraca listę miast do podpowiedzi w wyszukiwarce: miasta zaczynające się na daną literę lub listę popularnych miast, jeśli `q` jest puste | 200                                                                      |
| POST   | `/weather`                 | Dodaje nowy wpis z pogodą do bazy (jeśli miasta nie ma, to też je dodaje)                                                                 | 200, 400 (błędne dane), 409 (taki wpis już istnieje), 422 (brakuje pola) |
| DELETE | `/weather/{city}`          | Usuwa miasto z bazy                                                                                                                       | 200, 404 (brak miasta)                                                   |
| GET    | `/health`                  | Sprawdza, czy backend działa (używane przez Docker)                                                                                       | 200                                                                      |
| GET    | `/db-test`                 | Sprawdza połączenie z bazą danych                                                                                                         | 200                                                                      |

## Walidacja danych (kod 400)
 
Backend zwraca błąd 400, jeśli:
- nazwa miasta lub opis pogody jest pusty,
- `day_offset` nie jest z zakresu 0-3,
- temperatura jest poza zakresem od -100 do 70 °C,
- `temp_min` jest większa niż `temp_max`,
- prędkość wiatru jest ujemna,
- wilgotność jest poza zakresem 0-100,
- ciśnienie jest poza zakresem 850-1100 hPa.