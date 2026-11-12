# dashboard-pogoda

39. Dashboard danych pogodowych


# Format wymiany danych w .JSON
## Struktura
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
## Opis
- *city* - Nazwa miasta, którego dane pobieramy
- *day_offset* - Uwzględnia dla jakiego dnia pogoda jest wyświetlana. 0 - dzisiaj, 1 - jutro itd.
- *temperature* - temperatura *[°C]*
- *feels_like* - temperatura odczuwalna *[°C]*
- *conditions* - słowny opis warunków
- *wind_speed* - prędkość wiatru *[m/s]*
- *humidity* - wilotność *[%]*
- *pressure* - ciśnienie atmosferyczne *[hPa]*
