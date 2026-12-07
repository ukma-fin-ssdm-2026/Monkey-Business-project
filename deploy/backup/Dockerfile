# Інструмент: Claude Code.
# Застосування: образ вузла «Backup job» з діаграми розгортання: pg_dump тієї ж
# версії, що й сервер БД, шифрування age і завантаження в S3-сумісне сховище
# через rclone (межа довіри TB-5).
# Верифікація: цикл «копія → відновлення» пройдено локально скриптом
# deploy/backup/test-roundtrip.sh.

FROM postgres:17-alpine

RUN apk add --no-cache age rclone

COPY backup.sh restore.sh /usr/local/bin/
RUN chmod 0755 /usr/local/bin/backup.sh /usr/local/bin/restore.sh \
    && mkdir /work && chown postgres:postgres /work

# uid 70 in the base image; the job needs no privileges.
USER postgres
WORKDIR /work
ENTRYPOINT []
CMD ["backup.sh"]
