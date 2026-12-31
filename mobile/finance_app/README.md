# FinFlow — мобильная бухгалтерия (Flutter WebView-шелл)

Тонкая нативная оболочка на Flutter, которая открывает готовую web-бухгалтерию
(`web/`, React + Vite) в системном WebView. React-код не менялся, backend не
менялся: шелл только показывает уже существующий сайт.

## Откуда берётся контент

По умолчанию — **с сервера**: тестовый стенд `http://195.19.20.178/`.
Там системный nginx раздаёт `web/dist` и проксирует `/api/` на backend
(`infrastructure/nginx/accounting-test.conf`), поэтому фронт и API живут на
одном origin: относительный `API_BASE = /api/v1` из `web/src/api/client.ts`
работает как есть, CORS не задействован, а токены в `localStorage` хранятся
в обычном (не «opaque») origin.

Адрес задаётся при сборке через `--dart-define=WEB_URL=...`:

```bash
# тестовый стенд (значение по умолчанию)
flutter build apk --debug

# локальный backend + vite dev-сервер
flutter build apk --debug --dart-define=WEB_URL=http://192.168.1.10:5173/

# прод
flutter build apk --release --dart-define=WEB_URL=https://finflow.ru/
```

### Фоллбэк: статика внутри APK (`USE_LOCAL_ASSETS`)

В коде заложен флаг `USE_LOCAL_ASSETS` (`--dart-define=USE_LOCAL_ASSETS=true`),
но по умолчанию он выключен. Чтобы им воспользоваться, нужно:

1. В `web/vite.config.ts` задать `base: "./"` — иначе Vite пишет в `index.html`
   абсолютные пути `/assets/...`, которые не разрешаются из `file://`.
2. Собрать `web/dist` с абсолютным `VITE_API_BASE_URL` (например
   `http://195.19.20.178/api/v1`): запросы пойдут с `file://`-origin,
   CORS у backend открыт (`allow_origins=["*"]`).
3. Скопировать `web/dist` в `mobile/finance_app/assets/web/`.
4. Раскомментировать блок `assets:` в `pubspec.yaml` и собрать APK с
   `--dart-define=USE_LOCAL_ASSETS=true`.

Ограничение: на `file:///android_asset/...` в Android WebView `localStorage`
ненадёжен, а там лежат access/refresh-токены — логин может не «запоминаться».
Поэтому основной режим — загрузка с сервера.

## Что делает шелл (`lib/main.dart`)

- `WebViewController` + `WebViewWidget`, `JavaScriptMode.unrestricted`.
- **Навигация «назад»**: `PopScope(canPop: false)` → если в WebView есть история,
  шаг назад (`goBack()`), иначе выход из приложения (`SystemNavigator.pop()`).
- **Внешние ссылки** (другой host/port, `mailto:`, `tel:` и т.п.) не открываются
  внутри WebView — показывается SnackBar. Внутренние переходы SPA разрешены.
- **Клавиатура**: в манифесте `android:windowSoftInputMode="adjustResize"`, плюс
  отступ по `MediaQuery.viewInsets.bottom` — страховка от edge-to-edge
  (Android 15+), иначе поля логина уезжают под клавиатуру.
- **Загрузка**: тонкий `LinearProgressIndicator` (2 px) по `onProgress`,
  `onPageFinished` его убирает.
- **Ошибка**: `onWebResourceError` для main-frame показывает экран с причиной,
  адресом и кнопками «Повторить» / «Перезагрузить страницу». Ошибки сабресурсов
  экран не ломают.
- **Куки / хранилище**: штатные средства WebView (persistent cookies + DOM
  storage включены по умолчанию) — приложение использует `localStorage`, поэтому
  сессия сохраняется между запусками.
- **Отладка**: в debug-сборке включён `WebContentsDebuggingEnabled` →
  `chrome://inspect` на устройстве/эмуляторе.

## Манифест (`android/app/src/main/AndroidManifest.xml`)

- `INTERNET`, `ACCESS_NETWORK_STATE`.
- `android:usesCleartextTraffic="true"` — стенд работает по http.
- `android:label="FinFlow Бухгалтерия"`, `adjustResize`, `hardwareAccelerated`,
  `configChanges` (поворот экрана не перезапускает WebView).

## Сборка и запуск

```bash
cd mobile/finance_app
flutter pub get
flutter analyze
flutter build apk --debug        # -> build/app/outputs/flutter-apk/app-debug.apk
flutter install                  # на подключённое устройство/эмулятор
```

Если Flutter SDK новее, чем AGP 8.7.0 / Kotlin 2.0.20 в
`android/settings.gradle`, сборка печатает предупреждения валидации
зависимостей — их можно отключить тем же флагом, что и в CI для delivery_app:

```bash
flutter build apk --debug --android-skip-build-dependency-validation
```

Проверено локально: `flutter build apk --debug --no-pub
--android-skip-build-dependency-validation` → `BUILD_EXIT=0`,
`build/app/outputs/flutter-apk/app-debug.apk` (debug ~140 MB, package
`ru.finflow.finance_app`, minSdk 24, targetSdk 36, `usesCleartextTraffic=true`,
`windowSoftInputMode=adjustResize`).

Проверить логин: открыть APK на устройстве → экран входа FinFlow →
зарегистрироваться/войти → должен открыться дашборд бухгалтерии.

## Сборка в GitHub Actions

