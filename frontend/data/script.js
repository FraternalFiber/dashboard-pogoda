const API_URL = '/api';

// Pobieranie miasta z adresu URL
const city = decodeURIComponent(location.pathname.split('/')[1]);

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

// Ustawianie linków na przyciskach w menu (tylko jeśli istnieją na stronie)
const linkCurrent = document.getElementById('link-current');
const linkForecast = document.getElementById('link-forecast');
if (linkCurrent) {
    linkCurrent.href = '/' + encodeURIComponent(city);
}
if (linkForecast) {
    linkForecast.href = '/' + encodeURIComponent(city) + '/forecast';
}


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
    });
}


// Wyświetlenie aktualnej pogody lub prognozy, w zależności, który widok jest otwarty
if (document.getElementById('weather-card')) {
    showCurrentWeather();
}
if (document.getElementById('forecast-body')) {
    showForecast();
}


// === WYSZUKIWANIE MIAST ===
const searchInput = document.getElementById('search-input');
const suggestionsList = document.getElementById('suggestions');
const searchBox = document.getElementById('search-box');
const isForecastPage = location.pathname.endsWith('/forecast');

// Przejście do wybranego miasta w tym samym widoku (lub załadowanie rekordów w panelu)
function goToCity(name) {
    if (document.getElementById('history-page')) {
        location.href = '/' + encodeURIComponent(name) + '/history';
        return;
    }

    if (document.getElementById('delete-forecast-select')) {
        searchInput.value = name;
        suggestionsList.style.display = 'none';
        loadDeleteList(name);
        return;
    }

    let url = '/' + encodeURIComponent(name);
    if (isForecastPage) {
        url = url + '/forecast';
    }
    location.href = url;
}

function initCitySearch({ box, input, list, onSelect }) {
    if (!box || !input || !list) return;

    function showSuggestions(cities, query) {
        list.innerHTML = '';

        // Puste pole powoduje wyświetlenie nagłówka nad popularnymi miastami
        if (query === '') {
            const title = document.createElement('li');
            title.textContent = 'Popularne miasta';
            title.className = 'suggestions-title';
            list.appendChild(title);
        }

        // Gdy nie znaleziono pasującego miasta
        if (cities.length === 0) {
            const empty = document.createElement('li');
            empty.textContent = 'Brak pasujących miast';
            empty.className = 'suggestions-empty';
            list.appendChild(empty);
        }

        // Gdy znaleziono miasta
        cities.forEach(name => {
            const li = document.createElement('li');
            li.textContent = name;
            li.className = 'suggestion';
            li.addEventListener('click', () => onSelect(name));
            list.appendChild(li);
        });

        list.style.display = 'block';
    }

    function loadSuggestions() {
        const query = input.value.trim();

        fetch(`${API_URL}/cities?q=${encodeURIComponent(query)}`)
        .then(response => response.json())
        .then(cities => {
            if (query === input.value.trim()) {
                showSuggestions(cities, query);
            }
        })
        .catch(error => console.error('Błąd pobierania miast:', error));
    }

    input.addEventListener('click', loadSuggestions);
    input.addEventListener('input', loadSuggestions);

    input.addEventListener('keydown', event => {
        // Sterowanie strzałkami
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault();
            const items = Array.from(list.querySelectorAll('.suggestion'));
            let index = items.indexOf(list.querySelector('.selected'));
            if (items.length > 0) {
                if (index >= 0) {
                    items[index].classList.remove('selected');
                }
                if (event.key === 'ArrowDown') {
                    index = (index + 1) % items.length;
                } else {
                    index = index <= 0 ? items.length - 1 : index - 1;
                }
                items[index].classList.add('selected');
                items[index].scrollIntoView({ block: 'nearest' });
            }
        }

        // Po kliknięciu Enter wybierz podświetlone lub pierwsze miasto z otwartej listy
        if (event.key === 'Enter' && list.style.display === 'block') {
            const first = list.querySelector('.suggestion.selected') || list.querySelector('.suggestion');
            if (first) {
                event.preventDefault();
                onSelect(first.textContent);
            }
        }

        if (event.key === 'Escape') {
            list.style.display = 'none';
        }
    });

    // Kliknięcie poza wyszukiwarką ukrywa listę
    document.addEventListener('click', event => {
        if (!box.contains(event.target)) {
            list.style.display = 'none';
        }
    });
}

