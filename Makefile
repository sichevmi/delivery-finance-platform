# ==================================================
# FinFlow — управление инфраструктурой
# ==================================================

COMPOSE = docker-compose
BACKEND_CONTAINER = delivery_backend
DEV_ENV = infrastructure/.env.dev
TEST_ENV = infrastructure/.env.test

SSH_KEY = ~/.ssh/id_ed25519
TEST_HOST = root@195.19.20.178
SSH = ssh -i $(SSH_KEY) $(TEST_HOST)
SCP = scp -i $(SSH_KEY)

# Параметры деплоя
DRY_RUN ?= 0
DEPLOY_REMOTE_DIR = /var/www/delivery-finance-platform
DEPLOY_TEST_REMOTE_CMD = cd $(DEPLOY_REMOTE_DIR) && git pull origin develop && cd infrastructure && docker-compose --env-file .env.test down && docker-compose --env-file .env.test up -d && sleep 5 && docker exec $(BACKEND_CONTAINER) alembic upgrade head

# Web-бухгалтерия: статика собирается ЛОКАЛЬНО и загружается на стенд по scp.
# На стенде сборка не выполняется: 956 MiB RAM при запущенных backend/db/redis/celery
# (vite build убивается OOM-killer'ом) и почти полный корневой раздел (9.8G).
WEB_REMOTE_DIR = $(DEPLOY_REMOTE_DIR)/web
WEB_UPLOAD_ARCHIVE = web/dist.tar.gz
# Команда распаковки статики на стенде вынесена в переменную: внутри
# $(call RUN,...) запятая считается разделителем аргументов, а в chmod она есть.
WEB_REMOTE_UNPACK = cd $(WEB_REMOTE_DIR) && rm -rf dist && tar --no-same-owner -m -xzf /tmp/web-dist.tar.gz && rm -f /tmp/web-dist.tar.gz && chmod -R u=rwX,go=rX dist && ls -la dist

# Обёртка для dry-run: при DRY_RUN=1 команды только печатаются (без запуска shell)
ifeq ($(DRY_RUN),1)
define RUN
$(info [DRY_RUN] $(1))
endef
else
define RUN
$(1)
endef
endif

.PHONY: help \
        dev-up dev-down dev-logs dev-build dev-restart db-tunnel \
        migrate migrate-create db-shell \
        test test-cov \
        apk-debug apk-release apk-dev apk-test run-dev run-test \
        apk-finance-debug apk-finance-release \
        deploy build preflight \
        deploy-test test-logs test-restart test-rebuild test-upgrade-deps \
        web-deps web-build web-deploy web-nginx \
        clean clean-all init

# ------------------------------
# Справка
# ------------------------------

help:
	@echo "=============================================="
	@echo "  FinFlow Makefile"
	@echo "=============================================="
	@echo ""
	@echo "  dev-up            - Start local containers (dev)"
	@echo "  dev-down          - Stop local containers"
	@echo "  dev-logs          - Show backend logs"
	@echo "  dev-build         - Rebuild images"
	@echo "  dev-restart       - Restart backend"
	@echo "  db-tunnel         - SSH tunnel to test DB (localhost:5433 -> 195.19.20.178:5432)"
	@echo ""
	@echo "  migrate           - Apply migrations"
	@echo "  migrate-create    - Create new migration"
	@echo "  db-shell          - Open psql shell"
	@echo ""
	@echo "  test              - Run backend tests"
	@echo "  test-cov          - Run tests with coverage"
	@echo ""
	@echo "  apk-debug         - Build debug APK"
	@echo "  apk-release       - Build release APK"
	@echo "  apk-dev           - Build release APK for local backend"
	@echo "  apk-test          - Build release APK for test server"
	@echo "  run-dev           - Run app with local backend"
	@echo "  run-test          - Run app with test backend"
	@echo "  apk-finance-debug - Build finance_app (mobile accounting) debug APK"
	@echo "  apk-finance-release - Build finance_app (mobile accounting) release APK"
	@echo ""
	@echo "  build             - Build local images"
	@echo "  deploy            - Full pipeline: preflight + build + test + deploy-test"
	@echo "                      (use DRY_RUN=1 to preview steps without executing)"
	@echo ""
	@echo "  deploy-test       - Deploy to test server (finflow.ru)"
	@echo "  test-logs         - Show backend logs on test server"
	@echo "  test-restart      - Restart backend on test server"
	@echo "  test-rebuild      - Rebuild backend image on test server"
	@echo "  test-upgrade-deps - Upgrade bcrypt and passlib on test server"
	@echo ""
	@echo "  web-deps          - Install web dependencies (npm ci)"
	@echo "  web-build         - Build web accounting UI locally (web/dist)"
	@echo "  web-deploy        - Build web locally and upload dist to test server (scp)"
	@echo "  web-nginx         - Install nginx vhost for web UI on test server (port 80)"
	@echo ""
	@echo "  clean             - Clean Docker cache"
	@echo "  clean-all         - Full Docker cleanup"
	@echo ""
	@echo "  init              - Initialize project (create .env files, build images)"
	@echo ""

