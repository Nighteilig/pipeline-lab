# ДЗ 3. CI/CD и реестр контейнеров

## Lesson 1

Flask отдаёт версию сборки на `/` и состояние сервиса на `/health`. В CI выполняются Ruff и три теста pytest. Затем Buildx собирает образ, Trivy проверяет его, а CI публикует его в GHCR и запускает smoke-тест по digest.

Публичный репозиторий создали пустым, без README. Первый пуш загрузил файлы коммита `0c46abd` и запустил CI.

[Дерево после первого пуша](evidence/lab3-first-push.png) · [Первый прогон](https://github.com/Nighteilig/pipeline-lab/actions/runs/50680103239) · [Три теста](evidence/lab3-three-tests.png) · [Падение Trivy](evidence/lab3-trivy-red.png) · [Успешный CI](evidence/lab3-main-green.png)

Локальная проверка исходного образа `python:3.8-slim` нашла 9 замечаний уровня `CRITICAL` и завершилась с кодом `1`. В GitHub Actions отдельно проверены `CRITICAL,HIGH`. CVE — идентификатор опубликованной уязвимости. Уровень `CRITICAL` означает более высокую серьёзность, чем `MEDIUM`. Код `1` останавливает публикацию образа при найденном исправляемом риске.

GitHub Actions публикует образ в GHCR с `GITHUB_TOKEN` и `packages: write`. Для `main` проверены теги `latest` и `sha-<хэш>`. Пакет публичный. `docker pull ghcr.io/nighteilig/pipeline-lab:0.1.0` успешно выполнен с чистой конфигурацией Docker. JFrog скачивает образ анонимно через `docker-ghcr`, а клиенты используют виртуальный `docker`.

Compose запустил образ `localhost:18081/docker/nighteilig/pipeline-lab:latest`. JFrog слушает `18081`, приложение — `8080`.

```text
$ curl localhost:8080/health
{"status":"ok"}
$ curl localhost:8080/
{"service":"demo-app","version":"60384c94b1b437516ac001a8feea71f382c0474b"}
$ docker compose ps
pipeline-lab-app-1  localhost:18081/docker/nighteilig/pipeline-lab:latest  Up 1 second  127.0.0.1:8080->8000/tcp
```

[Теги GHCR](evidence/lab3-ghcr-tags.png) · [Репозитории JFrog](evidence/lab3-jcr-repositories.png) · [Кэш GHCR](evidence/lab3-jcr-cache.png)

## Lesson 2

### 1. Кэширование

В [CI](.github/workflows/ci.yml) `setup-python` использует `cache: pip` и `cache-dependency-path: app/requirements-dev.txt`. Для Buildx заданы `cache-from: type=gha` и `cache-to: type=gha,mode=max`.

В контрольном прогоне без чтения кэша слоёв сборка заняла 7 с при времени джобы 37 с. При пуше с кэшем сборка заняла 5 с, джоба — 41 с. Buildx повторно использовал слои, а полная джоба включала сканирование и публикацию, время которых менялось между прогонами. Отдельный `docker push` публикует уже проверенный образ.

[Без кэша слоёв](evidence/lab3-cache-off.png) · [С кэшем](evidence/lab3-cache-on.png)

### 2. Версия из git-тега

`docker/metadata-action` добавляет тег `sha-<полный хэш>`. Для `v*` добавляется SemVer через `type=semver,pattern={{version}}`. Тег `latest` выставляется только при сборке `main`. Из `v0.1.0` получается `APP_VERSION=0.1.0`.

После запуска образа `localhost:18081/docker/nighteilig/pipeline-lab:0.1.0` через Compose запрос к `/` вернул `{"service":"demo-app","version":"0.1.0"}`.

[Теги пакета](evidence/lab3-ghcr-tags.png) · [Прогон v0.1.0](https://github.com/Nighteilig/pipeline-lab/actions/runs/50681135636)

### 3. HIGH и CRITICAL

Без `ignore-unfixed` в контрольном прогоне найдено 51 замечание уровня HIGH. Многие относятся к пакетам Debian, для которых на момент сканирования нет исправленной версии в используемом дистрибутиве.

После фильтрации в исходном образе остались, например, CVE-2026-114613 (`msgpack`, исправление в `1.2.3`) и CVE-2025-47273 (`setuptools`, исправление в `78.1.1`). Уязвимые зависимости входили в состав `pip`. В [Dockerfile](app/Dockerfile) `pip` удаляется после установки зависимостей. [`.trivyignore`](.trivyignore) подключён и не содержит исключений.

### 4. Исправление пайплайна

1. `did not find expected key` — выровняли отступ `ruff check` с остальными шагами.
2. `repository name must be lowercase` — привели логин владельца к нижнему регистру и использовали имя образа `pipeline-lab`.
3. `403 Forbidden` при отправке образа — добавили `docker/login-action` с `GITHUB_TOKEN` и `packages: write` перед публикацией.

[Ошибка YAML](https://github.com/Nighteilig/pipeline-lab/actions/runs/50851939266) · [Имя образа](https://github.com/Nighteilig/pipeline-lab/actions/runs/50851998298) · [Отказ GHCR](https://github.com/Nighteilig/pipeline-lab/actions/runs/50852065965) · [Успешный прогон исправленного шаблона](https://github.com/Nighteilig/pipeline-lab/actions/runs/50852115438)

[Итоговый CI в main](evidence/lab3-main-green.png) · [Список workflow](evidence/lab3-workflows.png)

### 5. Smoke-тест

CI скачивает образ по digest со стадии публикации, запускает контейнер и повторяет запрос к `/health`, пока сервис стартует. После проверки `status=ok` он сверяет версию из `/` с ожидаемой. В контрольном прогоне `/health` возвращал HTTP 500, и smoke-тест завершился ошибкой.

[Красный smoke](evidence/lab3-smoke-red.png) · [Зелёный smoke](evidence/lab3-smoke-green.png)

### 6. Продвижение образа

```bash
docker pull localhost:18081/docker/nighteilig/pipeline-lab:1.0.0
docker tag localhost:18081/docker/nighteilig/pipeline-lab:1.0.0 localhost:18081/docker-staging-local/pipeline-lab:1.0.0
docker push localhost:18081/docker-staging-local/pipeline-lab:1.0.0
jf rt docker-promote pipeline-lab docker-staging-local docker-release-local --source-tag=1.0.0 --copy
```

Команда принимает имя образа, исходный и целевой репозитории. `--source-tag` выбирает версию, `--copy` сохраняет её в staging. В release попадает образ, который уже прошёл проверку в staging.

```text
19:17:59 [Info] Promoted image pipeline-lab to: docker-release-local repository.
19:18:11 [Info] Promoted image pipeline-lab to: docker-release-local repository.
docker-staging-local 1.0.0, 1.0.1
docker-release-local 1.0.0, 1.0.1
```

[Теги в release](evidence/lab3-jcr-release.png) · [Compose для release](docker-compose.deploy.yml)

### 7. Откат

```bash
APP_TAG=1.0.1 docker compose -f docker-compose.deploy.yml up -d --pull always --no-build
curl localhost:8080/
# {"service":"demo-app","version":"1.0.1"}
APP_TAG=1.0.0 docker compose -f docker-compose.deploy.yml up -d --pull always --no-build
curl localhost:8080/
# {"service":"demo-app","version":"1.0.0"}
```

Локальное развёртывание `1.0.1` заняло 5,94 с, откат — 5,97 с. Docker-джоба выпуска `v1.0.1` отдельно заняла 50 с. При пересборке на сервере время отката зависело бы от сборки и доступности зависимостей. Тег `latest` меняется, а SemVer однозначно задаёт сохранённую версию. Digest даёт точную ссылку на содержимое образа.

[До отката](evidence/lab3-deploy-1-0-1.png) · [После отката](evidence/lab3-rollback.png)

### 8. Полный цикл

`v1.0.0` и `v1.0.1` прошли CI и попали через кэш и staging в release. После отката проверены состояние приложения, версия и время переключения.

```text
{"status":"ok"}
{"service":"demo-app","version":"1.0.0"}
pipeline-lab-app-1  localhost:18081/docker-release-local/pipeline-lab:1.0.0  Up 1 second  127.0.0.1:8080->8000/tcp
Elapsed: 5,97 s
```

- [Итоговый workflow](evidence/lab3-workflows.png) и [настройка Trivy](evidence/lab3-trivyignore.png).
- [Зелёная ветка main](evidence/lab3-main-green.png), [v1.0.0](evidence/lab3-tag-1-0-0-green.png) и [v1.0.1](evidence/lab3-tag-1-0-1-green.png).
- [Теги в кэше](evidence/lab3-jcr-cache.png), [теги в release](evidence/lab3-jcr-release.png) и [файл развёртывания](evidence/lab3-compose-release.png).
- [Ответ `/health`](evidence/lab3-release-health.png) и [версия после отката](evidence/lab3-rollback.png).
