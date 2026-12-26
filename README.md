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

## Deploy on Railway

This repository is configured for Railway's Dockerfile deployment.

1. Create a Railway project and deploy the private GitHub repository `rozetka122aaa-afk/slowvpn` as the **API** service. Railway will use the root `Dockerfile`; generate a public HTTPS domain for this service.
2. Add a managed **PostgreSQL** database to the same Railway project.
3. In the API service variables, add a reference variable `DATABASE_URL=${{Postgres.DATABASE_URL}}` (replace `Postgres` with the exact database service name), plus:
   - `ENVIRONMENT=production`
   - `SECRET_KEY` = a newly generated long random secret
   - `BOT_TOKEN` = the token from BotFather (keep it private)
   - `OWNER_ID` = your Telegram numeric user ID
   - `WEBAPP_URL` = the API service's generated HTTPS domain
   - `ADMIN_EMAIL` and `ADMIN_PASSWORD` = credentials for the initial admin account
4. Create a second service from the **same GitHub repository** for the Telegram bot. In that service's Settings, set the **Start Command** to `python bot.py`. Give it the same `DATABASE_URL`, `BOT_TOKEN`, `OWNER_ID`, `WEBAPP_URL`, `SECRET_KEY`, and `ENVIRONMENT` variables as the API service.
5. Deploy both services. Check the API service's `/healthz` endpoint and the bot service logs. Open the bot and use `/start`.

Railway runs the bot and API as separate persistent services. The bot uses Telegram long polling; do not run multiple bot replicas with the same token.

**Important:** this remains a demo control panel. It does not create a real VPN tunnel or route user traffic.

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
