import 'package:flutter/material.dart';

/// Заглушка web-проверки разрешений для платформ без `dart:html`
/// (Android/iOS/desktop). Реальная проверка не нужна — используется
/// нативный путь через `permission_handler`.
Future<bool> requestWebPermission(BuildContext context) async => false;