initCitySearch({
    box: searchBox,
    input: searchInput,
    list: suggestionsList,
    onSelect: goToCity
});


// === PANEL STERUJĄCY POGODĄ (USUWANIE POJEDYNCZYCH PROGNOZ) ===
const deleteSelect = document.getElementById('delete-forecast-select');
const deleteBtn = document.getElementById('delete-forecast-btn');
const deleteChangedBy = document.getElementById('delete-changed-by');
const deleteStatus = document.getElementById('delete-status');
let selectedDeleteCity = null;

function resetDeleteList(message = 'Najpierw wybierz miasto...') {
    if (!deleteSelect) return;
    selectedDeleteCity = null;
    deleteSelect.innerHTML = `<option value="">${message}</option>`;
    deleteSelect.disabled = true;
}

async function loadDeleteList(cityName) {
    if (!deleteSelect) return;
    if (!cityName) {
        resetDeleteList();
        return;
    }

    selectedDeleteCity = cityName;
    deleteSelect.disabled = true;
    deleteSelect.innerHTML = '<option value="">Ładowanie rekordów...</option>';

    try {
        const response = await fetch(`${API_URL}/forecasts?city=${encodeURIComponent(cityName)}`);
        const rows = await response.json();

        deleteSelect.innerHTML = '';
        if (rows.length === 0) {
            resetDeleteList(`Brak aktywnych wpisów dla: ${cityName}`);
            return;
        }

        rows.forEach(item => {
            const opt = document.createElement('option');
            opt.value = item.id;
            opt.textContent = `dzień ${item.day_offset} | ${item.temperature}°C | ${item.conditions} (ID: ${item.id})`;
            deleteSelect.appendChild(opt);
        });
        deleteSelect.disabled = false;
    } catch (error) {
        resetDeleteList('Błąd ładowania listy');
    }
}

if (deleteSelect && deleteBtn) {
    if (searchInput) {
        searchInput.addEventListener('input', () => {
            if (searchInput.value.trim() !== selectedDeleteCity) {
                resetDeleteList();
            }
        });
    }

    deleteBtn.addEventListener('click', async () => {
        const forecastId = deleteSelect.value;
        if (!forecastId) {
            deleteStatus.textContent = 'Wybierz miasto, a potem rekord z listy';
            deleteStatus.className = 'error';
            return;
        }

        if (!confirm('Czy na pewno chcesz usunąć wybrany rekord?')) {
            return;
        }

        deleteStatus.textContent = 'Usuwanie...';
        deleteStatus.className = '';

        const user = deleteChangedBy.value.trim();
        const query = user ? `?changed_by=${encodeURIComponent(user)}` : '';

        try {
            const response = await fetch(`${API_URL}/forecasts/${encodeURIComponent(forecastId)}${query}`, {
                method: 'DELETE'
            });
            const data = await response.json();

            if (response.ok) {
                deleteStatus.textContent = `Usunięto wpis (ID: ${data.id})`;
                deleteStatus.className = 'success';
                await loadDeleteList(selectedDeleteCity);
            } else {
                deleteStatus.textContent = `Błąd: ${data.detail || 'Nie udało się usunąć wpisu'}`;
                deleteStatus.className = 'error';
            }
        } catch (error) {
            deleteStatus.textContent = `Błąd połączenia z API: ${error.message}`;
            deleteStatus.className = 'error';
        }
    });
}


// === PANEL STERUJĄCY POGODĄ (USUWANIE CAŁEGO MIASTA) ===
const deleteCityForm = document.getElementById('delete-city-form');
const deleteCitySearchBox = document.getElementById('delete-city-search-box');
const deleteCityInput = document.getElementById('delete-city-input');
const deleteCitySuggestions = document.getElementById('delete-city-suggestions');
const deleteCityChangedBy = document.getElementById('delete-city-changed-by');
const deleteCityStatus = document.getElementById('delete-city-status');

