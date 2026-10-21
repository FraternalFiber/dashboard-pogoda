const API_URL = '/api';

fetch(`${API_URL}/weather`)
    .then(response => response.json())
    .then(data => {
        const list = document.getElementById('weather-list');
        list.innerHTML = '';
        data.forEach(item => {
            const li = document.createElement('li');
            li.textContent = `${item.city}: ${item.temperature}°C (${item.condition})`;
            list.appendChild(li);
        });
    })
    .catch(error => console.error('Błąd pobierania danych:', error));


fetch(`${API_URL}/db-test`)
    .then(response => response.json())
    .then(data => {
        const div = document.getElementById('db-status');

        if (data.status == "connected") {
            div.innerHTML = 'Połączono z bazą danych'
            div.style.color = 'green'
        }
        else {
            div.innerHTML == "Błąd połączenia z bazą danych"
            div.style.color = 'red'
        }
    })
    .catch(error => console.error('Błąd pobierania danych:', error));
