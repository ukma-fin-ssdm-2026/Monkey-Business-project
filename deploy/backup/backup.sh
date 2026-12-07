#!/bin/sh
# Інструмент: Claude Code.
# Застосування: щоденна резервна копія БД — pg_dump, шифрування age відкритим
# ключем і завантаження в S3-сумісне сховище (діаграма розгортання, TB-5).
# Верифікація: deploy/backup/test-roundtrip.sh (копія, відновлення, порівняння
# рядків).
set -eu
set -o pipefail

: "${BACKUP_AGE_RECIPIENT:?BACKUP_AGE_RECIPIENT must be set (age public key)}"
: "${BACKUP_S3_ENDPOINT:?BACKUP_S3_ENDPOINT must be set}"
: "${BACKUP_S3_BUCKET:?BACKUP_S3_BUCKET must be set}"
: "${BACKUP_S3_ACCESS_KEY_ID:?BACKUP_S3_ACCESS_KEY_ID must be set}"
: "${BACKUP_S3_SECRET_ACCESS_KEY:?BACKUP_S3_SECRET_ACCESS_KEY must be set}"
prefix="${BACKUP_S3_PREFIX:-daily}"

# rclone is configured through the environment only, so no credentials file
# is ever written. no_check_bucket: a bucket-scoped token may not list or
# create buckets, and rclone would otherwise fail with 403 before uploading.
export RCLONE_CONFIG_STORE_TYPE=s3
export RCLONE_CONFIG_STORE_PROVIDER="${BACKUP_S3_PROVIDER:-Cloudflare}"
export RCLONE_CONFIG_STORE_ENDPOINT="$BACKUP_S3_ENDPOINT"
export RCLONE_CONFIG_STORE_ACCESS_KEY_ID="$BACKUP_S3_ACCESS_KEY_ID"
export RCLONE_CONFIG_STORE_SECRET_ACCESS_KEY="$BACKUP_S3_SECRET_ACCESS_KEY"
export RCLONE_CONFIG_STORE_REGION="${BACKUP_S3_REGION:-auto}"
export RCLONE_CONFIG_STORE_NO_CHECK_BUCKET=true

stamp=$(date -u +%Y%m%dT%H%M%SZ)
name="${PGDATABASE}-${stamp}.dump.age"
file="/work/$name"
trap 'rm -f "$file"' EXIT

# Only the public key is on the server: a stolen server cannot read old copies.
# pipefail makes a failed pg_dump fail the job instead of uploading a stub.
pg_dump --format=custom --no-owner --no-privileges \
    | age --encrypt --recipient "$BACKUP_AGE_RECIPIENT" --output "$file"

local_size=$(stat -c %s "$file")
if [ "$local_size" -lt 1024 ]; then
    echo "backup: dump is only $local_size bytes, refusing to upload" >&2
    exit 1
fi

remote="store:${BACKUP_S3_BUCKET}/${prefix}/${name}"
rclone copyto "$file" "$remote"

remote_size=$(rclone size --json "$remote" | sed -n 's/.*"bytes":\([0-9]*\).*/\1/p')
if [ "$remote_size" != "$local_size" ]; then
    echo "backup: uploaded size $remote_size differs from local $local_size" >&2
    exit 1
fi

echo "BACKUP_OK ${prefix}/${name} ${local_size} bytes"
