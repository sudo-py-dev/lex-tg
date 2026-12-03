<div align="center">

<img src="assets/lex-tg-icon.svg" width="112" height="112" alt="Lex-TG icon">

# Lex-TG

**Moderate Telegram groups and automate channel posts.**

Configure protections, schedules, and posting tools from a private admin panel in Telegram.

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](#quick-start)
[![Telegram](https://img.shields.io/badge/Telegram-Bot-229ED9?logo=telegram&logoColor=white)](#quick-start)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](#deployment)
[![PostgreSQL and SQLite](https://img.shields.io/badge/Database-PostgreSQL%20%7C%20SQLite-4169E1?logo=postgresql&logoColor=white)](#quick-start)
[![Checked with Ruff](https://img.shields.io/badge/Lint-Ruff-261230?logo=ruff&logoColor=white)](#development)

[**Quick start**](#quick-start) · [Deployment](#deployment) · [Development](#development) · [עברית](README.he.md)

</div>

---

## What it does

- **Moderation** · Manage bans, mutes, warnings, and bulk message cleanup.
- **Group protection** · Configure anti-flood and anti-raid rules, CAPTCHA, filters, and blacklists.
- **Group automation** · Set welcome messages, rules, reminders, and scheduled chat locks.
- **Channel automation** · Add reactions, signatures, links, and watermarks to posts.
- **AI tools** · Configure the optional AI assistant and content guard from the admin panel.

## Quick start

You’ll need Python 3.12 or newer, `uv`, a bot token from BotFather, and an API ID and hash from `my.telegram.org`.

From the repository root, install dependencies and create a local configuration. If you already have a `.env`, keep it and edit it in place.

```sh
uv sync
test -f .env || cp .env.example .env
mkdir -p data sessions logs
```

For native Telegram encryption acceleration, use `uv sync --extra crypto`. Building this extra from source requires a C compiler and the development headers for your Python version, including `Python.h`.

Set these values in `.env`.

| Variable | Value |
| --- | --- |
| `API_ID` and `API_HASH` | Telegram API credentials from `my.telegram.org`. |
| `BOT_TOKEN` | The token issued by BotFather. |
| `OWNER_ID` | Your numeric Telegram user ID. |
| `DATABASE_URL` | Use `sqlite+aiosqlite:///data/bot.sqlite3` for a persistent local database, or enter your PostgreSQL connection URL. |

Global maintenance jobs use UTC by default. Set `SCHEDULER_TIMEZONE` to an IANA timezone such as `Asia/Jerusalem` to change that schedule. Chat-specific jobs use the timezones set in their respective chats.

Keep your `.env` and Telegram session files private. Then start the bot.

```sh
uv run bot
```

In Telegram, open the bot privately and send `/start`. Add it to your group or channel and grant the permissions needed for the features you plan to use. In a group, send `/settings` to open the private admin panel. You can also send `/settings` privately to choose a managed chat, or `/help` to browse commands.

## Deployment

**One command (Docker).** Clone the repository, then run the script. On the first run it asks for your API ID, API hash, bot token, and owner ID, generates the database passwords, prepares the data folders, gets the image, and starts the bot. You need Docker with Compose v2.

```sh
./scripts/deploy.sh
```

To skip the prompts, export `API_ID`, `API_HASH`, `BOT_TOKEN`, and `OWNER_ID` first. Re-run the same command to update. If the published image is not available, the script builds it from source. Shortcuts: `make deploy`, `make update`, `make logs`, `make status`, `make down`.

**Docker Compose by hand.** Set the Telegram and owner values in `.env`. Generate distinct passwords for `POSTGRES_PASSWORD` and `BOT_DB_PASSWORD`. Set `DATABASE_URL` to `postgresql+asyncpg://lex_bot:<url-encoded-bot-password>@db:5432/botdb`, adjusting the database name if you set `POSTGRES_DB`. Start the services and follow the bot logs.

For an existing `pgdata` directory, PostgreSQL skips the initialization script. Keep the existing bootstrap username and database name in `.env`. Before switching the bot connection URL, use a PostgreSQL administrator session to rotate the bootstrap password, create the separate `lex_bot` login, grant it `USAGE, CREATE` on the bot schema, and transfer ownership of the app's existing tables and sequences to it. Preserve the data directory during the upgrade.

```sh
docker compose up -d
docker compose logs -f bot
```

**Railway.** Create a project with a PostgreSQL service and configure the bot’s environment variables and persistent storage. [Railway deployment guide](RAILWAY_GUIDE.md)

## Development

| Task | Command |
| --- | --- |
| Run tests | `uv run pytest -q` |
| Lint | `uv run ruff check .` |
| Format | `uv run ruff format .` |
| Type-check | `uv run mypy src/` |
| Apply database migrations | `uv run alembic upgrade head` |
| Run the locale sync tool | `uv run translate` |

Telegram handlers live in [`src/plugins/`](src/plugins), the settings UI in [`src/plugins/admin_panel/`](src/plugins/admin_panel), and database models and repositories in [`src/db/`](src/db). Translations are in [`src/locales/`](src/locales), and automated checks are in [`tests/`](tests).
