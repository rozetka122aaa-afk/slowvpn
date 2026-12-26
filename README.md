# SlowVPN — DEMO

Telegram Mini App + Telegram bot + FastAPI backend. This repository currently contains a **simulation**, not a working VPN tunnel. It does not route, encrypt, intercept, or otherwise handle user network traffic.

## Components
- Responsive Mini App UI (web/index.html)
- FastAPI API with email and Telegram Mini App authentication
- Telegram bot (aiogram 3)
- SQLAlchemy models and PostgreSQL/SQLite support
- Demo plans, server catalog, referral tracking, usage history and admin API
- Docker Compose and automated tests

## Local setup
1. Copy .env.example to .env.
2. Replace every placeholder secret. Set a long random SECRET_KEY, POSTGRES_PASSWORD, ADMIN_EMAIL and ADMIN_PASSWORD.
3. Run docker compose up --build -d.
4. Open http://localhost:8000; health endpoint: /healthz.
5. To start the bot, set BOT_TOKEN and an HTTPS WEBAPP_URL, configure the domain and Mini App in BotFather, then run docker compose --profile bot up --build -d.

## Environment variables
- SECRET_KEY: required in production; signs API sessions.
- ADMIN_EMAIL, ADMIN_PASSWORD: initial admin account. Set these before first database initialization.
- BOT_TOKEN: Telegram bot token; keep it in the host's secret environment settings.
- WEBAPP_URL: public HTTPS URL of the Mini App.
- POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB: database credentials.

## Important
- All prices, traffic, latency and connection states are simulated. Demo plan selection does not charge money.
- Do not advertise this build as a real VPN or use it to protect traffic.
- Before any real VPN launch, the project needs a separate tunnel/data-plane implementation, infrastructure, security review, monitoring and a real payment provider.
- Never commit .env, bot tokens, database files or private keys.
