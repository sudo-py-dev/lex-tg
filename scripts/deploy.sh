#!/bin/sh
# One-command deploy for Docker Compose.
#
#   ./scripts/deploy.sh
#
# Creates .env on first run (asks for the four Telegram values, generates the
# database passwords), prepares the data folders, pulls or builds the image,
# and starts the stack. Safe to re-run: existing .env values are kept, and a
# re-run is also how you update.
#
# Skip the prompts by exporting API_ID, API_HASH, BOT_TOKEN and OWNER_ID first.
set -eu

cd "$(dirname "$0")/.."

die() {
    echo "error: $*" >&2
    exit 1
}

command -v docker >/dev/null 2>&1 || die "Docker is not installed. See https://docs.docker.com/engine/install/"
docker compose version >/dev/null 2>&1 || die "Docker Compose v2 is missing. See https://docs.docker.com/compose/install/"
command -v openssl >/dev/null 2>&1 || die "openssl is required to generate passwords."

[ -f .env ] || cp .env.example .env

# Print the current value of KEY in .env, or nothing.
get_var() {
    sed -n "s/^$1=//p" .env | tail -n 1 | sed 's/^"\(.*\)"$/\1/'
}

# Set KEY to VALUE in .env, replacing an existing line or appending one.
set_var() {
    key=$1
    value=$2
    tmp=$(mktemp)
    KEY=$key VALUE=$value awk '
        BEGIN { k = ENVIRON["KEY"]; v = ENVIRON["VALUE"]; done = 0 }
        index($0, k "=") == 1 { if (!done) { print k "=" v; done = 1 } ; next }
        { print }
        END { if (!done) print k "=" v }
    ' .env >"$tmp"
    cat "$tmp" >.env
    rm -f "$tmp"
}

# Ask for KEY unless .env already holds a real value or the environment has one.
ensure_input() {
    key=$1
    prompt=$2
    placeholder=$3
    current=$(get_var "$key")
    if [ -n "$current" ] && [ "$current" != "$placeholder" ]; then
        return
    fi
    eval "from_env=\${$key:-}"
    if [ -n "$from_env" ]; then
        set_var "$key" "$from_env"
        return
    fi
    [ -t 0 ] || die "$key is not set. Export $key or run this script in a terminal."
    printf '%s: ' "$prompt"
    read -r answer
    [ -n "$answer" ] || die "$key cannot be empty."
    set_var "$key" "$answer"
}

# Generate a random hex secret for KEY unless .env already has one.
ensure_secret() {
    key=$1
    if [ -z "$(get_var "$key")" ]; then
        set_var "$key" "$(openssl rand -hex 24)"
    fi
}

ensure_input API_ID "Telegram API ID (my.telegram.org)" 12345
ensure_input API_HASH "Telegram API hash (my.telegram.org)" your_api_hash
ensure_input BOT_TOKEN "Bot token (@BotFather)" "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"
ensure_input OWNER_ID "Your numeric Telegram user ID" 12345678

ensure_secret POSTGRES_PASSWORD
ensure_secret BOT_DB_PASSWORD

if [ -z "$(get_var DATABASE_URL)" ]; then
    db_name=$(get_var POSTGRES_DB)
    set_var DATABASE_URL "postgresql+asyncpg://lex_bot:$(get_var BOT_DB_PASSWORD)@db:5432/${db_name:-botdb}"
fi
chmod 600 .env

# The bot runs as uid 1000 inside the container and needs to write to these.
mkdir -p data sessions logs backups pgdata
if [ "$(id -u)" != 1000 ]; then
    chown 1000:1000 data sessions logs backups 2>/dev/null ||
        sudo -n chown 1000:1000 data sessions logs backups 2>/dev/null ||
        echo "warning: could not give uid 1000 write access to data, sessions and logs." \
            "If the bot cannot start, run: sudo chown 1000:1000 data sessions logs backups" >&2
fi

echo "Getting the image..."
if ! docker compose pull bot; then
    echo "No published image available. Building from source instead..."
    docker compose build bot
fi

docker compose up -d --remove-orphans
echo
echo "Lex-TG is starting. Follow the logs with: docker compose logs -f bot"
