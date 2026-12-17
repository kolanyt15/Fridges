# ColdChain

Система мониторинга хранения и транспортировки лекарственных препаратов.

## Запуск проекта

Необходимо установить Python, Git и Docker Desktop.

```bash
git clone https://github.com/kolanyt15/Fridges.git
cd Fridges

python -m venv .venv
.venv\Scripts\activate

pip install -r requirements.txt
```

Создать файл `.env` на основе `.env.example`.

```bash
docker compose up -d
python manage.py migrate
python manage.py seed_demo
python manage.py createsuperuser
python manage.py runserver
```

## Страницы приложения

- Хранение: http://127.0.0.1:8000/dashboard/
- Транспорт: http://127.0.0.1:8000/transport/
- Препараты: http://127.0.0.1:8000/medications/
- Админка: http://127.0.0.1:8000/admin/

## Подключение ESP32

Отправка показаний холодильника:

**POST** `/api/telemetry/`

```json
{
    "token": "demo_storage_001",
    "temperature": 4.5,
    "is_door_closed": true
}
```

Отправка GPS-координат транспорта:

**POST** `/api/transport/gps/`

```json
{
    "token": "demo_truck_001",
    "latitude": 53.9006,
    "longitude": 27.5590
}
```

Content-Type: application/json

Токены тестовых устройств:

- `demo_storage_001` - складской холодильник №1.
- `demo_storage_002` - складской холодильник №2.
- `demo_truck_001` - транспортный холодильник.

Телеметрию необходимо передавать регулярно. При отсутствии показаний в течение 90 секунд холодильник получает статус «Нет связи».

При использовании Wokwi необходимо обеспечить доступ симулятора к серверу Django либо организовать передачу данных через ThingSpeak. Интеграция пока не реализована.

## Запуск тестов

```bash
python manage.py test
```
