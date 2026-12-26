# SlowVPN — DEMO

Сатирический интерфейс VPN с виртуальными серверами и симулируемыми подключениями. Проект не создаёт VPN-туннель, не маршрутизирует и не перехватывает пользовательский трафик.

## Стек
- Python, FastAPI, SQLAlchemy
- SQLite по умолчанию / PostgreSQL через DATABASE_URL
- aiogram 3 для Telegram-бота
- Telegram Mini App SDK и серверная проверка initData
- HTML, CSS и Vanilla JavaScript

## Запуск
1. Скопируйте .env.example в .env и задайте собственные SECRET_KEY, ADMIN_EMAIL, ADMIN_PASSWORD.
2. Запустите docker compose up --build.
3. Откройте http://localhost:8000.
4. Для Mini App задайте BOT_TOKEN и HTTPS WEBAPP_URL, затем настройте домен и кнопку меню в BotFather.
5. Для запуска бота: docker compose --profile bot up --build.

Все тарифы, подключения, пинг и трафик в этой версии демонстрационные. Не используйте её как реальный VPN-сервис.