# ------------------------------
# Локальное окружение (dev)
# ------------------------------

dev-up:
	@echo "Starting local environment..."
	cd infrastructure && $(COMPOSE) --env-file .env.dev up -d

dev-down:
	@echo "Stopping local environment..."
	cd infrastructure && $(COMPOSE) --env-file .env.dev down

dev-logs:
	cd infrastructure && $(COMPOSE) --env-file .env.dev logs -f backend

dev-build:
	@echo "Rebuilding images..."
	cd infrastructure && $(COMPOSE) --env-file .env.dev build

dev-restart:
	@echo "Restarting backend..."
	cd infrastructure && $(COMPOSE) --env-file .env.dev restart backend

# SSH-туннель к БД тестового стенда (порты БД на стенде снаружи закрыты).
# Запускать в отдельном терминале перед dev-up/dev-restart.
# 0.0.0.0:5433 на хосте -> localhost:5438 на 195.19.20.178
# ВАЖНО: на стенде контейнер delivery_db (delivery_test) опубликован на 5438
#        (5432 на стенде занят системным postgres хоста).
# 0.0.0.0, чтобы туннель был доступен из контейнера через host.docker.internal / 172.17.0.1.
db-tunnel:
	@echo "SSH tunnel: 0.0.0.0:5433 -> 195.19.20.178:5438 (Ctrl+C to stop)..."
	ssh -i $(SSH_KEY) -L 0.0.0.0:5433:localhost:5438 $(TEST_HOST) -N

build:
	@echo "Building local images..."
	$(call RUN,cd infrastructure && $(COMPOSE) --env-file .env.dev build)

# ------------------------------
# База данных и миграции
# ------------------------------

migrate:
	@echo "Applying migrations..."
	docker exec $(BACKEND_CONTAINER) alembic upgrade head

migrate-create:
	@echo "Creating new migration..."
	@read -p "Enter migration message: " msg; \
	docker exec $(BACKEND_CONTAINER) alembic revision --autogenerate -m "$$msg"

db-shell:
	@echo "Connecting to database (psql)..."
	docker exec -it delivery_db psql -U $$(grep POSTGRES_USER $(DEV_ENV) | cut -d '=' -f2) -d $$(grep POSTGRES_DB $(DEV_ENV) | cut -d '=' -f2)

# ------------------------------
# Тесты
# ------------------------------

test:
	@echo "Running backend tests..."
	$(call RUN,docker exec $(BACKEND_CONTAINER) python -m pytest tests/)

test-cov:
	@echo "Running tests with coverage..."
	docker exec $(BACKEND_CONTAINER) pytest tests/ --cov=app --cov-report=html
	@echo "Coverage report: backend/htmlcov/index.html"

# ------------------------------
# Мобильное приложение: сборка APK
# ------------------------------

