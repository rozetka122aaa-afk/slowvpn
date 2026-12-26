# SlowVPN

SlowVPN is a Telegram-connected account portal for a future VPN service.

## Current functionality
- Multi-page responsive portal with CSS 3D hero and pages for overview, locations, plans, account, support and admin.
- Telegram Mini App authentication using Telegram's signed initData.
- Email registration with six-digit verification codes (SMTP required).
- Owner-only Telegram command: `/админпанель`.
- Admin API protected by the owner role.
- PostgreSQL support and Railway deployment configuration.

## Important service status
The web portal and account system are separate from the VPN data plane. **A real VPN node and tunnel protocol have not yet been configured.** Connect/disconnect, usage statistics and purchases are intentionally unavailable rather than simulated. The location list is not proof that a VPN server is online.

Before enabling real VPN access, configure and security-review a VPN node, tunnel provisioning, client configuration delivery, monitoring and a payment provider. Do not set `VPN_NODE_ENDPOINT` to an arbitrary URL: it must be backed by a real, authenticated node integration.

## Railway variables

Set these on the API service:
- `ENVIRONMENT=production`
- `SECRET_KEY`: long random secret
- `DATABASE_URL=${{Postgres.DATABASE_URL}}`
- `BOT_TOKEN`: Telegram bot token
- `OWNER_ID`: numeric Telegram owner ID
- `WEBAPP_URL`: public HTTPS URL of the API
- `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`: SMTP credentials for email verification

Set these on the bot service:
- `DATABASE_URL=${{Postgres.DATABASE_URL}}`
- `BOT_TOKEN`
- `OWNER_ID`
- `WEBAPP_URL`

The bot service start command is `python bot.py`. Run one bot replica when using Telegram long polling.

## Local development
1. Copy `.env.example` to `.env` and set required secrets.
2. Install dependencies with `pip install -r requirements.txt`.
3. Run the API: `uvicorn api:app --host 0.0.0.0 --port 8000`.
4. Run the bot separately: `python bot.py`.

## Security notes
- Email verification codes expire after 15 minutes and allow at most five attempts.
- Passwords are stored as salted PBKDF2 hashes.
- Telegram authentication validates Telegram's HMAC signature and timestamp.
- Never commit `.env`, SMTP credentials, Telegram bot tokens, database passwords or private keys.
