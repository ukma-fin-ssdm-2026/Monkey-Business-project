#!/bin/sh
# Інструмент: Claude Code.
# Застосування: відновлення БД з резервної копії — завантаження зі сховища,
# розшифрування приватним ключем age і pg_restore. Приватного ключа на сервері
# немає: його передають на час відновлення через BACKUP_AGE_IDENTITY_FILE.
# Верифікація: deploy/backup/test-roundtrip.sh відновлює копію в порожню базу
# й порівнює кількість рядків.
#
# Usage: restore.sh [<object key> | latest]
# Restores into $PGDATABASE on $PGHOST. The target database must exist; its
# objects are replaced (pg_restore --clean --if-exists).
set -eu
set -o pipefail

: "${BACKUP_AGE_IDENTITY_FILE:?BACKUP_AGE_IDENTITY_FILE must point to the age private key}"
: "${BACKUP_S3_ENDPOINT:?BACKUP_S3_ENDPOINT must be set}"
: "${BACKUP_S3_BUCKET:?BACKUP_S3_BUCKET must be set}"
: "${BACKUP_S3_ACCESS_KEY_ID:?BACKUP_S3_ACCESS_KEY_ID must be set}"
: "${BACKUP_S3_SECRET_ACCESS_KEY:?BACKUP_S3_SECRET_ACCESS_KEY must be set}"
prefix="${BACKUP_S3_PREFIX:-daily}"

export RCLONE_CONFIG_STORE_TYPE=s3
export RCLONE_CONFIG_STORE_PROVIDER="${BACKUP_S3_PROVIDER:-Cloudflare}"
export RCLONE_CONFIG_STORE_ENDPOINT="$BACKUP_S3_ENDPOINT"
export RCLONE_CONFIG_STORE_ACCESS_KEY_ID="$BACKUP_S3_ACCESS_KEY_ID"
export RCLONE_CONFIG_STORE_SECRET_ACCESS_KEY="$BACKUP_S3_SECRET_ACCESS_KEY"
export RCLONE_CONFIG_STORE_REGION="${BACKUP_S3_REGION:-auto}"
export RCLONE_CONFIG_STORE_NO_CHECK_BUCKET=true

key="${1:-latest}"
if [ "$key" = "latest" ]; then
    # Names carry a UTC timestamp, so the last one in sorted order is the newest.
    name=$(rclone lsf --files-only "store:${BACKUP_S3_BUCKET}/${prefix}/" | sort | tail -n 1)
    if [ -z "$name" ]; then
        echo "restore: no backups under ${prefix}/" >&2
        exit 1
    fi
    key="${prefix}/${name}"
fi

file="/work/restore.dump.age"
trap 'rm -f "$file" /work/restore.dump' EXIT

echo "restore: downloading $key"
rclone copyto "store:${BACKUP_S3_BUCKET}/${key}" "$file"
age --decrypt --identity "$BACKUP_AGE_IDENTITY_FILE" --output /work/restore.dump "$file"

echo "restore: restoring into ${PGDATABASE} on ${PGHOST}"
pg_restore --clean --if-exists --no-owner --no-privileges --exit-on-error \
    --dbname "$PGDATABASE" /work/restore.dump

echo "RESTORE_OK $key"
