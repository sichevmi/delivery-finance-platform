import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:delivery_app/logger.dart';

/// Диагностика и причина 403:
/// бэкенд использует HTTPBearer, который при ОТСУТСТВИИ заголовка
/// Authorization отвечает 403 (а не 401). Ситуация возникает после того,
/// как refresh токена не удался и оба токена были удалены, но приложение
/// продолжало слать запросы (zombie-сессия: PATCH смены каждые 30 с).
/// Теперь и 401, и 403 считаются потерей сессии: интерцептор пробует
/// refresh один раз, при неудаче — очищает токены и эмитит [onAuthLost],
/// по которому приложение уходит на экран логина и останавливает автосохранение.
class ApiClient {
  static const String baseUrl = 'http://195.19.20.178:8001/api/v1';

  static final StreamController<void> _authLostController =
      StreamController<void>.broadcast();

  /// Событие «сессия потеряна» (общее для всех экземпляров ApiClient).
  static Stream<void> get onAuthLost => _authLostController.stream;

  static void _emitAuthLost() {
    if (!_authLostController.isClosed) {
      _authLostController.add(null);
    }
  }

  final Dio _dio = Dio();
  final FlutterSecureStorage _storage = const FlutterSecureStorage();

  ApiClient() {
    _dio.options.baseUrl = baseUrl;
    _dio.options.connectTimeout = const Duration(seconds: 30);
    _dio.options.receiveTimeout = const Duration(seconds: 30);
    _dio.options.headers = {
      'Content-Type': 'application/json',
      'Accept': 'application/json',
    };
    _dio.interceptors.add(_AuthInterceptor(_storage, _emitAuthLost));
    _dio.interceptors.add(_LoggingInterceptor());
  }

  Dio get dio => _dio;

  // ===== АУТЕНТИФИКАЦИЯ =====

  Future<void> setTokens(String accessToken, String refreshToken) async {
    await _storage.write(key: 'access_token', value: accessToken);
    await _storage.write(key: 'refresh_token', value: refreshToken);
    logMessage('🔑 Токены сохранены', category: 'API');
  }

  Future<void> clearTokens() async {
    await _storage.delete(key: 'access_token');
    await _storage.delete(key: 'refresh_token');
    logMessage('🔑 Токены удалены', category: 'API');
  }

  Future<String?> getAccessToken() async {
    return await _storage.read(key: 'access_token');
  }

  Future<String?> getRefreshToken() async {
    return await _storage.read(key: 'refresh_token');
  }

  // ===== ЛОГИН =====

