// Точка входа для сборки APK из CI
// (.github/workflows/build-apk.yml: -t lib/apps/delivery/main_delivery.dart).
//
// Делегирует в основную точку входа `lib/main.dart`, чтобы инициализация
// (логгер, разрешения геолокации, GPS, контейнер провайдеров) была одинаковой
// для всех способов запуска приложения.
import 'package:delivery_app/main.dart' as app;

void main() => app.main();
