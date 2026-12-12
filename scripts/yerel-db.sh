#!/usr/bin/env bash
set -euo pipefail
umask 077

action="${1:-}"
case "$action" in
    baslat|test|test-tumu|dur) ;;
    *) printf 'Kullanım: bash scripts/yerel-db.sh {baslat|test|test-tumu|dur}\n' >&2; exit 2 ;;
esac

for command_name in postgres initdb pg_ctl psql createdb dropdb; do
    if ! command -v "$command_name" >/dev/null; then
        printf 'PostgreSQL aracı eksik: %s\n' "$command_name" >&2
        exit 1
    fi
done
if [[ "$EUID" -eq 0 ]]; then
    printf 'Bu betiği normal Linux kullanıcınla çalıştır.\n' >&2
    exit 1
fi
server_version="$(postgres --version)"
if [[ "$server_version" != "postgres (PostgreSQL) 18."* && "$server_version" != "postgres (PostgreSQL) 19."* ]]; then
    printf 'Doğrulanmış sürümler: PostgreSQL 18 ve 19. Bulunan: %s\n' "$server_version" >&2
    exit 1
fi

repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ "$action" == test-tumu && ! -x "$repo_dir/.venv/bin/python" ]]; then
    printf 'Uygulama testinden önce proje dizininde uv venv ve uv pip install -r requirements.txt çalıştır.\n' >&2
    exit 1
fi
db_dir="${XDG_DATA_HOME:-$HOME/.local/share}/teknik-servis/postgresql"
data_dir="$db_dir/data"
port=55433
db_user="$(id -un)"
db_args=(-h "$db_dir" -p "$port" -U "$db_user" -w)
psql_args=(-X "${db_args[@]}" -v ON_ERROR_STOP=1)
unset PGHOSTADDR PGSERVICE

if [[ "$action" == dur ]]; then
    if [[ -f "$data_dir/PG_VERSION" ]] && pg_ctl -D "$data_dir" status >/dev/null; then
        pg_ctl -D "$data_dir" -m fast -w stop
    else
        printf 'Teknik Servis PostgreSQL sunucusu kapalı.\n'
    fi
    exit 0
fi

if [[ ! -f "$data_dir/PG_VERSION" ]]; then
    mkdir -p -- "$db_dir"
    initdb -D "$data_dir" --locale-provider=builtin --builtin-locale=C.UTF-8 --encoding=UTF8 \
        --auth-local=peer --auth-host=scram-sha-256 --no-instructions \
        -c "unix_socket_directories=$db_dir" -c "listen_addresses=" -c "port=$port"
else
    read -r data_major < "$data_dir/PG_VERSION"
    if [[ "$server_version" != "postgres (PostgreSQL) $data_major."* ]]; then
        printf 'Proje verisi PostgreSQL %s için oluşturulmuş. Kurulu sürüm: %s\n' "$data_major" "$server_version" >&2
        exit 1
    fi
fi
if ! pg_ctl -D "$data_dir" status >/dev/null; then
    pg_ctl -D "$data_dir" -l "$db_dir/postgresql.log" -w start
fi

load_schema() {
    psql "${psql_args[@]}" -q -o /dev/null --single-transaction -d "$1" -f "$repo_dir/Teknik_Servis.sql"
}

apply_migrations() {
    local migration
    for migration in "$repo_dir"/migrations/[0-9][0-9][0-9]-*.sql; do
        psql "${psql_args[@]}" -q -o /dev/null -d "$1" -f "$migration"
    done
}

if [[ "$action" == baslat ]]; then
    db_exists="$(psql "${psql_args[@]}" -d postgres -Atc "SELECT 1 FROM pg_database WHERE datname = 'teknik_servis_demo'")"
    if [[ "$db_exists" != 1 ]]; then
        createdb "${db_args[@]}" --maintenance-db=postgres teknik_servis_demo
    fi
    schema_exists="$(psql "${psql_args[@]}" -d teknik_servis_demo -Atc "SELECT 1 FROM pg_tables WHERE schemaname='public' LIMIT 1")"
    if [[ "$schema_exists" != 1 ]]; then
        load_schema teknik_servis_demo
    fi
    apply_migrations teknik_servis_demo
    printf 'Geliştirme veritabanı hazır: teknik_servis_demo (%s)\n' "$server_version"
    printf 'Yerel bağlantı: psql -h %q -p %s -d teknik_servis_demo\n' "$db_dir" "$port"
else
    test_db="teknik_servis_test_$(date +%s)_$$"
    createdb "${db_args[@]}" --maintenance-db=postgres "$test_db"
    trap 'dropdb "${db_args[@]}" --maintenance-db=postgres "$test_db"' EXIT
    load_schema "$test_db"
    apply_migrations "$test_db"
    psql "${psql_args[@]}" -q -o /dev/null -d "$test_db" -f "$repo_dir/tests/veritabani.sql"
    if [[ "$action" == test-tumu ]]; then
        cd -- "$repo_dir"
        PGHOST="$db_dir" PGPORT="$port" PGUSER="$db_user" TEKNIK_SERVIS_TEST_DSN="dbname=$test_db" \
            .venv/bin/python -m unittest discover -s tests -v
    fi
fi