initCitySearch({
    box: deleteCitySearchBox,
    input: deleteCityInput,
    list: deleteCitySuggestions,
    onSelect: name => {
        deleteCityInput.value = name;
        deleteCitySuggestions.style.display = 'none';
    }
});

if (deleteCityForm) {
    deleteCityForm.addEventListener('submit', async event => {
        event.preventDefault();

        const cityName = deleteCityInput.value.trim();
        if (!cityName) {
            deleteCityStatus.textContent = 'Wpisz lub wybierz miasto do usunięcia';
            deleteCityStatus.className = 'error';
            return;
        }

        if (!confirm(`Czy na pewno chcesz usunąć całe miasto "${cityName}" wraz ze wszystkimi jego prognozami?`)) {
            return;
        }

        deleteCityStatus.textContent = 'Usuwanie miasta...';
        deleteCityStatus.className = '';

        const user = deleteCityChangedBy.value.trim();
        const query = user ? `?changed_by=${encodeURIComponent(user)}` : '';

        try {
            const response = await fetch(`${API_URL}/weather/${encodeURIComponent(cityName)}${query}`, {
                method: 'DELETE'
            });
            const data = await response.json();

            if (response.ok) {
                deleteCityStatus.textContent = `Usunięto miasto: ${cityName}`;
                deleteCityStatus.className = 'success';
                deleteCityInput.value = '';
                deleteCitySuggestions.style.display = 'none';

                if (selectedDeleteCity && selectedDeleteCity.toLowerCase() === cityName.toLowerCase()) {
                    searchInput.value = '';
                    resetDeleteList();
                }
            } else {
                deleteCityStatus.textContent = `Błąd: ${data.detail || 'Nie udało się usunąć miasta'}`;
                deleteCityStatus.className = 'error';
            }
        } catch (error) {
            deleteCityStatus.textContent = `Błąd połączenia z API: ${error.message}`;
            deleteCityStatus.className = 'error';
        }
    });
}


// === PANEL STERUJĄCY POGODĄ (DODAWANIE DANYCH) ===
const weatherForm = document.getElementById('weather-form');
if (weatherForm) {
    const statusDiv = document.getElementById('form-status');

    weatherForm.addEventListener('submit', async event => {
        event.preventDefault();
        statusDiv.textContent = 'Wysyłanie...';
        statusDiv.className = '';

        const payload = {
            city: weatherForm.city.value.trim(),
                                 day_offset: parseInt(weatherForm.day_offset.value || '0', 10),
                                 temperature: parseFloat(weatherForm.temperature.value || '10.5'),
                                 temp_min: parseFloat(weatherForm.temp_min.value || '6.0'),
                                 temp_max: parseFloat(weatherForm.temp_max.value || '13.0'),
                                 feels_like: parseFloat(weatherForm.feels_like.value || '8.5'),
                                 conditions: weatherForm.conditions.value.trim() || 'Sunny',
                                 wind_speed: parseFloat(weatherForm.wind_speed.value || '12.0'),
                                 humidity: parseFloat(weatherForm.humidity.value || '65'),
                                 pressure: parseFloat(weatherForm.pressure.value || '1013'),
                                 changed_by: weatherForm.changed_by.value.trim() || null
        };

        try {
            const response = await fetch(`${API_URL}/weather`, {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json'
                },
                body: JSON.stringify(payload)
            });

            const data = await response.json();

            if (response.ok) {
                statusDiv.textContent = `Zapisano prognozę dla ${data.city} (ID: ${data.id})`;
                statusDiv.className = 'success';
                weatherForm.reset();
                if (selectedDeleteCity && selectedDeleteCity.toLowerCase() === data.city.toLowerCase()) {
                    loadDeleteList(selectedDeleteCity);
                }
            } else {
                statusDiv.textContent = `Błąd: ${data.detail || 'Nie udało się zapisać danych'}`;
                statusDiv.className = 'error';
            }
        } catch (error) {
            statusDiv.textContent = `Błąd połączenia z API: ${error.message}`;
            statusDiv.className = 'error';
        }
    });
}


