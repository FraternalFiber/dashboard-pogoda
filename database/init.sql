-- 1. Tabela z nazwami miast i ich ID
CREATE TABLE IF NOT EXISTS cities (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE
);

-- 2. Tabela z danymi pogodowymi powiązana z tabelą cities
CREATE TABLE IF NOT EXISTS forecasts (
    id SERIAL PRIMARY KEY,
    city_id INTEGER NOT NULL REFERENCES cities(id) ON DELETE CASCADE,
    day_offset INTEGER NOT NULL,
    temperature DOUBLE PRECISION NOT NULL,
    temp_min DOUBLE PRECISION NOT NULL,
    temp_max DOUBLE PRECISION NOT NULL,
    feels_like DOUBLE PRECISION NOT NULL,
    conditions VARCHAR(100) NOT NULL,
    wind_speed DOUBLE PRECISION NOT NULL,
    humidity DOUBLE PRECISION NOT NULL,
    pressure DOUBLE PRECISION NOT NULL,
    UNIQUE (city_id, day_offset)
);

-- Wstawienie unikalnych miast
INSERT INTO cities (name) VALUES
    ('Poznań'),
    ('Warszawa'),
    ('Kraków')
ON CONFLICT (name) DO NOTHING;

-- Wstawienie danych pogodowych z mapowaniem nazwy miasta na city_id
WITH raw_data (
    city_name, day_offset, temperature, temp_min, temp_max,
    feels_like, conditions, wind_speed, humidity, pressure
) AS (
    VALUES
        ('Poznań', 0, 8.5, 5.0, 10.5, 6.0, 'Cloudy', 12.0, 78, 1013),
        ('Poznań', 1, 9.0, 6.5, 11.0, 7.0, 'Rain', 15.0, 85, 1009),
        ('Poznań', 2, 7.0, 4.0, 8.5, 4.5, 'Rain', 18.0, 88, 1006),
        ('Poznań', 3, 10.0, 5.5, 13.0, 8.5, 'Sunny', 9.0, 65, 1015),
        ('Warszawa', 0, 10.0, 6.0, 12.5, 8.0, 'Sunny', 8.0, 60, 1016),
        ('Warszawa', 1, 11.5, 7.0, 14.0, 10.0, 'Sunny', 7.0, 58, 1018),
        ('Warszawa', 2, 9.0, 5.5, 11.0, 6.5, 'Cloudy', 14.0, 72, 1012),
        ('Warszawa', 3, 6.5, 1.5, 7.5, 3.0, 'Snow', 20.0, 90, 1004),
        ('Kraków', 0, 7.0, 3.5, 9.0, 5.0, 'Fog', 5.0, 92, 1011),
        ('Kraków', 1, 8.0, 4.5, 10.0, 6.5, 'Cloudy', 10.0, 80, 1010),
        ('Kraków', 2, 12.0, 7.5, 15.0, 11.0, 'Sunny', 6.0, 55, 1017),
        ('Kraków', 3, 13.0, 8.0, 16.5, 12.0, 'Sunny', 5.0, 50, 1019)
)
INSERT INTO forecasts (
    city_id, day_offset, temperature, temp_min, temp_max,
    feels_like, conditions, wind_speed, humidity, pressure
)
SELECT
    c.id,
    r.day_offset,
    r.temperature,
    r.temp_min,
    r.temp_max,
    r.feels_like,
    r.conditions,
    r.wind_speed,
    r.humidity,
    r.pressure
FROM raw_data r
JOIN cities c ON c.name = r.city_name
ON CONFLICT (city_id, day_offset) DO NOTHING;