apk-debug:
	@echo "Building debug APK..."
	cd mobile/delivery_app && flutter build apk --debug
	@echo "APK: mobile/delivery_app/build/app/outputs/flutter-apk/app-debug.apk"

apk-release:
	@echo "Building release APK..."
	cd mobile/delivery_app && flutter build apk --release
	@echo "APK: mobile/delivery_app/build/app/outputs/flutter-apk/app-release.apk"

# ------------------------------
# Запуск мобильного приложения с разными окружениями
# ------------------------------

run-dev:
	@echo "🚀 Запуск приложения с локальным бэкендом (localhost:8001)..."
	cd mobile/delivery_app && flutter run -d chrome

run-test:
	@echo "🚀 Запуск приложения с тестовым бэкендом (finflow.ru)..."
	cd mobile/delivery_app && flutter run -d chrome --dart-define=API_BASE_URL="http://195.19.20.178:8001/api/v1"

apk-test:
	@echo "📱 Сборка APK для тестового стенда..."
	cd mobile/delivery_app && flutter build apk --release --dart-define=API_BASE_URL="http://195.19.20.178:8001/api/v1"
	@echo "APK готов: mobile/delivery_app/build/app/outputs/flutter-apk/app-release.apk"

apk-dev:
	@echo "📱 Сборка APK для локального бэкенда (localhost)..."
	cd mobile/delivery_app && flutter build apk --release
	@echo "APK готов: mobile/delivery_app/build/app/outputs/flutter-apk/app-release.apk"

# ------------------------------
# Мобильная бухгалтерия: finance_app (WebView-шелл над web/)
# ------------------------------
# Тот же WebView-шелл, что собирается в CI (.github/workflows/build-finance-apk.yml).
# По умолчанию APK открывает web-бухгалтерию с тестового стенда
# (WEB_URL=http://195.19.20.178/); свой адрес — через WEB_URL=... :
#   make apk-finance-release WEB_URL=http://192.168.1.10:5173/
# Флаг --android-skip-build-dependency-validation нужен, если Flutter SDK новее,
# чем AGP/Kotlin в mobile/finance_app/android/settings.gradle (как в CI).

apk-finance-debug:
	@echo "📱 Сборка finance_app (бухгалтерия) debug APK..."
	cd mobile/finance_app && flutter build apk --debug \
		--dart-define=WEB_URL="$(or $(WEB_URL),http://195.19.20.178/)" \
		--android-skip-build-dependency-validation
	@echo "APK готов: mobile/finance_app/build/app/outputs/flutter-apk/app-debug.apk"

apk-finance-release:
	@echo "📱 Сборка finance_app (бухгалтерия) release APK..."
	cd mobile/finance_app && flutter build apk --release \
		--dart-define=WEB_URL="$(or $(WEB_URL),http://195.19.20.178/)" \
		--android-skip-build-dependency-validation
	@echo "APK готов: mobile/finance_app/build/app/outputs/flutter-apk/app-release.apk"

# ------------------------------
# Тестовый стенд (finflow.ru)
# ------------------------------

preflight:
	@echo "Running preflight checks..."
	$(call RUN,test -f $(SSH_KEY))
	$(call RUN,test -f $(TEST_ENV))
	$(call RUN,docker inspect -f "{{.State.Running}}" $(BACKEND_CONTAINER) | grep -q true)

deploy:
	@echo "=== Deploy pipeline (DRY_RUN=$(DRY_RUN)) ==="
	@$(MAKE) DRY_RUN=$(DRY_RUN) preflight
	@$(MAKE) DRY_RUN=$(DRY_RUN) build
	@$(MAKE) DRY_RUN=$(DRY_RUN) test
	@$(MAKE) DRY_RUN=$(DRY_RUN) web-deploy
	@$(MAKE) DRY_RUN=$(DRY_RUN) deploy-test
	@echo "=== Deploy pipeline finished ==="

deploy-test:
	@echo "Deploying to test server (finflow.ru)..."
	$(call RUN,$(SSH) "$(DEPLOY_TEST_REMOTE_CMD)")
	@echo "Deployment finished."

