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