  Future<Map<String, dynamic>> login(String email, String password) async {
    try {
      final response = await _dio.post(
        '/auth/login',
        data: {'email': email, 'password': password},
      );
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка логина: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  Future<Map<String, dynamic>> refreshToken(String refreshToken) async {
    try {
      final response = await _dio.post(
        '/auth/refresh',
        data: {'refresh_token': refreshToken},
      );
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка обновления токена: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  Future<void> logout(String refreshToken) async {
    try {
      await _dio.post(
        '/auth/logout',
        data: {'refresh_token': refreshToken},
      );
      logMessage('🚪 Выход выполнен', category: 'API');
    } catch (e) {
      logMessage('⚠️ Ошибка выхода: $e',
          category: 'API', level: LogLevel.error);
    }
  }

  // ===== СМЕНЫ =====

  Future<Map<String, dynamic>> startShift() async {
    try {
      final response = await _dio.post('/shifts/start');
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка создания смены: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  Future<Map<String, dynamic>> pauseShift(
    int shiftId, {
    int? durationSeconds,
    required int addedWorkSeconds,
    required int addedIdleSeconds,
    required double totalIdleDistance,
  }) async {
    try {
      // Сервер принимает только клиентские поля смены (duration/idle);
      // производные от заказов totals считает сам.
      final data = {
        'durationSeconds': durationSeconds ?? 0, // <-- ВСЕГДА передаём
        'addedWorkSeconds': addedWorkSeconds,
        'addedIdleSeconds': addedIdleSeconds,
        'totalIdleDistance': totalIdleDistance,
      };

      logMessage('⏸️ [API] Приостановка смены $shiftId', category: 'API');

      final response = await _dio.post(
        '/shifts/$shiftId/pause',
        data: data,
      );
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка приостановки смены: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  Future<Map<String, dynamic>> resumeShift(int shiftId) async {
    try {
      logMessage('▶️ [API] Возобновление смены $shiftId', category: 'API');

      final response = await _dio.post(
        '/shifts/$shiftId/resume',
      );
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка возобновления смены: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  Future<Map<String, dynamic>> completeShift(
    int shiftId, {
    int? durationSeconds,
    double? totalIdleDistance,
  }) async {
    try {
      // Только клиентские поля: производные от заказов totals считает сервер.
      final data = <String, dynamic>{
        'durationSeconds': durationSeconds ?? 0, // <-- ВСЕГДА передаём
        'totalIdleDistance': totalIdleDistance ?? 0.0,
      };

      logMessage('📤 [API] Завершение смены $shiftId', category: 'API');

      final response = await _dio.post(
        '/shifts/$shiftId/complete',
        data: data,
      );
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка завершения смены: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  // ===== ОБНОВЛЕНИЕ СОСТОЯНИЯ СМЕНЫ =====
  Future<Map<String, dynamic>> updateShiftState(
    int shiftId, {
    int? durationSeconds,
    double? totalIdleDistance,
  }) async {
    try {
      // Только клиентские поля: производные от заказов totals считает сервер.
      final data = <String, dynamic>{};
      if (durationSeconds != null) data['durationSeconds'] = durationSeconds;
      if (totalIdleDistance != null)
        data['totalIdleDistance'] = totalIdleDistance;

      logMessage('🔄 [API] Обновление состояния смены $shiftId',
          category: 'API');

      final response = await _dio.patch(
        '/shifts/$shiftId/state',
        data: data,
      );
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка обновления состояния смены: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  // ===== ЗАКАЗЫ =====

  Future<Map<String, dynamic>> createOrder(Map<String, dynamic> data) async {
    try {
      final requestData = <String, dynamic>{
        'serviceName': data['serviceName'],
        'coefficient': data['coefficient'],
        'deliveryNumber': data['deliveryNumber'],
        'totalDistance': data['totalDistance'],
        'totalIncome': data['totalIncome'],
        'totalExpenses': data['totalExpenses'],
        'netProfit': data['netProfit'],
        'startAt': data['startAt'],
        'endAt': data['endAt'],
        'shopAddress': data['shopAddress'] ?? '',
        'deliveries': data['deliveries'] ?? [],
      };
      // clientUuid — идемпотентный ключ upsert'а (draftId черновика).
      if (data['clientUuid'] != null) {
        requestData['clientUuid'] = data['clientUuid'];
      }
      if (data['status'] != null) {
        requestData['status'] = data['status'];
      }

      logMessage('📤 [API] Создание заказа (status=${data['status']})',
          category: 'API');

      final response = await _dio.post(
        '/orders',
        data: requestData,
      );
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка создания заказа: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  Future<Map<String, dynamic>> getOrders({
    String? status,
    int limit = 50,
    int offset = 0,
  }) async {
    try {
      final query = <String, dynamic>{
        'limit': limit,
        'offset': offset,
      };
      if (status != null && status.isNotEmpty) {
        query['status'] = status;
      }
      final response = await _dio.get(
        '/orders',
        queryParameters: query,
      );
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка getOrders: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  Future<Map<String, dynamic>> updateOrderStatus(
    int orderId,
    String status,
  ) async {
    try {
      logMessage('🔄 [API] Смена статуса заказа $orderId -> $status',
          category: 'API');
      final response = await _dio.patch(
        '/orders/$orderId',
        data: {'status': status},
      );
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка смены статуса заказа: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  Future<Map<String, dynamic>> completeOrder(int orderId) async {
    try {
      final response = await _dio.post('/orders/$orderId/complete');
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка завершения заказа: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  // ===== ЗАГРУЗКА ДАННЫХ =====

  Future<Map<String, dynamic>> getTodayData() async {
    try {
      // «Сегодня» — локальный день устройства; сервер считает границы в UTC.
      final offsetMinutes = DateTime.now().timeZoneOffset.inMinutes;
      final response = await _dio.get(
        '/sync/today',
        queryParameters: {'utcOffsetMinutes': offsetMinutes},
      );
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка getTodayData: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  // ===== СПРАВОЧНИКИ =====

  Future<Map<String, dynamic>> getDirectories() async {
    try {
      final response = await _dio.get('/directories');
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка getDirectories: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  Future<Map<String, dynamic>> updateSettings(
      Map<String, dynamic> settings) async {
    try {
      final response = await _dio.post('/directories/settings', data: settings);
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка updateSettings: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  Future<Map<String, dynamic>> updatePricing(
      Map<String, dynamic> pricing) async {
    try {
      final response = await _dio.post('/directories/pricing', data: pricing);
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка updatePricing: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  Future<Map<String, dynamic>> updateX5Settings(
      Map<String, dynamic> x5Settings) async {
    try {
      final response = await _dio.post('/directories/x5', data: x5Settings);
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка updateX5Settings: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }

  Future<Map<String, dynamic>> updateMagnitSettings(
      Map<String, dynamic> magnitSettings) async {
    try {
      final response =
          await _dio.post('/directories/magnit', data: magnitSettings);
      return response.data;
    } catch (e) {
      logMessage('⚠️ Ошибка updateMagnitSettings: $e',
          category: 'API', level: LogLevel.error);
      rethrow;
    }
  }
}

// ===== ИНТЕРСЕПТОРЫ =====

class _AuthInterceptor extends Interceptor {
  final FlutterSecureStorage _storage;
  final void Function() _onAuthLost;

  /// Метка в extra, что запрос уже повторяли после refresh (без зацикливания).
  static const String _retriedKey = 'auth_retried';

  _AuthInterceptor(this._storage, this._onAuthLost);

  @override
  void onRequest(
      RequestOptions options, RequestInterceptorHandler handler) async {
    final token = await _storage.read(key: 'access_token');
    if (token != null && token.isNotEmpty) {
      options.headers['Authorization'] = 'Bearer $token';
    }
    handler.next(options);
  }

  @override
  void onError(DioException err, ErrorInterceptorHandler handler) async {
    final status = err.response?.statusCode;
    // 401 — токен истёк/невалиден; 403 — запрос ушёл без заголовка
    // Authorization (HTTPBearer на бэкенде отвечает 403 при его отсутствии).
    final isAuthError = status == 401 || status == 403;
    if (!isAuthError) {
      handler.next(err);
      return;
    }

    // Повтор уже был (или сессию восстанавливали для этого запроса) —
    // сессия потеряна, дальше без циклов.
    if (err.requestOptions.extra[_retriedKey] == true) {
      _onAuthLost();
      handler.next(err);
      return;
    }

    final refreshToken = await _storage.read(key: 'refresh_token');
    if (refreshToken == null || refreshToken.isEmpty) {
      _onAuthLost();
      handler.next(err);
      return;
    }

    try {
      logMessage('🔄 Обновление токена...', category: 'API');
      final response = await Dio().post(
        '${ApiClient.baseUrl}/auth/refresh',
        data: {'refresh_token': refreshToken},
        options: Options(headers: {'Content-Type': 'application/json'}),
      );
      final newToken = response.data['access_token'];
      if (newToken == null || newToken.isEmpty) {
        throw StateError('Пустой access_token при refresh');
      }
      await _storage.write(key: 'access_token', value: newToken);
      final retryOptions = err.requestOptions;
      retryOptions.headers['Authorization'] = 'Bearer $newToken';
      retryOptions.extra[_retriedKey] = true;
      final retryResponse = await Dio().fetch(retryOptions);
      handler.resolve(retryResponse);
      return;
    } catch (_) {
      await _storage.delete(key: 'access_token');
      await _storage.delete(key: 'refresh_token');
      _onAuthLost();
      handler.next(err);
    }
  }
}

class _LoggingInterceptor extends Interceptor {
  @override
  void onRequest(RequestOptions options, RequestInterceptorHandler handler) {
    logMessage('🌐 ${options.method} ${options.path}', category: 'API');
    if (options.data != null) {
      logMessage('📦 Data: ${options.data}',
          category: 'API', level: LogLevel.debug);
    }
    handler.next(options);
  }

  @override
  void onResponse(Response response, ResponseInterceptorHandler handler) {
    logMessage('✅ ${response.statusCode} ${response.requestOptions.path}',
        category: 'API');
    handler.next(response);
  }

  @override
  void onError(DioException err, ErrorInterceptorHandler handler) {
    logMessage(
        '❌ ${err.response?.statusCode} ${err.requestOptions.path}: ${err.message}',
        category: 'API',
        level: LogLevel.error);
    if (err.response?.data != null) {
      logMessage('📦 Error data: ${err.response?.data}',
          category: 'API', level: LogLevel.error);
    }
    handler.next(err);
  }
}
