# Розгортання в Azure

Документ описує, як **Tech Interview Board** розгорнуто зараз і як оновлювати розгортання. Стан на 07.12.2026: версія API `0.1.8`, образ зібрано з коміту `4a0703e` workflow розгортання.

Розгортання відповідає [діаграмі розгортання](architecture/uml/deployment-diagram.puml): застосунок працює на керованих сервісах Azure, тому окремого сервера з nginx і Docker Compose немає — TLS, роздачу статики й перезапуск контейнера забезпечує платформа. Prometheus і Grafana з діаграми працюють у репліці `mb-api` — розділ [Статистика використання (FR-026)](#статистика-використання-fr-026); із вузлів діаграми не розгорнуто лише `postgres_exporter`. Резервне копіювання описано в розділі [Резервні копії](#резервні-копії). Функції застосунку з діаграми, яких ще немає в коді, — Service Worker і виклики LLM API. Планувальник нагадувань APScheduler у коді є й працює лише зі змінною `REMINDERS_ENABLED=true` ([src/api/README.md](../src/api/README.md#нагадування-про-дедлайн-fr-016-fr-018-rel-3)).

## Публічні адреси

| Що | Адреса |
|---|---|
| Застосунок | https://www.interviewboard.app |
| Застосунок (стандартна адреса Azure) | https://gentle-rock-0655cc303.6.azurestaticapps.net |
| Backend API | https://mb-api.calmmeadow-96006ddf.northeurope.azurecontainerapps.io |
| Swagger UI розгорнутого API | https://mb-api.calmmeadow-96006ddf.northeurope.azurecontainerapps.io/api-docs |
| Перевірка стану API | https://mb-api.calmmeadow-96006ddf.northeurope.azurecontainerapps.io/health |

Працездатність перевірено 01.11.2026:
- `/health` повертає `200 {"status":"ok"}`, `/openapi.json` — версію `0.1.7`;
- маршрути SPA `/board` і `/invitations/<token>` відкриваються напряму (без 404);
- CORS-запит до API дозволено з обох адрес фронтенду;
- реєстрацію, створення дошки й картки та запрошення ментора (лист надходить у скриньку Mailtrap) перевірено вручну в браузері.

Повторна перевірка HTTP-запитами 08.12.2026: `/health` — `200`, `/grafana/login` — `200`, `/metrics` без токена — `401`, тобто ревізію з моніторингом застосовано. Доступність API для REL-1 показує дашборд Grafana «Доступність API» — див. [validation/uptime.md](validation/uptime.md).

## Схема

```mermaid
flowchart LR
    user["Браузер користувача"]
    dns["DNS name.com<br/>CNAME www"]
    swa["Azure Static Web Apps, план Free<br/>mb-web: React SPA"]
    api["Azure Container Apps, план Consumption<br/>mb-api: FastAPI + Uvicorn,<br/>NGINX, Prometheus, Grafana<br/>North Europe"]
    pg[("Azure Database for PostgreSQL<br/>Flexible Server B1ms, PostgreSQL 17<br/>North Europe")]
    acr[("Azure Container Registry<br/>mbacrnsydorchuk")]
    mail["Mailtrap Email Sending<br/>домен interviewboard.app"]
    job["Container Apps Job mb-backup<br/>щодня: pg_dump + шифрування age"]
    r2[("Cloudflare R2<br/>бакет mb-db-backups")]

    user -.->|"DNS"| dns
    user -->|"HTTPS: статика SPA"| swa
    user -->|"HTTPS: REST + JWT, CORS"| api
    acr -->|"образ контейнера"| api
    acr -->|"образ контейнера"| job
    job -->|"SQL 5432, TLS"| pg
    job -->|"HTTPS: зашифрований дамп"| r2
    api -->|"SQL 5432, TLS"| pg
    api -->|"HTTPS API"| mail
```

Браузер завантажує SPA зі Static Web Apps і далі звертається до API напряму. API працює на іншому origin, тому потрібен CORS. API підключається до PostgreSQL через TLS, а листи-запрошення менторам і нагадування про дедлайни надсилає через Mailtrap з адреси `noreply@interviewboard.app`.

## Ресурси Azure

Підписка — pay-as-you-go (07.12.2026 переведена з Azure Free Trial після завершення пробного періоду), ліміту витрат немає. Усі ресурси розміщено в групі `monkey-business`.

| Ресурс | Тип | Регіон | Конфігурація |
|---|---|---|---|
| `mb-pg-nsydorchuk` | Azure Database for PostgreSQL, Flexible Server | North Europe | Burstable `Standard_B1ms`, 32 GiB, PostgreSQL 17, HA вимкнено, автоматичні резервні копії 7 днів, база `interview_board` |
| `mb-env` | Container Apps Environment | North Europe | план Consumption, журнали не зберігаються (`--logs-destination none`) |
| `mb-api` | Container App | North Europe | образ `mbacrnsydorchuk.azurecr.io/mb-api:<короткий SHA>` (його оновлює workflow розгортання); після патча з розділу [Статистика використання (FR-026)](#статистика-використання-fr-026) — одна постійна репліка з чотирма контейнерами (`mb-api`, `metrics-proxy`, `prometheus`, `grafana`), сумарно 1 vCPU / 2 GiB; коли моніторинг вимкнено — лише `mb-api`, 0.25 vCPU / 0.5 GiB, 0–1 репліка ([увімкнення й вимкнення](#увімкнення-й-вимкнення-моніторингу)); зовнішній ingress на порт 8000 |
| `mbacrnsydorchuk` | Container Registry | North Europe | рівень Standard, обліковий запис адміністратора вимкнено; образи API, які публікує workflow розгортання |
| `mb-deploy` | Керована ідентичність (user-assigned) | North Europe | вхід workflow розгортання через OIDC; Contributor на групу, AcrPush на реєстр |
| `mb-backup` | Container Apps Job | North Europe | за розкладом `30 2 * * *` (UTC), образ `mbacrnsydorchuk.azurecr.io/mb-backup:<короткий SHA>`, 0.25 vCPU / 0.5 GiB, системна ідентичність для завантаження образу; створено 08.12.2026 — див. [Резервні копії](#резервні-копії) |
| `mb-web` | Static Web App | West Europe (контент роздається глобально) | план Free, домени `www.interviewboard.app` і стандартний `*.azurestaticapps.net` |

PostgreSQL розміщено в North Europe, бо Free Trial не дозволив створити сервер у West Europe (`The location is restricted from performing this operation`). API працює в тому ж регіоні, що й база.

**Домен.** `interviewboard.app` зареєстровано на name.com. У DNS налаштовано запис `CNAME www → gentle-rock-0655cc303.6.azurestaticapps.net`. TLS-сертифікат видає Azure автоматично. Домен без `www` не налаштовано.

## Конфігурація

### API

Змінні середовища контейнера `mb-api`:

| Змінна | Джерело | Значення / призначення |
|---|---|---|
| `DATABASE_URL` | секрет `db-url` | `postgresql+psycopg://<адмін>:<пароль>@mb-pg-nsydorchuk.postgres.database.azure.com:5432/interview_board?sslmode=require` |
| `JWT_SECRET` | секрет `jwt-secret` | випадковий ключ підпису токенів (`openssl rand -hex 32`) |
| `FRONTEND_URL` | звичайна змінна | `https://www.interviewboard.app` — база посилань у листах-запрошеннях |
| `MAILTRAP_API_TOKEN` | секрет `mailtrap` | токен Mailtrap API з доступом до домену відправки `interviewboard.app`; без нього запрошення менторів завершуються помилкою, а нагадування не надсилаються |
| `MAILTRAP_SANDBOX` | звичайна змінна | `false` — листи доходять до реальних адрес ([Відправка справжніх листів](#відправка-справжніх-листів-mailtrap)); `true` — у тестову скриньку Mailtrap |
| `MAILTRAP_INBOX_ID` | звичайна змінна | потрібна лише при `MAILTRAP_SANDBOX=true`: ідентифікатор тестової скриньки (`4439163`) |
| `MAIL_FROM_EMAIL` | звичайна змінна | `noreply@interviewboard.app` — адреса відправника; домен має бути підтверджений у Mailtrap |
| `MAIL_FROM_NAME` | звичайна змінна | `Interview Board` — ім'я відправника |
| `REMINDERS_ENABLED` | звичайна змінна | `true` вмикає планувальник нагадувань (FR-016); потребує постійної репліки (`--min-replicas 1`) |
| `REMINDER_INTERVAL_MINUTES` | звичайна змінна | як часто планувальник перевіряє дедлайни, хвилин |

Значення секретів зберігаються лише в Azure, у репозиторії їх немає. Пароль адміністратора БД зберігає власник підписки.

Під час старту контейнер виконує `alembic upgrade head` і запускає uvicorn на порту 8000 від непривілейованого користувача `app` (див. [`Dockerfile`](../Dockerfile)). Реплік не більше однієї, тому міграції не запускаються паралельно. Після 300 с без запитів кількість реплік зменшується до нуля. Перший запит після паузи чекає на холодний старт: запуск контейнера й перевірку міграцій.

### Фронтенд

- `VITE_API_BASE_URL` задається під час збірки й дорівнює адресі API.
- [`src/frontend/public/staticwebapp.config.json`](../src/frontend/public/staticwebapp.config.json) повертає `index.html` для маршрутів SPA (`/board`, `/invitations/...`), тому оновлення сторінки не дає 404.

### CORS

Бекенд не підключає `CORSMiddleware`, тому CORS налаштовано на рівні ingress Container Apps:
- origins — обидві адреси фронтенду;
- методи — `GET`, `POST`, `PUT`, `PATCH`, `DELETE`, `OPTIONS`;
- заголовки — `Authorization`, `Content-Type`.

Токен передається в заголовку `Authorization`, cookies не використовуються, тому `allowCredentials` вимкнено.

## Оновлення розгортання

Розгортання запускається вручну: або однією кнопкою через workflow [`deploy-azure.yml`](../.github/workflows/deploy-azure.yml), або локально за кроками з розділів [Backend](#backend) і [Frontend](#frontend). CI ([`ci.yml`](../.github/workflows/ci.yml) та інші workflow у `.github/workflows/`) запускає тести й збірку для PR і `main`. Без участі людини розгортається лише документація API на GitHub Pages ([`deploy-api-docs.yml`](../.github/workflows/deploy-api-docs.yml)).

### Автоматичне розгортання (GitHub Actions)

На GitHub: **Actions → Deploy to Azure → Run workflow**, гілка `main`, поле `target` — `all`, `api` або `frontend`. Workflow працює лише на `main` і розгортає коміт, на який вказує `main` у момент запуску.

Що він робить:
1. збирає образ API з тегом короткого SHA коміту й публікує його в Azure Container Registry `mbacrnsydorchuk.azurecr.io/mb-api`;
2. збирає фронтенд (`npm run build` з `VITE_API_BASE_URL`);
3. входить в Azure, перемикає `mb-api` на новий образ і чекає, доки нова ревізія стане готовою;
4. отримує в Azure токен розгортання `mb-web` і завантажує `dist` через SWA CLI;
5. перевіряє, що `/health` API і головна сторінка застосунку повертають 200.

Якщо нова ревізія API не запускається (помилка міграції, зламаний образ), крок 3 завершується помилкою, а трафік далі обслуговує попередня ревізія.

**Вхід в Azure — через OIDC.** У групі `monkey-business` є керована ідентичність `mb-deploy` з роллю Contributor на цю групу. Вона довіряє токенам GitHub лише від запусків цього репозиторію на гілці `main`. Паролів чи ключів Azure в секретах GitHub немає, тому на спільних раннерах курсу нема чого викрасти надовго.

Секрети репозиторію (**Settings → Secrets and variables → Actions**):

| Секрет | Значення |
|---|---|
| `AZURE_CLIENT_ID` | `clientId` ідентичності `mb-deploy` |
| `AZURE_TENANT_ID` | ідентифікатор каталогу (tenant) університету |
| `AZURE_SUBSCRIPTION_ID` | ідентифікатор підписки |

Одноразове налаштування ідентичності (Azure Cloud Shell, власник підписки):

```bash
RG=monkey-business
az provider register --namespace Microsoft.ManagedIdentity
az identity create -g $RG -n mb-deploy -l northeurope
az identity federated-credential create -g $RG --identity-name mb-deploy --name github-main \
  --issuer https://token.actions.githubusercontent.com \
  --subject 'repo:ukma-fin-ssdm-2026@317600202/Monkey-Business-project@1360509309:ref:refs/heads/main' \
  --audiences api://AzureADTokenExchange
az role assignment create \
  --assignee-object-id $(az identity show -g $RG -n mb-deploy --query principalId -o tsv) \
  --assignee-principal-type ServicePrincipal \
  --role b24988ac-6180-42a0-ab88-20f7382dd24c \
  --scope $(az group show -n $RG --query id -o tsv)
az identity show -g $RG -n mb-deploy --query "{AZURE_CLIENT_ID:clientId, AZURE_TENANT_ID:tenantId}" -o table
az account show --query "{AZURE_SUBSCRIPTION_ID:id}" -o table
```

Значення `--subject` має точно збігатися з тим, що надсилає GitHub: для цієї організації воно містить числові ідентифікатори організації й репозиторію (`@317600202`, `@1360509309`). Якщо воно не збігається, вхід завершується помилкою `AADSTS700213`, а в її тексті є очікуване значення.

`b24988ac-…` — ідентифікатор вбудованої ролі Contributor. Останні дві команди виводять значення для секретів.

**Образ — в Azure Container Registry `mbacrnsydorchuk`.** Організація на GitHub забороняє публічні пакети, а Container Apps не може завантажити приватний пакет GHCR без персонального токена, тому образ зберігається в реєстрі в нашій підписці. Workflow отримує короткоживучий токен реєстру через ту саму ідентичність `mb-deploy` (роль AcrPush), а `mb-api` завантажує образ через власну системну ідентичність (роль AcrPull). Паролів реєстру немає, обліковий запис адміністратора реєстру вимкнено.

Одноразове налаштування реєстру (Azure Cloud Shell, власник підписки):

```bash
RG=monkey-business; ACR=mbacrnsydorchuk
az provider register --namespace Microsoft.ContainerRegistry --wait
az acr create -g $RG -n $ACR --sku Standard -l northeurope
ACR_ID=$(az acr show -n $ACR --query id -o tsv)

# mb-deploy публікує образи
az role assignment create \
  --assignee-object-id $(az identity show -g $RG -n mb-deploy --query principalId -o tsv) \
  --assignee-principal-type ServicePrincipal \
  --role 8311e382-0749-4cb8-b61a-304f252e45ec --scope $ACR_ID

# mb-api завантажує образи
az containerapp identity assign -g $RG -n mb-api --system-assigned
az role assignment create \
  --assignee-object-id $(az containerapp show -g $RG -n mb-api --query identity.principalId -o tsv) \
  --assignee-principal-type ServicePrincipal \
  --role 7f951dda-4ed3-4680-a7ca-43fe172d538d --scope $ACR_ID
az containerapp registry set -g $RG -n mb-api --server $ACR.azurecr.io --identity system
```

`8311e382-…` — роль AcrPush, `7f951dda-…` — AcrPull. Рівень реєстру має бути саме Standard: безкоштовний обсяг підписки покриває один реєстр Standard, а не Basic.

Розділи нижче описують ті самі кроки вручну — на випадок, коли workflow недоступний.

Команди `az` виконуються в Azure Cloud Shell (Bash) або локально після `az login`. Потрібна роль Contributor на групі `monkey-business`.

### Backend

Образ публікується в той самий Azure Container Registry, що й у workflow; обліковий запис адміністратора реєстру вимкнено, тому вхід — через `az acr login` (потрібен `az login` і право публікації в реєстр). Після злиття змін у `main` локально виконати:

```bash
git switch main && git pull
TAG=$(git rev-parse --short HEAD)
az acr login --name mbacrnsydorchuk
docker build -t mbacrnsydorchuk.azurecr.io/mb-api:$TAG .
docker push mbacrnsydorchuk.azurecr.io/mb-api:$TAG
```

Далі переключити контейнер на новий образ:

```bash
az containerapp update -g monkey-business -n mb-api --container-name mb-api \
  --image mbacrnsydorchuk.azurecr.io/mb-api:<TAG>
```

Нова ревізія застосовує міграції під час старту. Для відкату достатньо виконати ту саму команду з попереднім тегом. Список ревізій: `az containerapp revision list -g monkey-business -n mb-api -o table`.

### Frontend

```bash
cd src/frontend
npm ci
VITE_API_BASE_URL=https://mb-api.calmmeadow-96006ddf.northeurope.azurecontainerapps.io npx vite build
read -rs SWA_CLI_DEPLOYMENT_TOKEN && export SWA_CLI_DEPLOYMENT_TOKEN
docker run --rm -v "$PWD/dist:/app/dist:ro" -w /app -e SWA_CLI_DEPLOYMENT_TOKEN node:22 \
  npx --yes @azure/static-web-apps-cli deploy ./dist --env production
```

- **Токен розгортання** видає команда `az staticwebapp secrets list -g monkey-business -n mb-web --query properties.apiKey -o tsv`. Його не можна комітити чи публікувати.
- **SWA CLI запускається в контейнері `node:22`**, щоб його вбудований бінарний файл не залежав від бібліотек локальної системи (наприклад, NixOS).
- **`npx vite build` замість `npm run build`**: так не змінюється відстежуваний `tsconfig.tsbuildinfo`. Перевірку типів (`npm run build`) виконує CI у [`lab08-characterization.yml`](../.github/workflows/lab08-characterization.yml).

## Резервні копії

Вузол «Backup job» діаграми розгортання реалізовано як заплановане завдання Container Apps у тому самому середовищі `mb-env`. Додатково Azure сам зберігає копії сервера БД 7 днів; завдання потрібне, щоб мати зашифровану копію поза Azure (межа довіри TB-5).

**Стан на 08.12.2026:** завдання `mb-backup` і бакет `mb-db-backups` у Cloudflare R2 (розташування Eastern Europe, видалення об'єктів через 30 днів) створено. Перший запуск вручну завантажив об'єкт `daily/interview_board-20261208T000238Z.dump.age` розміром 21 kB. Того ж дня цю копію відновлено в локальну базу за підрозділом [Відновлення](#відновлення): `restore.sh latest` завершився рядком `RESTORE_OK`, у відновленій таблиці `users` 6 рядків.

**Політика:** копія щодня о 02:30 UTC (RPO 24 год), зберігання 30 днів (правило життєвого циклу в R2), відновлення вручну (орієнтовний RTO — 1 год).

**Як працює** ([`deploy/backup/backup.sh`](../deploy/backup/backup.sh)): `pg_dump` у форматі custom → шифрування [age](https://github.com/FiloSottile/age) відкритим ключем → завантаження `daily/<база>-<UTC-час>.dump.age` через rclone → звірка розміру у сховищі з локальним. Успішний запуск закінчується рядком `BACKUP_OK`. У завданні є лише відкритий ключ: той, хто отримає доступ до Azure чи до бакета, копії не прочитає. Приватний ключ зберігає власник поза Azure і репозиторієм.

Образ `mb-backup` збирає й публікує workflow `deploy-azure.yml` разом з образом API; якщо завдання вже існує, workflow перемикає його на новий образ.

### Створення завдання

1. **Ключ шифрування** (на своєму комп'ютері):

   ```bash
   age-keygen -o mb-backup.key
   ```

   Рядок `# public key: age1...` знадобиться нижче. Файл — приватний ключ; без нього копії неможливо розшифрувати.

2. **Cloudflare R2:** створити бакет `mb-db-backups` з розташуванням поза Ірландією (наприклад, Eastern Europe), додати правило життєвого циклу «видаляти об'єкти через 30 днів» і створити API-токен «Object Read & Write» лише для цього бакета. Записати Access Key ID, Secret Access Key та адресу `https://<account-id>.r2.cloudflarestorage.com`.

3. **Образ:** запустити workflow **Deploy to Azure** (`target: api`) і взяти тег образу з підсумку запуску.

4. **Завдання** (Azure Cloud Shell, власник підписки). Пароль БД і секретний ключ R2 вводяться з клавіатури й не потрапляють в історію команд:

   ```bash
   RG=monkey-business; ACR=mbacrnsydorchuk; JOB=mb-backup
   TAG=<короткий SHA з підсумку workflow>
   read -rsp "Пароль адміністратора БД: " PGPASS; echo
   read -rsp "R2 Secret Access Key: " S3SECRET; echo

   az containerapp job create -g $RG -n $JOB --environment mb-env \
     --trigger-type Schedule --cron-expression "30 2 * * *" \
     --replica-timeout 900 --replica-retry-limit 1 --parallelism 1 --replica-completion-count 1 \
     --image $ACR.azurecr.io/mb-backup:$TAG --cpu 0.25 --memory 0.5Gi \
     --mi-system-assigned --registry-server $ACR.azurecr.io --registry-identity system \
     --secrets "pg-password=$PGPASS" "s3-secret=$S3SECRET" \
     --env-vars PGHOST=mb-pg-nsydorchuk.postgres.database.azure.com PGDATABASE=interview_board \
       PGUSER=<адмін БД> PGSSLMODE=require PGPASSWORD=secretref:pg-password \
       BACKUP_AGE_RECIPIENT=<age1...> \
       BACKUP_S3_ENDPOINT=https://<account-id>.r2.cloudflarestorage.com \
       BACKUP_S3_BUCKET=mb-db-backups BACKUP_S3_ACCESS_KEY_ID=<Access Key ID> \
       BACKUP_S3_SECRET_ACCESS_KEY=secretref:s3-secret
   unset PGPASS S3SECRET
   ```

   Завдання завантажує образ через власну системну ідентичність. Якщо перший запуск завершиться помилкою завантаження образу, видати їй роль AcrPull вручну:

   ```bash
   az role assignment create \
     --assignee-object-id $(az containerapp job show -g $RG -n $JOB --query identity.principalId -o tsv) \
     --assignee-principal-type ServicePrincipal \
     --role 7f951dda-4ed3-4680-a7ca-43fe172d538d --scope $(az acr show -n $ACR --query id -o tsv)
   ```

5. **Перший запуск і перевірка:**

   ```bash
   az containerapp job start -g $RG -n $JOB
   az containerapp job execution list -g $RG -n $JOB \
     --query "[].{name:name, status:properties.status, start:properties.startTime}" -o table
   ```

   Статус `Succeeded` означає, що скрипт дійшов до `BACKUP_OK`; у бакеті R2 має з'явитися об'єкт `daily/interview_board-<час>.dump.age`. Журнали середовища не зберігаються, тому вивід запуску видно лише під час виконання: `az containerapp job logs show -g $RG -n $JOB --container $JOB --follow`.

### Відновлення

Відновлення виконується зі свого комп'ютера тим самим образом; приватний ключ нікуди не завантажується. Навчальне відновлення в локальну базу (робочу не зачіпає):

```bash
docker build -t mb-backup deploy/backup
docker network create mb-restore
docker run -d --name mb-restore-db --network mb-restore \
  -e POSTGRES_PASSWORD=<будь-який> -e POSTGRES_DB=restore_check postgres:17-alpine

# контейнер читає ключ від uid 70, тому потрібна тимчасова копія з правом читання
install -m 644 mb-backup.key /tmp/mb-backup.key
docker run --rm --network mb-restore -v /tmp/mb-backup.key:/keys/age.key:ro \
  -e BACKUP_AGE_IDENTITY_FILE=/keys/age.key \
  -e PGHOST=mb-restore-db -e PGUSER=postgres -e PGPASSWORD=<той самий> -e PGDATABASE=restore_check \
  -e BACKUP_S3_ENDPOINT=https://<account-id>.r2.cloudflarestorage.com -e BACKUP_S3_BUCKET=mb-db-backups \
  -e BACKUP_S3_ACCESS_KEY_ID=<Access Key ID> -e BACKUP_S3_SECRET_ACCESS_KEY=<Secret Access Key> \
  mb-backup restore.sh latest
rm -f /tmp/mb-backup.key

docker exec mb-restore-db psql -U postgres -d restore_check -c "select count(*) from users"
docker rm -f mb-restore-db && docker network rm mb-restore
```

Успішне відновлення закінчується рядком `RESTORE_OK`. Замість `latest` можна вказати ключ конкретного об'єкта. Для відновлення робочої бази ті самі змінні `PG*` вказують на `mb-pg-nsydorchuk` (з `PGSSLMODE=require`; IP-адресу свого комп'ютера треба тимчасово додати у firewall сервера), а API на час відновлення зупиняють. `restore.sh` замінює об'єкти цільової бази (`pg_restore --clean --if-exists`).

### Локальна перевірка

[`deploy/backup/test-roundtrip.sh`](../deploy/backup/test-roundtrip.sh) без Azure і Cloudflare піднімає PostgreSQL і підставне S3-сховище (`rclone serve s3`), запускає `backup.sh`, відновлює копію `restore.sh` в окрему базу й перевіряє, що: образ працює не від root; об'єкт у сховищі зашифровано; без відкритого ключа копія не створюється; чужим ключем її не розшифрувати; відновлена таблиця збігається з вихідною (кількість рядків і контрольна сума). Успішний прогін закінчується рядком `BACKUP_ROUNDTRIP_OK`.

## Статистика використання (FR-026)

API, Prometheus, Grafana й NGINX працюють в одній репліці чинного `mb-api`. Публічний HTTPS-вхід зберігає порт `8000` і адресу API. NGINX спрямовує `/grafana/` до Grafana на `127.0.0.1:3000`, а решту шляхів — до FastAPI на `127.0.0.1:8001`. Grafana звертається до Prometheus на `127.0.0.1:9090`. [Локальний запуск у Docker Compose](../src/api/README.md#статистика-використання-fr-026).

Ревізія використовує одну постійну репліку. Кожен із чотирьох контейнерів отримує `0.25 vCPU / 0.5 GiB`, сумарно `1 vCPU / 2 GiB` (до 08.12.2026 Grafana мала `1 vCPU / 2 GiB`, сумарно `1.75 vCPU / 3.5 GiB`). Prometheus зберігає історію в тимчасовому сховищі репліки. Після її заміни збір історії починається заново, а поточні підсумки знову читаються з PostgreSQL.

1. Згенеруйте й збережіть у менеджері паролів окремий випадковий пароль для спільного акаунта Grafana `admin`. Введіть його в терміналі, коли команда запропонує це зробити. Azure зберігатиме пароль і токен збору метрик у двох окремих секретах.

   ```bash
   printf 'Пароль Grafana: '
   read -rs GRAFANA_ADMIN_PASSWORD
   printf '\n'
   az containerapp secret set -g monkey-business -n mb-api --secrets \
     "metrics-scrape-token=$(openssl rand -hex 32)" \
     "grafana-admin-password=$GRAFANA_ADMIN_PASSWORD" \
     --output none && unset GRAFANA_ADMIN_PASSWORD
   ```

2. З кореня репозиторію зберіть та опублікуйте в ACR образи `mb-api`, `mb-metrics-proxy`, `mb-prometheus` і `mb-grafana` для `linux/amd64` з однаковим тегом. Існуюча системна ідентичність `mb-api` використовується для завантаження всіх чотирьох образів.

   ```bash
   REGISTRY=mbacrnsydorchuk.azurecr.io
   TAG=$(git rev-parse --short HEAD)
   az acr login --name mbacrnsydorchuk
   docker buildx build --platform linux/amd64 --provenance=false --push -t "$REGISTRY/mb-api:$TAG" .
   docker buildx build --platform linux/amd64 --provenance=false --push -t "$REGISTRY/mb-metrics-proxy:$TAG" monitoring/proxy
   docker buildx build --platform linux/amd64 --provenance=false --push -t "$REGISTRY/mb-prometheus:$TAG" \
     --build-arg API_HOST=127.0.0.1:8001 monitoring/prometheus
   docker buildx build --platform linux/amd64 --provenance=false --push -t "$REGISTRY/mb-grafana:$TAG" monitoring/grafana
   ```

3. Застосуйте патч нової ревізії в тому самому терміналі, щоб використати `REGISTRY` і `TAG` з попереднього кроку. Файл створюється в приватній тимчасовій директорії. Патч зберігає поточні змінні API, глобальний ingress та конфігурацію ACR.

   ```bash
   MB_APP_ID=$(az containerapp show -g monkey-business -n mb-api --query id -o tsv)
   MB_PATCH_DIR=$(mktemp -d)
   az containerapp show -g monkey-business -n mb-api -o json > "$MB_PATCH_DIR/current.json" &&
     jq --arg registry "$REGISTRY" --arg tag "$TAG" --arg revision "mon-$(date -u +%Y%m%d%H%M%S)" \
        -f monitoring/azure/mb-api.jq \
        "$MB_PATCH_DIR/current.json" > "$MB_PATCH_DIR/revision.json" &&
     az rest --method patch --uri "https://management.azure.com$MB_APP_ID?api-version=2025-07-01" \
       --body "@$MB_PATCH_DIR/revision.json" --output none
   ```

4. Відкрийте `/grafana/` на HTTPS-адресі `mb-api` і ввійдіть як `admin` із паролем із першого кроку. Анонімний доступ і самореєстрація вимкнені.

Після першого налаштування **Deploy to Azure → `api`** оновлює образ контейнера `mb-api` у спільній ревізії. Для оновлення образів моніторингу застосуйте новий патч.

Дашборд «Доступність API» (REL-1) і правило Prometheus `interview_board:probe_ok` додано 08.12.2026 у `monitoring/`; у розгорнутій ревізії вони з'являться після повторення кроків 2–3 (нові образи `mb-prometheus` і `mb-grafana`). Опис — [validation/uptime.md](validation/uptime.md).

### Увімкнення й вимкнення моніторингу

Постійна репліка з моніторингом вичерпує безкоштовний місячний обсяг Container Apps за 50 годин, тому поза демонстраціями моніторинг вимкнено. Обидві дії не потребують змін у коді й нової збірки: образи з кроку 2 лишаються в реєстрі.

**Вимкнути** — лишається тільки контейнер API на порту 8000 з масштабуванням до нуля; образ API, змінні й секрети не змінюються:

```bash
MB_APP_ID=$(az containerapp show -g monkey-business -n mb-api --query id -o tsv)
MB_PATCH_DIR=$(mktemp -d)
az containerapp show -g monkey-business -n mb-api -o json > "$MB_PATCH_DIR/current.json" &&
  jq --arg revision "off-$(date -u +%Y%m%d%H%M%S)" -f monitoring/azure/mb-api-off.jq \
     "$MB_PATCH_DIR/current.json" > "$MB_PATCH_DIR/revision.json" &&
  az rest --method patch --uri "https://management.azure.com$MB_APP_ID?api-version=2025-07-01" \
    --body "@$MB_PATCH_DIR/revision.json" --output none
```

**Увімкнути** — крок 3 вище з `REGISTRY=mbacrnsydorchuk.azurecr.io` і тим `TAG`, з яким зібрано образи на кроці 2. Якщо Grafana забракне ресурсів, додайте до `jq` аргументи `--arg grafana_cpu 0.5 --arg grafana_memory 1Gi`.

Поки моніторинг вимкнено: `/grafana/` повертає 404, історія Prometheus не збирається (після ввімкнення дашборди починають з нуля), а планувальник нагадувань не працює, коли реплік нуль. `/metrics` і далі захищений токеном.

## Журнали та діагностика

```bash
az containerapp logs show -g monkey-business -n mb-api --follow --tail 100
az containerapp logs show -g monkey-business -n mb-api --type system --tail 50
az containerapp exec -g monkey-business -n mb-api --command sh
```

Команди за порядком:
1. вивід застосунку: запити uvicorn, міграції, трасування помилок;
2. події платформи: завантаження образу, запуск ревізій, перезапуски;
3. оболонка всередині запущеного контейнера.

Журнали доступні лише в реальному часі й лише поки працює репліка, історія не зберігається. Щоб зберігати історію, середовище `mb-env` можна під'єднати до Log Analytics (перші 5 GB на місяць безкоштовні).

## Доступ команди

Власник підписки надає доступ обліковим записам `@ukma.edu.ua`:

```bash
az role assignment create --assignee <email>@ukma.edu.ua --role Contributor \
  --scope $(az group show -n monkey-business --query id -o tsv)
```

Роль Contributor дає змогу переглядати журнали, оновлювати образ і налаштування. Водночас вона дозволяє читати секрети й видаляти ресурси групи. Роль Reader дає лише перегляд, без потокових журналів.

## Вартість і ліміти

| Сервіс | Що безкоштовно |
|---|---|
| Container Apps (Consumption) | Щомісяця 180 000 vCPU-с, 360 000 GiB-с і 2 млн запитів, без обмеження строку. Коли реплік нуль, оплата не нараховується. За 0.25 vCPU / 0.5 GiB це близько 200 активних годин на місяць. Ревізія з моніторингом тримає одну постійну репліку на 1 vCPU / 2 GiB, тож безкоштовного обсягу вистачає на 50 годин на місяць, решта оплачується. Тому моніторинг вмикають лише на потрібний час — [увімкнення й вимкнення](#увімкнення-й-вимкнення-моніторингу). |
| PostgreSQL B1ms | 750 год на місяць і 32 GB сховища протягом 12 місяців від створення облікового запису Azure |
| Static Web Apps | план Free |
| Підписка pay-as-you-go | Сама підписка безкоштовна, оплачується лише використання понад безкоштовні обсяги вище. Ліміту витрат немає, тому варто мати бюджет зі сповіщенням (Cost Management → Budgets). |
| Container Registry | Один реєстр Standard зі 100 GB сховища протягом 12 місяців від створення облікового запису Azure (перевірено на сторінці Free services порталу 07.12.2026); далі оплачується подобово |
| Керована ідентичність `mb-deploy` | безкоштовно |
| Завдання `mb-backup` | входить у той самий безкоштовний місячний обсяг Container Apps: один запуск на добу триває близько хвилини |
| Cloudflare R2 | 10 GB сховища на місяць безкоштовно, вихідний трафік не оплачується |
| Домен | $0 за перший рік, далі $26.99 на рік |

## Відомі обмеження

- **Розгортання не запускається саме**: workflow `deploy-azure.yml` треба запустити вручну після злиття в `main`.
- **Безкоштовний план Mailtrap** обмежує кількість листів на місяць; коли ліміт вичерпано, запрошення повертають 503, а нагадування повторюються на наступних запусках планувальника.
- **Резервне копіювання використовує обліковий запис адміністратора БД**: окремої ролі лише для читання (`pg_read_all_data`) не створено. Той самий пароль уже має контейнер API.
- **Про невдалу резервну копію ніхто не сповіщає**: статус запусків треба переглядати вручну (`az containerapp job execution list`); правил сповіщень у Prometheus і Grafana немає.
- **Журнали не зберігаються** (розділ [Журнали та діагностика](#журнали-та-діагностика)).
- **Моніторинг ([ADR-003](architecture/decisions/ADR-003.md)) розгорнуто частково й працює не постійно** ([увімкнення й вимкнення](#увімкнення-й-вимкнення-моніторингу)): Prometheus і Grafana працюють у тій самій репліці, що й API, тому не бачать її простою, а історія метрик зникає разом із реплікою; `postgres_exporter` не розгорнуто. Тому дашборд доступності (REL-1) показує окремо покриття вимірюваннями — [validation/uptime.md](validation/uptime.md).
- **Сервер БД має публічну адресу**: firewall пропускає всі IP-адреси Azure, а не лише наші ресурси. Захист — пароль і TLS.
- **Холодний старт** можливий лише без ревізії з моніторингом (`minReplicas = 0`): тоді перший запит після простою відповідає повільніше, а планувальник нагадувань не працює, поки реплік нуль.
- **Домен без `www`** не налаштовано.
- **PostgreSQL і Container Registry безкоштовні лише 12 місяців** від створення облікового запису Azure; далі сервер B1ms і реєстр оплачуються.

## Відтворення з нуля

1. Зареєструвати провайдерів ресурсів (один раз на підписку):

   ```bash
   for ns in Microsoft.App Microsoft.OperationalInsights Microsoft.DBforPostgreSQL Microsoft.Web; do
     az provider register --namespace $ns
   done
   ```

2. Створити базу даних:

   ```bash
   RG=monkey-business; LOC=northeurope; PG=mb-pg-nsydorchuk
   PGPASS="Mb1$(openssl rand -hex 16)"
   az group create -n $RG -l westeurope
   az postgres flexible-server create -g $RG -n $PG -l $LOC \
     --tier Burstable --sku-name Standard_B1ms --storage-size 32 --version 17 \
     --admin-user <адмін> --admin-password "$PGPASS" --public-access 0.0.0.0 --yes
   az postgres flexible-server db create -g $RG --server-name $PG --name interview_board
   ```

3. Створити реєстр командою `az acr create` з блоку «Одноразове налаштування реєстру» розділу [Автоматичне розгортання](#автоматичне-розгортання-github-actions), потім зібрати й опублікувати образ (перша команда розділу [Backend](#backend)).

4. Створити API:

   ```bash
   az extension add -n containerapp --upgrade --only-show-errors
   az containerapp env create -g $RG -n mb-env -l $LOC --logs-destination none
   DBURL="postgresql+psycopg://<адмін>:$PGPASS@$PG.postgres.database.azure.com:5432/interview_board?sslmode=require"
   az containerapp create -g $RG -n mb-api --environment mb-env \
     --image mcr.microsoft.com/k8se/quickstart:latest --target-port 8000 --ingress external \
     --cpu 0.25 --memory 0.5Gi --min-replicas 0 --max-replicas 1 \
     --secrets "db-url=$DBURL" "jwt-secret=$(openssl rand -hex 32)" \
     --env-vars DATABASE_URL=secretref:db-url JWT_SECRET=secretref:jwt-secret
   ```

   Застосунок створюється з тимчасовим публічним образом: до створення в нього ще немає системної ідентичності з правом завантажувати образи з реєстру. Далі виконати решту блоку «Одноразове налаштування реєстру» (ролі та `az containerapp registry set`) і перемкнути `mb-api` на свій образ другою командою розділу [Backend](#backend).

5. Створити фронтенд, налаштувати CORS і домен:

   ```bash
   az staticwebapp create -g $RG -n mb-web -l westeurope --sku Free
   WEB=$(az staticwebapp show -g $RG -n mb-web --query defaultHostname -o tsv)
   az containerapp ingress cors enable -g $RG -n mb-api \
     --allowed-origins https://$WEB https://www.interviewboard.app \
     --allowed-methods GET POST PUT PATCH DELETE OPTIONS --allowed-headers Authorization Content-Type
   az containerapp update -g $RG -n mb-api --set-env-vars FRONTEND_URL=https://www.interviewboard.app
   az staticwebapp hostname set -g $RG -n mb-web --hostname www.interviewboard.app
   ```

   Команду `hostname set` виконувати після створення CNAME-запису `www` у DNS.

6. Зібрати й розгорнути фронтенд (розділ [Frontend](#frontend)).

7. Додати токен Mailtrap:

   ```bash
   az containerapp secret set -g $RG -n mb-api --secrets "mailtrap=<токен>"
   az containerapp update -g $RG -n mb-api --set-env-vars MAILTRAP_API_TOKEN=secretref:mailtrap
   ```

   Щоб листи доходили до реальних адрес, далі виконати кроки розділу [Відправка справжніх листів](#відправка-справжніх-листів-mailtrap).

### Відправка справжніх листів (Mailtrap)

У режимі sandbox (`MAILTRAP_SANDBOX=true`) Mailtrap складає всі листи в тестову скриньку `4439163`, і до адресатів вони не доходять. Для справжньої відправки код змінювати не потрібно: `src/api/mailer.py` і запрошення менторів при `MAILTRAP_SANDBOX=false` надсилають листи через Mailtrap Email Sending API.

1. У Mailtrap: **Sending Domains → Add Domain** → `interviewboard.app`.
2. Записи, які показує Mailtrap (підтвердження домену, SPF, DKIM, DMARC), додати в DNS домену на name.com. Наявний запис `CNAME www` не змінювати.
3. Натиснути **Verify** і дочекатися статусу «Verified»; якщо Mailtrap попросить, пройти перевірку відповідності (compliance check) для домену.
4. **Settings → API Tokens → Add Token**: дати токену доступ до домену `interviewboard.app` (за потреби й до sandbox-скриньки, щоб повернутися в sandbox без зміни токена).
5. Оновити секрет і змінні контейнера; `update` створює нову ревізію, тож новий токен підхоплюється одразу:

   ```bash
   az containerapp secret set -g $RG -n mb-api --secrets "mailtrap=<новий токен>"
   az containerapp update -g $RG -n mb-api --container-name mb-api      --set-env-vars MAILTRAP_SANDBOX=false MAIL_FROM_EMAIL=noreply@interviewboard.app      --remove-env-vars MAILTRAP_INBOX_ID
   ```

6. Перевірка: на https://www.interviewboard.app запросити ментора на свою реальну адресу; для нагадувань — створити картку з дедлайном менш ніж за 24 години й дочекатися наступного запуску планувальника. Помилки відправки видно в журналах (`az containerapp logs show -g $RG -n mb-api --container mb-api`).

Повернення в sandbox:

```bash
az containerapp update -g $RG -n mb-api --container-name mb-api   --set-env-vars MAILTRAP_SANDBOX=true MAILTRAP_INBOX_ID=4439163
```

Особливості актуальної версії Azure CLI, виявлені під час налаштування:
- прапорця `--high-availability` більше немає (HA за замовчуванням вимкнено);
- `db create` приймає назву бази через `--name`;
- прапорець `--storage-size` слід задавати явно, бо за замовчуванням виділяється 128 GiB, що виходить за безкоштовний обсяг.

## Відповідність вимогам проміжного оцінювання

Вимоги взято зі сторінки [«Проміжне оцінювання проєкту»](https://ssdm-2026.cs-courses.org/midterm-evaluation.html).

| Вимога | Де виконано |
|---|---|
| [«1. Оцінювання документації (8 балів)»](<https://ssdm-2026.cs-courses.org/midterm-evaluation.html#1._Оцінювання_документації_(8_балів)_0>), критерій 5 «Інструкції запуску (локально/розгорнуто)» | Локальний запуск — [`src/api/README.md`](../src/api/README.md), [`src/frontend/README.md`](../src/frontend/README.md). Онлайн-доступ — розділ «Розгорнута версія» в [`README.md`](../README.md) і цей документ. |
| [«2. Оцінювання запуску та демонстрації проєкту (7 балів)»](<https://ssdm-2026.cs-courses.org/midterm-evaluation.html#2._Оцінювання_запуску_та_демонстрації_проєкту_(7_балів)_0>), рівень «Зовнішнє розгортання» | https://www.interviewboard.app |
| [«3. Примітки щодо подання»](<https://ssdm-2026.cs-courses.org/midterm-evaluation.html#3._Примітки_щодо_подання_0>): конфігурація CI/CD видима в репозиторії, документація відповідає поточному стану | CI — [`.github/workflows/`](../.github/workflows/). Розгортання — [`deploy-azure.yml`](../.github/workflows/deploy-azure.yml) (запуск вручну), процес описано в цьому документі. |

## Використання ШІ
- **Інструмент:** Claude Code
- **Застосування:** підготовка покрокового розгортання в Azure (команди `az`, налаштування CORS і домену) та написання цього документа за фактичним станом ресурсів.
- **Верифікація:**
  - команди виконано вручну в Azure Cloud Shell 01.11.2026, результати звірено з виводом `az`;
  - адреси, CORS і маршрути SPA перевірено HTTP-запитами до розгорнутих сервісів;
  - роботу застосунку (реєстрація, дошка, картка, запрошення ментора через Mailtrap) перевірено вручну в браузері;
  - після переходу на pay-as-you-go 07.12.2026 `/health`, вхід через API і головну сторінку перевірено HTTP-запитами;
  - workflow `deploy-azure.yml`: YAML розібрано локально, shell-кроки перевірено через `bash -n`, крок розгортання прогнано локально з підставними `docker` і `az`; робочий запуск 07.12.2026 на коміті `4a0703e` завершився успішно: після нього `/openapi.json` віддає версію `0.1.8`, а `Last-Modified` головної сторінки збігається з часом запуску. Додані пізніше кроки образу резервного копіювання перевірено лише локально;
  - розділ «Резервні копії»: цикл «копія → відновлення» пройдено локально скриптом `deploy/backup/test-roundtrip.sh` (рядок `BACKUP_ROUNDTRIP_OK`). Завдання Container Apps створено командами з цього розділу 08.12.2026; перший запуск проти керованого PostgreSQL завантажив зашифрований об'єкт у Cloudflare R2 (перевірено в панелі R2). Навчальне відновлення цієї копії в локальний PostgreSQL 17 виконано 08.12.2026 (`RESTORE_OK`, 6 рядків у `users`); відновлення безпосередньо в керований сервер не перевірялося.
  - оновлення 08.12.2026: ручні кроки переведено з GHCR на Azure Container Registry, стан моніторингу узгоджено з розділом FR-026. Наявність Grafana й `/metrics` перевірено HTTP-запитами 08.12.2026; команди `az acr login`, `az containerapp update --container-name` і створення `mb-api` з тимчасовим образом у цій редакції не виконувалися; кількість реплік і ресурси ревізії взято з `monitoring/azure/mb-api.jq`, а не з виводу `az`;
  - увімкнення й вимкнення моніторингу (08.12.2026): `mb-api.jq` і `mb-api-off.jq` застосовано `jq 1.7.1` до підставної конфігурації — увімкнення дає чотири контейнери на 1 vCPU / 2 GiB, вимкнення повертає шаблон до одного контейнера на порту 8000 з `minReplicas = 0`; образ Grafana запущено локально з лімітами 0.25 CPU / 512 MB: готовий за 15 с, 107 MB пам'яті, обидва дашборди завантажено, анонімний запит відхилено (401). В Azure ці патчі в цій редакції не застосовувалися.