test-logs:
	@echo "📋 Логи бэкенда на тестовом сервере..."
	$(SSH) 'docker logs $(BACKEND_CONTAINER) --tail=50'

test-upgrade-deps:
	@echo "⬆️ Обновление bcrypt и passlib в контейнере на тестовом сервере..."
	$(SSH) 'docker exec $(BACKEND_CONTAINER) pip install --upgrade bcrypt passlib'
	@echo "✅ Зависимости обновлены. Перезапустите бэкенд: make test-restart"

test-restart:
	@echo "🔄 Перезапуск бэкенда на тестовом сервере..."
	$(SSH) 'docker restart $(BACKEND_CONTAINER)'
	@echo "✅ Бэкенд перезапущен."

test-rebuild:
	@echo "🛠 Пересборка образа бэкенда на тестовом сервере..."
	$(SSH) 'cd /var/www/delivery-finance-platform/infrastructure && docker-compose --env-file .env.test build backend && docker-compose --env-file .env.test up -d'
	@echo "✅ Образ пересобран и контейнеры перезапущены."

# ------------------------------
# Web-бухгалтерия (React + Vite)
# ------------------------------
# Статика раздаётся системным nginx стенда (vhost accounting-test, порт 80),
# /api/ проксируется на delivery_backend (127.0.0.1:8001).
# Сборка выполняется локально (vite build), на стенд загружается только готовый
# web/dist (~1.8 MB) архивом через scp.
# ВАЖНО: перед сборкой dev-сервер (npm run dev) нужно остановить — иначе npm ci
# падает с EPERM на @esbuild/win32-x64/esbuild.exe.

# Зависимости web (нужны при первом клоне или после изменения package.json)
web-deps:
	@echo "📦 Установка зависимостей web (npm ci)..."
	cd web && npm ci --no-audit --no-fund
	@echo "✅ Готово: web/node_modules"

web-build:
	@echo "🏗 Сборка web-бухгалтерии локально..."
	cd web && npm run build
	@echo "✅ Готово: web/dist"

web-deploy:
	@echo "🚀 Сборка web локально и загрузка статики на тестовый сервер (195.19.20.178)..."
	$(call RUN,cd web && npm run build)
	$(call RUN,tar -czf $(WEB_UPLOAD_ARCHIVE) -C web dist)
	$(call RUN,$(SCP) $(WEB_UPLOAD_ARCHIVE) $(TEST_HOST):/tmp/web-dist.tar.gz)
	$(call RUN,$(SSH) "$(WEB_REMOTE_UNPACK)")
	@echo "✅ Статика загружена: $(WEB_REMOTE_DIR)/dist"

web-nginx:
	@echo "⚙️ Установка nginx-vhost для web-бухгалтерии на тестовом сервере..."
	$(call RUN,$(SCP) infrastructure/nginx/accounting-test.conf $(TEST_HOST):/etc/nginx/sites-available/accounting-test)
	$(call RUN,$(SSH) "ln -sf ../sites-available/accounting-test /etc/nginx/sites-enabled/accounting-test && nginx -t && systemctl reload nginx")
	@echo "✅ nginx перезагружен: http://195.19.20.178/"

# ------------------------------
# Очистка
# ------------------------------

clean:
	@echo "Cleaning Docker cache..."
	docker system prune -f

clean-all:
	@echo "Full Docker cleanup..."
	docker system prune -a -f && docker volume prune -f && docker network prune -f

# ------------------------------
# Инициализация
# ------------------------------

init:
	@echo "Initializing project..."
	@test -f $(DEV_ENV) || (echo "Creating $(DEV_ENV) from template..."; cp infrastructure/.env.example $(DEV_ENV))
	@test -f $(TEST_ENV) || (echo "Creating $(TEST_ENV) from template..."; cp infrastructure/.env.example $(TEST_ENV))
	@echo "Building images..."
	cd infrastructure && $(COMPOSE) --env-file .env.dev build
	@echo "Done. Please edit .env files if needed."
