import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:delivery_app/core/theme/app_theme.dart';
import 'package:delivery_app/core/services/api_client.dart';
import 'package:delivery_app/features/auth/ui/screens/login_screen.dart';
import 'package:delivery_app/features/delivery/ui/screens/home_screen.dart';
import 'package:delivery_app/features/delivery/services/permission_service.dart';
import 'package:delivery_app/features/auth/providers/auth_provider.dart';
import 'package:delivery_app/features/delivery/providers/gps_provider.dart';
import 'package:delivery_app/logger.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  logMessage('✅ Flutter инициализирован', category: 'SYSTEM');

  await LoggerService().init();
  logMessage('🚀 Приложение запущено', category: 'SYSTEM');

  final container = ProviderContainer();
  logMessage('✅ Контейнер создан', category: 'SYSTEM');

  // Инициализируем GPS
  container.read(gpsInitProvider);
  logMessage('🟢 GPS инициализирован', category: 'SYSTEM');

  runApp(
    UncontrolledProviderScope(
      container: container,
      child: const DeliveryApp(),
    ),
  );
}

class DeliveryApp extends ConsumerStatefulWidget {
  const DeliveryApp({super.key});

  @override
  ConsumerState<DeliveryApp> createState() => _DeliveryAppState();
}

class _DeliveryAppState extends ConsumerState<DeliveryApp> {
  bool _isLoading = true;
  bool _isAuthenticated = false;
  bool _hasPermission = false;
  StreamSubscription<void>? _authLostSubscription;

  @override
  void initState() {
    super.initState();
    // Сессия потеряна (refresh не удался / запрос без токена) — уходим на экран
    // логина; автосохранение смены останавливает сам ShiftNotifier.
    _authLostSubscription = ApiClient.onAuthLost.listen((_) {
      logMessage('🔒 [APP] Сессия потеряна — переход на экран входа',
          category: 'SYSTEM', level: LogLevel.warning);
      if (!mounted) return;
      ref.read(authProvider.notifier).handleAuthLost();
      setState(() => _isAuthenticated = false);
    });
    _initializeApp();
  }

  @override
  void dispose() {
    _authLostSubscription?.cancel();
    super.dispose();
  }

  Future<void> _initializeApp() async {
    logMessage('🔐 DeliveryApp: инициализация...', category: 'SYSTEM');

    final hasPermission =
        await PermissionService.requestLocationPermission(context);
    logMessage('🔐 DeliveryApp: разрешение = $hasPermission',
        category: 'SYSTEM');

    if (!hasPermission) {
      setState(() {
        _hasPermission = false;
        _isLoading = false;
      });
      return;
    }

    try {
      final authNotifier = ref.read(authProvider.notifier);
      final isAuthenticated = await authNotifier.autoLogin();
      logMessage('🔐 DeliveryApp: авторизован = $isAuthenticated',
          category: 'SYSTEM');

      ref.read(gpsInitProvider);

      setState(() {
        _hasPermission = true;
        _isAuthenticated = isAuthenticated;
        _isLoading = false;
      });
    } catch (e) {
      logMessage('🔐 DeliveryApp: ошибка: $e',
          category: 'SYSTEM', level: LogLevel.error);
      setState(() {
        _hasPermission = true;
        _isAuthenticated = false;
        _isLoading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'FinFlow Delivery',
      theme: AppTheme.dark,
      debugShowCheckedModeBanner: false,
      home: _buildHome(),
    );
  }

  Widget _buildHome() {
    if (_isLoading) {
      return const Scaffold(
        backgroundColor: Color(0xFF121212),
        body: Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              CircularProgressIndicator(color: Color(0xFF6C63FF)),
              SizedBox(height: 20),
              Text('Загрузка...', style: TextStyle(color: Color(0xFF888888))),
            ],
          ),
        ),
      );
    }

    if (!_hasPermission) {
      return Scaffold(
        backgroundColor: const Color(0xFF121212),
        body: Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              const Icon(Icons.delivery_dining,
                  size: 80, color: Color(0xFF6C63FF)),
              const SizedBox(height: 20),
              const Text('FinFlow Доставка',
                  style: TextStyle(
                      fontSize: 24,
                      fontWeight: FontWeight.bold,
                      color: Colors.white)),
              const SizedBox(height: 12),
              const Text(
                'Для работы приложения требуется доступ к геолокации',
                style: TextStyle(fontSize: 14, color: Color(0xFF888888)),
                textAlign: TextAlign.center,
              ),
              const SizedBox(height: 24),
              ElevatedButton(
                onPressed: _initializeApp,
                style: ElevatedButton.styleFrom(
                  backgroundColor: const Color(0xFF6C63FF),
                  padding:
                      const EdgeInsets.symmetric(horizontal: 32, vertical: 14),
                  shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12)),
                ),
                child: const Text('Разрешить доступ',
                    style:
                        TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
              ),
            ],
          ),
        ),
      );
    }

    if (_isAuthenticated) {
      return const HomeScreen();
    } else {
      return const LoginScreen();
    }
  }
}