// === HISTORIA ZMIAN ===
const historyPage = document.getElementById('history-page');
if (historyPage) {
    const titleEl = document.getElementById('history-title');
    const errorEl = document.getElementById('history-error');
    const forecastBody = document.getElementById('forecast-history-body');
    const cityBody = document.getElementById('city-history-body');
    const filterInput = searchInput;
    const filterBtn = document.getElementById('history-filter-btn');

    const pathParts = location.pathname.split('/').filter(Boolean);
    const isCityHistory = pathParts.length === 2 && pathParts[1] === 'history';
    const targetCity = isCityHistory ? decodeURIComponent(pathParts[0]) : null;

    if (targetCity) {
        titleEl.textContent = `Historia zmian – ${targetCity}`;
        filterInput.value = targetCity;
    } else {
        titleEl.textContent = 'Historia wszystkich zmian';
    }

    function goToCityHistory() {
        const name = filterInput.value.trim();
        if (name === '') {
            location.href = '/history';
        } else {
            location.href = '/' + encodeURIComponent(name) + '/history';
        }
    }

    filterBtn.addEventListener('click', goToCityHistory);

    function formatDate(isoString) {
        return new Date(isoString).toLocaleString('pl-PL');
    }

    function createActionBadge(action) {
        const span = document.createElement('span');
        span.textContent = action;
        span.className = `badge badge-${action.toLowerCase()}`;
        return span;
    }

    const endpoint = targetCity
    ? `${API_URL}/${encodeURIComponent(targetCity)}/history`
    : `${API_URL}/history`;

    fetch(endpoint)
    .then(async response => {
        const data = await response.json();
        if (!response.ok) {
            throw new Error(data.detail || 'Błąd pobierania historii');
        }
        return data;
    })
    .then(rows => {
        const forecastRows = rows.filter(r => r.forecast_id !== null);
        const cityRows = rows.filter(r => r.forecast_id === null);

        forecastBody.innerHTML = '';
        if (forecastRows.length === 0) {
            forecastBody.innerHTML = '<tr><td colspan="8">Brak wpisów w historii prognoz</td></tr>';
        } else {
            forecastRows.forEach(item => {
                const tr = document.createElement('tr');
                const values = [
                    item.id,
                    item.city ?? '-',
                    item.forecast_id,
                    item.day_offset ?? '-',
                    null,
                    item.changed_by,
                    formatDate(item.changed_at),
                        item.details ?? '-'
                ];

                values.forEach((val, idx) => {
                    const td = document.createElement('td');
                    if (idx === 4) {
                        td.appendChild(createActionBadge(item.action));
                    } else {
                        td.textContent = val;
                    }
                    tr.appendChild(td);
                });
                forecastBody.appendChild(tr);
            });
        }

        cityBody.innerHTML = '';
        if (cityRows.length === 0) {
            cityBody.innerHTML = '<tr><td colspan="7">Brak wpisów w historii miast</td></tr>';
        } else {
            cityRows.forEach(item => {
                const tr = document.createElement('tr');
                const values = [
                    item.id,
                    item.city_id ?? '-',
                    item.city ?? '-',
                    null,
                    item.changed_by,
                    formatDate(item.changed_at),
                        item.details ?? '-'
                ];

                values.forEach((val, idx) => {
                    const td = document.createElement('td');
                    if (idx === 3) {
                        td.appendChild(createActionBadge(item.action));
                    } else {
                        td.textContent = val;
                    }
                    tr.appendChild(td);
                });
                cityBody.appendChild(tr);
            });
        }
    })
    .catch(error => {
        errorEl.textContent = error.message;
        forecastBody.innerHTML = '<tr><td colspan="8">Błąd ładowania danych</td></tr>';
        cityBody.innerHTML = '<tr><td colspan="7">Błąd ładowania danych</td></tr>';
    });
}
