-- 1. Tabela z nazwami miast i ich ID
CREATE TABLE IF NOT EXISTS cities (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    deleted BOOLEAN NOT NULL DEFAULT FALSE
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
    deleted BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (city_id, day_offset)
);

-- 3. Tabela historii zmian powiązana z zasobami
CREATE TABLE IF NOT EXISTS history (
    id SERIAL PRIMARY KEY,
    city_id INTEGER REFERENCES cities(id) ON DELETE CASCADE,
    forecast_id INTEGER REFERENCES forecasts(id) ON DELETE CASCADE,
    action VARCHAR(10) NOT NULL CHECK (action IN ('INSERT', 'UPDATE', 'DELETE')),
    changed_by VARCHAR(100) NOT NULL,
    changed_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    details TEXT
);

-- Wstawienie unikalnych miast
INSERT INTO cities (name) VALUES
    ('Poznań'),
    ('Warszawa'),
    ('Kraków'),
    ('Wrocław'),
    ('Gdańsk'),
    ('Lublin'),
    ('Zielona Góra'),
    ('Białystok'),
    ('Szczecin'),
    ('Olsztyn'),
    ('Zakopane'),
    ('Kielce'),
    ('Rzeszów')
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
        ('Kraków', 3, 13.0, 8.0, 16.5, 12.0, 'Sunny', 5.0, 50, 1019),
        ('Wrocław', 0, 11.0, 7.0, 13.5, 9.5, 'Sunny', 9.0, 62, 1016),
        ('Wrocław', 1, 12.5, 8.0, 15.0, 11.5, 'Cloudy', 11.0, 70, 1014),
        ('Wrocław', 2, 9.5, 6.0, 11.0, 7.5, 'Rain', 16.0, 86, 1007),
        ('Wrocław', 3, 10.5, 6.5, 13.0, 8.0, 'Windy', 24.0, 74, 1010),
        ('Gdańsk', 0, 7.5, 4.5, 9.5, 4.0, 'Windy', 28.0, 80, 1005),
        ('Gdańsk', 1, 8.0, 5.0, 10.0, 5.0, 'Cloudy', 22.0, 82, 1008),
        ('Gdańsk', 2, 6.5, 3.5, 8.0, 3.0, 'Rain', 25.0, 90, 1002),
        ('Gdańsk', 3, 9.0, 5.0, 11.5, 7.0, 'Sunny', 15.0, 68, 1015),
        ('Lublin', 0, 8.0, 3.5, 10.5, 6.0, 'Fog', 6.0, 91, 1012),
        ('Lublin', 1, 9.5, 5.0, 12.0, 8.0, 'Sunny', 8.0, 64, 1017),
        ('Lublin', 2, 10.0, 5.5, 13.0, 8.5, 'Cloudy', 11.0, 73, 1014),
        ('Lublin', 3, 7.0, 3.0, 9.0, 4.5, 'Rain', 15.0, 87, 1008),
        ('Zielona Góra', 0, 10.5, 6.5, 13.0, 9.0, 'Cloudy', 13.0, 75, 1013),
        ('Zielona Góra', 1, 12.0, 7.5, 14.5, 11.0, 'Sunny', 9.0, 60, 1018),
        ('Zielona Góra', 2, 11.0, 7.0, 13.5, 8.5, 'Windy', 22.0, 69, 1011),
        ('Zielona Góra', 3, 8.5, 5.0, 10.5, 6.5, 'Rain', 17.0, 85, 1006),
        ('Białystok', 0, 5.5, 1.0, 7.5, 2.5, 'Cloudy', 12.0, 82, 1011),
        ('Białystok', 1, 4.0, -1.0, 6.0, 0.5, 'Snow', 16.0, 92, 1005),
        ('Białystok', 2, 5.0, 0.0, 7.0, 3.0, 'Fog', 5.0, 95, 1012),
        ('Białystok', 3, 7.5, 2.5, 10.0, 6.0, 'Sunny', 8.0, 67, 1019),
        ('Szczecin', 0, 9.5, 6.0, 11.5, 6.5, 'Windy', 26.0, 77, 1006),
        ('Szczecin', 1, 8.5, 5.5, 10.5, 6.0, 'Rain', 20.0, 88, 1003),
        ('Szczecin', 2, 10.0, 6.0, 12.5, 8.0, 'Cloudy', 14.0, 76, 1011),
        ('Szczecin', 3, 11.5, 7.0, 14.0, 10.5, 'Sunny', 10.0, 63, 1017),
        ('Olsztyn', 0, 6.5, 2.5, 8.5, 4.0, 'Fog', 6.0, 93, 1010),
        ('Olsztyn', 1, 7.5, 3.5, 9.5, 5.5, 'Cloudy', 13.0, 81, 1012),
        ('Olsztyn', 2, 6.0, 2.0, 8.0, 3.0, 'Rain', 18.0, 89, 1006),
        ('Olsztyn', 3, 8.5, 4.0, 11.0, 7.0, 'Sunny', 9.0, 66, 1016),
        ('Zakopane', 0, 2.5, -2.0, 4.5, -1.5, 'Snow', 18.0, 91, 1004),
        ('Zakopane', 1, 1.5, -4.0, 3.5, -3.0, 'Snow', 22.0, 94, 1002),
        ('Zakopane', 2, 4.0, -1.5, 6.5, 0.5, 'Windy', 30.0, 78, 1008),
        ('Zakopane', 3, 6.5, 0.5, 9.5, 5.0, 'Sunny', 7.0, 58, 1020),
        ('Kielce', 0, 8.0, 4.0, 10.5, 6.0, 'Cloudy', 11.0, 79, 1013),
        ('Kielce', 1, 9.0, 4.5, 11.5, 7.5, 'Sunny', 8.0, 62, 1017),
        ('Kielce', 2, 7.5, 3.5, 9.5, 5.0, 'Fog', 5.0, 90, 1014),
        ('Kielce', 3, 6.5, 3.0, 8.5, 4.0, 'Rain', 16.0, 86, 1007),
        ('Rzeszów', 0, 9.5, 5.0, 12.0, 8.0, 'Sunny', 7.0, 61, 1018),
        ('Rzeszów', 1, 10.5, 6.0, 13.5, 9.5, 'Sunny', 8.0, 59, 1019),
        ('Rzeszów', 2, 8.5, 4.5, 11.0, 6.5, 'Cloudy', 13.0, 75, 1013),
        ('Rzeszów', 3, 7.0, 3.5, 9.0, 4.5, 'Rain', 17.0, 87, 1008)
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