Workflow: `.github/workflows/build-finance-apk.yml`, job `build-finance`
([страница workflow](https://github.com/sichevmi/delivery-finance-platform/actions/workflows/build-finance-apk.yml)).
Он отдельный от `build-apk.yml`, который собирает delivery_app.

Проверено: [run #1](https://github.com/sichevmi/delivery-finance-platform/actions/runs/52930505284)
— `success`, job целиком 5 мин 30 с (из них шаг `Build APK` ~3.5 мин),
артефакт `finance-app-debug` — zip ~69 МБ, внутри `app-debug.apk` (~140 МБ).

### Способы запуска

1. **Автоматически (push).** Любой push в `develop` или `main`, меняющий
   `mobile/finance_app/**` или сам файл workflow:

   ```bash
   git add mobile/finance_app/README.md
   git commit -m "docs(finance_app): ..."
   git push origin develop        # → сборка стартует сама
   ```

   Правки только в `web/**` сборку APK не запускают: APK — это WebView-шелл,
   контент он тянет с сервера, пересобирать его под изменения фронта не нужно.

2. **Вручную из UI.** Actions → *Build finance_app APK* → **Run workflow**:
   - Branch: `develop`;
   - `web_url` — адрес web-бухгалтерии (по умолчанию
     `http://195.19.20.178/`), подставляется как `--dart-define=WEB_URL=...`;
   - `build_type` — `debug` (по умолчанию) или `release`
     (release подписывается debug-ключом из `android/app/build.gradle`).

   ⚠️ **Run workflow доступен только у workflow из default-ветки.** Сейчас
   default = `main`, а `main` — стартовый коммит без `.github/` (вся разработка
   в `develop`), поэтому `workflow_dispatch` не сработает («No workflow found»).
   Лечится одним из двух:
   - **Settings → Branches → Default branch → `develop`** (рекомендуется: тогда
     ещё и `cleanup-artifacts.yml` с cron начнёт работать — расписания GitHub
     берёт только из default-ветки), либо
   - перенести `.github/workflows/*` в `main`.

3. **Вручную из CLI** (когда workflow уже в default-ветке):

   ```bash
   gh workflow run build-finance-apk.yml --ref develop \
     -f build_type=release -f web_url=http://195.19.20.178/
   gh run list --workflow=build-finance-apk.yml --limit 3   # найти run id
   gh run watch <run-id>                                    # ждать завершения
   gh run download <run-id> -n finance-app-release -D apk   # скачать артефакт
   ```

   Через REST то же самое:
   `POST /repos/sichevmi/delivery-finance-platform/actions/workflows/build-finance-apk.yml/dispatches`
   с телом `{"ref":"develop","inputs":{"build_type":"release"}}`.

### Как забрать APK и поставить на телефон

- Открыть запуск в Actions → блок **Artifacts** внизу страницы →
  `finance-app-debug` (или `finance-app-release`) → скачается zip → распаковать
  → внутри `app-debug.apk` (или `app-release.apk`).
- Установка: `adb install -r app-debug.apk` либо скинуть файл на телефон и
  «Установить из файла» (Android спросит разрешение на установку из неизвестных
  источников).
- Артефакт хранится 7 дней (`retention-days: 7`, согласовано с
  `cleanup-artifacts.yml`, который чистит артефакты старше 7 дней). Позже —
  только пересобрать.

### Что делает job

Шаги: checkout → JDK 17 (temurin) → Flutter 3.44.8 (stable, с кэшем SDK/pub) →
кэш Gradle (`actions/cache@v4` на `~/.gradle/caches` и `~/.gradle/wrapper`) →
`flutter pub get` → `flutter analyze` → `flutter build apk --<build_type>
--dart-define=WEB_URL=... --android-skip-build-dependency-validation` →
upload-artifact (`if-no-files-found: error`) → job summary (коммит, WEB_URL,
тип сборки, размер APK — печатается на странице запуска).

- **Concurrency:** повторный запуск на той же ветке отменяет предыдущий
  (`build-finance-apk-<ref>`, `cancel-in-progress: true`).
- `pubspec.lock` закоммичен (force-add, как в delivery_app) — версии
  плагинов в CI совпадают с локальными, и корректно работает кэш pub.
- **Локально то же самое:** `make apk-finance-debug` / `make apk-finance-release`
  (свой адрес стенда — `WEB_URL=...`), см. корневой `Makefile`.

### Если сборка упала

- Шаг `Analyze` — смотреть вывод `flutter analyze` в логе шага (CI падает и на
  warning'ах линтера).
- Шаг `Build APK` — чаще всего сеть/`pub` (достаточно повторить run) либо
  несовместимость AGP/Kotlin с Flutter SDK (флаг
  `--android-skip-build-dependency-validation` уже стоит).
- Шаги `Post Cache Gradle` / `Post Setup Flutter` — таймауты кэша, на APK не
  влияют: артефакт к этому моменту уже загружен.

Локально debug-сборка весит ~140 МБ; release из workflow_dispatch — заметно
меньше, но без отладки WebView через `chrome://inspect`.

## Известные ограничения WebView-подхода

- Нет работы без сети (стенд недоступен → экран ошибки с «Повторить»).
- Нет нативных пуш-уведомлений (только то, что умеет web-приложение).
- При долгом бездействии и «сне» Android вкладка WebView может перезагрузиться —
  сессия восстанавливается из `localStorage` (refresh-токен), но экран откроется
  заново.
- Графики (`recharts`) — это SVG в DOM, в WebView работают штатно; гибрид на
  Flutter-виджетах для них не требуется. Гибрид имеет смысл обсуждать под
  офлайн-режим, сканирование QR/чеков, файловые выгрузки и нативные уведомления.
