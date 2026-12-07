#!/usr/bin/env bash
# Інструмент: Claude Code.
# Застосування: локальна наскрізна перевірка резервного копіювання без Azure і
# Cloudflare: PostgreSQL у контейнері, підставне S3-сховище (rclone serve s3),
# запуск backup.sh, відновлення restore.sh в окрему базу й порівняння даних.
# Верифікація: скрипт завершується рядком BACKUP_ROUNDTRIP_OK лише коли всі
# перевірки пройдено.
#
# Usage: deploy/backup/test-roundtrip.sh
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
net="mb-backup-test-$$"
image="mb-backup:roundtrip"
work=$(mktemp -d)

cleanup() {
    docker rm -f "$net-db" "$net-s3" >/dev/null 2>&1 || true
    docker network rm "$net" >/dev/null 2>&1 || true
    rm -rf "$work"
}
trap cleanup EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "ok: $*"; }

docker build -q -t "$image" "$here" >/dev/null
[[ "$(docker run --rm "$image" id -u)" != "0" ]] || fail "backup image runs as root"
ok "image runs as non-root"

# Throwaway values, generated per run.
db_secret="run-$(head -c 9 /dev/urandom | od -An -tx1 | tr -d ' \n')"
s3_secret="run-$(head -c 9 /dev/urandom | od -An -tx1 | tr -d ' \n')"
docker run --rm "$image" age-keygen 2>/dev/null > "$work/age.key"
docker run --rm "$image" age-keygen 2>/dev/null > "$work/other.key"
chmod 644 "$work/age.key" "$work/other.key"
recipient=$(sed -n 's/^# public key: //p' "$work/age.key")

docker network create "$net" >/dev/null
docker run -d --name "$net-db" --network "$net" --network-alias db \
    -e POSTGRES_DB=interview_board -e POSTGRES_USER=interview_board \
    -e "POSTGRES_PASSWORD=$db_secret" postgres:17-alpine >/dev/null
docker run -d --name "$net-s3" --network "$net" --network-alias s3 --tmpfs /work:uid=70,gid=70 \
    "$image" rclone serve s3 --addr=:9000 "--auth-key=localkey,$s3_secret" /work >/dev/null

for _ in $(seq 1 30); do
    docker exec "$net-db" pg_isready -q -U interview_board -d interview_board && break
    sleep 1
done
psql_db() { docker exec -i "$net-db" psql -q -U interview_board -d "$1" -At "${@:2}"; }
# pg_isready can answer while the entrypoint is still restarting the server.
for _ in $(seq 1 30); do
    psql_db interview_board -c 'select 1' >/dev/null 2>&1 && break
    sleep 1
done
psql_db interview_board -c "create table users (id int primary key, email text not null);
    insert into users select n, 'user' || n || '@example.com' from generate_series(1, 250) n;"
docker exec "$net-s3" mkdir -p /work/backups

run_job() {
    docker run --rm --network "$net" \
        -e PGHOST=db -e PGDATABASE=interview_board -e PGUSER=interview_board \
        -e "PGPASSWORD=$db_secret" \
        -e BACKUP_S3_ENDPOINT=http://s3:9000 -e BACKUP_S3_BUCKET=backups \
        -e BACKUP_S3_ACCESS_KEY_ID=localkey -e "BACKUP_S3_SECRET_ACCESS_KEY=$s3_secret" \
        -e BACKUP_S3_PROVIDER=Other "$@"
}

out=$(run_job -e "BACKUP_AGE_RECIPIENT=$recipient" "$image" 2>&1) || fail "backup failed: $out"
grep -q '^BACKUP_OK ' <<<"$out" || fail "backup did not report BACKUP_OK: $out"
object=$(docker exec "$net-s3" sh -c 'ls /work/backups/daily' | head -1)
[[ -n "$object" ]] || fail "no object in the bucket"
docker exec "$net-s3" sh -c "head -c 21 /work/backups/daily/$object" | grep -q 'age-encryption.org' \
    || fail "object is not age-encrypted"
ok "encrypted dump uploaded: $object"

if run_job "$image" >/dev/null 2>&1; then
    fail "backup ran without an encryption key"
fi
ok "backup refuses to run without an encryption key"

docker exec "$net-db" createdb -U interview_board restore_check
restore() {
    run_job -v "$1:/keys/age.key:ro" -e BACKUP_AGE_IDENTITY_FILE=/keys/age.key \
        -e PGDATABASE=restore_check "$image" restore.sh latest
}
if restore "$work/other.key" >/dev/null 2>&1; then
    fail "restore succeeded with the wrong key"
fi
ok "wrong key cannot decrypt"
out=$(restore "$work/age.key" 2>&1) || fail "restore failed: $out"
grep -q '^RESTORE_OK ' <<<"$out" || fail "restore did not report RESTORE_OK: $out"

src=$(psql_db interview_board -c 'select count(*), md5(string_agg(email, chr(44) order by id)) from users')
dst=$(psql_db restore_check -c 'select count(*), md5(string_agg(email, chr(44) order by id)) from users')
[[ "$src" == "$dst" ]] || fail "restored data differs: source $src, restored $dst"
ok "restored table matches the source ($dst)"

echo "BACKUP_ROUNDTRIP_OK"
