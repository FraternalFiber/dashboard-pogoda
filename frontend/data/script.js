const API_URL = '/api';

// Pobieranie miasta z adresu URL
const city = decodeURIComponent(location.pathname.split('/')[1])

const WEATHER = {
    sunny:  { icon: '☀️', text: 'Słonecznie' },
    cloudy: { icon: '☁️', text: 'Pochmurno' },
    rain:   { icon: '🌧️', text: 'Deszcz' },
    snow:   { icon: '❄️', text: 'Śnieg' },
    fog:    { icon: '🌫️', text: 'Mgła' },
    windy:  { icon: '💨', text: 'Wietrznie' }
};

// Zwraca tekst bezpośrednio z bazy z domyślną ikoną, gdyby danego opisu warunków pogodowych nie było w słowniku
function getWeatherInfo(conditions) {
    const info = WEATHER[conditions.toLowerCase()];
    if (info) {
        return info;
    }
    return { icon: '🌡️', text: conditions };
}

// Zwraca dzień tygodnia w formie słownej
function getDayName(date) {
    const name = date.toLocaleDateString('pl-PL', { weekday: 'long' });
    return name.charAt(0).toUpperCase() + name.slice(1);
}

// Zwraca datę bez roku
function getShortDate(date) {
    return date.getDate() + '.' + (date.getMonth() + 1);
}

// Ustawianie linków na przyciskach w menu
document.getElementById('link-current').href = '/' + encodeURIComponent(city);
document.getElementById('link-forecast').href = '/' + encodeURIComponent(city) + '/forecast';


// === AKTUALNA POGODA ===
function showCurrentWeather() {
    fetch(`${API_URL}/weather/${encodeURIComponent(city)}`)
        .then(response => {
            if (!response.ok) {
                throw new Error('Błąd');
            }
            return response.json();
        })
        .then(data => {
            const today = new Date();
            const info = getWeatherInfo(data.conditions);

            document.getElementById('city-name').textContent = data.city;
            document.getElementById('current-date').textContent =
                getDayName(today) + ', ' + today.getDate() + '.' + (today.getMonth() + 1) + '.' + today.getFullYear();
            document.getElementById('weather-icon').textContent = info.icon;
            document.getElementById('temperature').textContent = data.temperature + '°C';
            document.getElementById('weather-desc').textContent = info.text;
            document.getElementById('feels-like').textContent = data.feels_like + '°C';
            document.getElementById('wind-speed').textContent = data.wind_speed + ' km/h';
            document.getElementById('humidity').textContent = data.humidity + '%';
            document.getElementById('pressure').textContent = data.pressure + ' hPa';
        })
        .catch(error => {
            document.getElementById('error').textContent = 'Nie udało się pobrać pogody dla miasta: ' + city;
            document.getElementById('weather-card').style.display = 'none';
        });
}


// === PROGNOZA ===
function showForecast() {
    fetch(`${API_URL}/weather/${encodeURIComponent(city)}/forecast`)
        .then(response => {
            if (!response.ok) {
                throw new Error('Błąd');
            }
            return response.json();
        })
        .then(rows => {
            const tbody = document.getElementById('forecast-body');
            tbody.innerHTML = '';
            document.getElementById('city-name').textContent = rows[0].city;

            rows.forEach(item => {
                const date = new Date();
                date.setDate(date.getDate() + item.day_offset);
                const info = getWeatherInfo(item.conditions);

                const tr = document.createElement('tr');
                tr.innerHTML = '<td></td><td></td><td></td><td></td>';
                tr.children[0].innerHTML = getShortDate(date);
                tr.children[1].innerHTML = getDayName(date);
                tr.children[2].textContent = info.icon + ' ' + info.text;
                tr.children[3].textContent = item.temp_max + '°C / ' + item.temp_min + '°C';
                tbody.appendChild(tr);
            });
        })
        .catch(error => {
            document.getElementById('error').textContent = 'Nie udało się pobrać prognozy dla miasta: ' + city;
            document.getElementById('forecast-section').style.display = 'none';
        })
}


// Wyświetlenie aktualnej pogody lub prognozy, w zależności, który widok jest otwarty
if (document.getElementById('weather-card')) {
    showCurrentWeather();
}
if (document.getElementById('forecast-body')) {
    showForecast();
}


// Status połączenia z bazą danych (na potrzeby testowe)
const dbStatus = document.getElementById('db-status');
if (dbStatus) {
    fetch(`${API_URL}/db-test`)
        .then(response => response.json())
        .then(data => {
            if (data.status === "connected") {
                dbStatus.innerHTML = 'Połączono z bazą danych'
                dbStatus.style.color = 'green'
            }
            else {
                dbStatus.innerHTML = 'Błąd połączenia z bazą danych'
                dbStatus.style.color = 'red'
            }
        })
        .catch(error => console.error('Błąd pobierania danych:', error));
}

