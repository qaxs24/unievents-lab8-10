# UniEvents

Варіант 8 «Розроблення вебзастосунку для організації та проведення університетських заходів». Лабораторна робота №8–10. React продовжує інтерфейс роботи №6–7, Django REST API використовує реляційну схему роботи №5.

У гілці lab12-refactoring додано фільтр каталогу за датою і звіт з експортом CSV. Дату можна вибрати в каталозі. Звіт відкривається зі сторінки редагування події через «Звіт за подією».

## Запуск у Windows

Знадобляться Python 3.12, Node.js 22, npm і Docker Desktop для варіанта з PostgreSQL. Якщо використовуєте власний PostgreSQL, потрібна збірка з підтримкою ICU для пошуку українських назв. Усі команди нижче виконуються з кореня проєкту. Спочатку запустіть Docker Desktop і виконайте:

```powershell
docker compose up -d --wait
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
.\.venv\Scripts\python.exe backend\manage.py migrate
.\.venv\Scripts\python.exe backend\manage.py seed_demo
.\.venv\Scripts\python.exe backend\manage.py runserver 127.0.0.1:3001
```

В іншому вікні:

```powershell
npm ci
npm run dev
```

Відкрийте [127.0.0.1:5173](http://127.0.0.1:5173). API доступне через Vite за адресою [127.0.0.1:5173/api/v1/health](http://127.0.0.1:5173/api/v1/health). Підключаючи свій PostgreSQL, задайте параметри PGHOST, PGPORT, PGDATABASE, PGUSER і PGPASSWORD у backend/.env та використайте окрему порожню навчальну БД для міграцій.

Якщо PostgreSQL недоступний, для локальної демонстрації виконайте ті самі команди Python із `$env:UNIEVENTS_DB='sqlite'` у вікні бекенду і пропустіть запуск Docker. База створиться у backend/local.sqlite3.

| Роль | Електронна адреса | Пароль |
| --- | --- | --- |
| Учасник | iryna@unievents.example | UniEvents!Demo2026 |
| Організатор | andrii@unievents.example | UniEvents!Demo2026 |

Демонстраційні акаунти створюються командою seed_demo лише в режимі розробки. Для свого організатора виконайте `backend/manage.py create_account EMAIL --name "Ім’я" --role ORGANIZER` через Python. Листи активації та відновлення доступу під час локальної розробки виводяться в консоль. Для зовнішнього середовища задайте SMTP через `UNIEVENTS_EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` і `DEFAULT_FROM_EMAIL`. Для розгортання на HTTPS використовуйте `UNIEVENTS_DEBUG=0`, окремий `UNIEVENTS_SECRET_KEY` та налаштуйте дозволені хости й публічну адресу `UNIEVENTS_PUBLIC_URL`.

## Схема бази даних

Основні таблиці відповідають лабораторній №5: users, categories, venues, events, registrations, tickets, notifications і feedback. Початкова міграція створює таблиці, зв’язки, індекси та перевірки. Міграція 0002 додає правила PostgreSQL з початкового SQL: каскадне видалення за чотирма зовнішніми ключами, стандартні UUID і дати створення та режим GENERATED ALWAYS для довідників. У users є додаткові поля Django для входу. Сесії, журнал входів і ліміти мають службові таблиці.

Docker Compose створює окрему базу unievents_lab810 на порту 55433. Контейнер лабораторної №5 може паралельно працювати на порту 55432. Скрипт DROP TABLE із попередньої роботи для запуску не потрібен.

## REST API

Спільний префікс маршрутів — /api/v1. Змінювальні запити потребують заголовка X-CSRFToken із маскованим значенням з GET /auth/session і сесійних cookie. Після входу клієнт отримує нове значення CSRF. Більшість відповідей JSON. Успішний DELETE повертає 204 без тіла.

| Маршрут | Методи | Доступ |
| --- | --- | --- |
| /health, /lookups | GET | Доступні гостю |
| /auth/session | GET | Стан сесії й CSRF |
| /auth/register, /auth/login, /auth/logout | POST | Створення облікового запису, вхід, вихід |
| /auth/activation-link, /auth/reset-link | POST | Запит листа |
| /auth/activate/{id}, /auth/reset/{id} | POST | Підтвердження токеном |
| /users/me | GET | Поточний користувач |
| /events | GET, POST | Каталог для гостя, створення для організатора |
| /events/managed | GET | Події з правом редагування |
| /events/{id} | GET, PUT, PATCH, DELETE | Деталі опублікованої події, зміна за правами |
| /registrations | GET, POST | Список власних записів, реєстрація учасника |
| /registrations/{id} | DELETE | Скасування власної реєстрації |
| /tickets/{id}, /tickets/{id}/qr.svg | GET | Код або QR-зображення власного квитка |
| /events/{id}/check-in | POST | Перевірка квитка організатором події |
| /events/{id}/report, /events/{id}/report.csv | GET | Статистика події в JSON або CSV за правом керування |

Для каталогу доступні `q`, `category`, `date=YYYY-MM-DD`, `sort=date|-date|title`, `page`, `size`. Фільтр `date` відбирає події за днем початку в часовому поясі Europe/Kyiv. Час початку й завершення подій передається як ISO 8601 із часовим поясом. Нову реєстрацію створює `POST /registrations` із `eventId`. Прапорець `waitlist: true` дозволяє стати в чергу, якщо подія заповнена. Для відмітки входу організатор передає `qrToken` у тілі запиту.

Звіт показує кількість поточних записів про реєстрацію за всіма станами, зокрема скасованими. Присутність рахується за відмітками на квитках підтверджених учасників. Середня оцінка порожня за відсутності відгуків. CSV містить UUID події та ці самі показники.

## Тести

```powershell
.\.venv\Scripts\python.exe backend\manage.py test unievents -v 2
npm run build
```

Django створює окрему тестову базу. Для запуску з PostgreSQL користувачу БД потрібне право створювати тестову базу. Тест схеми PostgreSQL додатково перевіряє значення за замовчуванням і каскадне видалення безпосередньо в базі. У режимі SQLite цей тест пропускається.
