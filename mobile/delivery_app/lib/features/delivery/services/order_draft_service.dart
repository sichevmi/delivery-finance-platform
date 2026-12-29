import 'dart:convert';
import 'dart:math';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:delivery_app/features/delivery/models/delivery.dart';
import 'package:delivery_app/features/delivery/models/order.dart';

/// Локальный черновик незавершённого заказа (вариант A).
///
/// Хранится в [SharedPreferences], чтобы пережить падение или перезапуск
/// приложения. Содержит всё состояние экрана маршрута, необходимое для
/// продолжения заказа с того же места.
class OrderDraft {
  /// Устаревший ключ (один черновик на устройство) — читается только для
  /// миграции в [storageKeyV2].
  static const String storageKey = 'order_draft_v1';

  /// Мульти-черновики: JSON-объект `{draftId: draftJson}`.
  static const String storageKeyV2 = 'order_drafts_v2';

  final String draftId;
  final int? shiftId;
  final String serviceName;
  final double coefficient;
  final DateTime orderStartAt;
  final DateTime savedAt;
  final int currentSegment;
  final int deliveryNumber;
  final double distanceToShop;
  final double distanceToClient;
  final double? paidDistanceNoBypass;
  final double paidDistanceInput;
  final double? weight;
  final double tip;
  final bool useBypass;
  final bool useGps;
  final double distance;
  final double gpsDistance;
  final String? shopAddress;
  final String? shopAddressForOrder;
  final bool isShopAddressManual;
  final bool showManualShopInput;
  final String? manualShopAddress;
  final DateTime? deliveryStartAt;
  final DateTime? segmentStartTime;
  final int totalPauseDurationSeconds;
  final List<Delivery> completedDeliveries;

  /// Заказ поставлен на паузу (пользователь ушёл с экрана/нажал ⏸).
  /// При «Продолжить» сегмент/пробег восстанавливаются с места паузы.
  final bool isPaused;

  /// Момент постановки на паузу (для учёта времени паузы).
  final DateTime? pauseStartTime;

  const OrderDraft({
    required this.draftId,
    this.shiftId,
    required this.serviceName,
    required this.coefficient,
    required this.orderStartAt,
    required this.savedAt,
    this.currentSegment = 0,
    this.deliveryNumber = 1,
    this.distanceToShop = 0.0,
    this.distanceToClient = 0.0,
    this.paidDistanceNoBypass,
    this.paidDistanceInput = 0.0,
    this.weight,
    this.tip = 0.0,
    this.useBypass = false,
    this.useGps = true,
    this.distance = 0.0,
    this.gpsDistance = 0.0,
    this.shopAddress,
    this.shopAddressForOrder,
    this.isShopAddressManual = false,
    this.showManualShopInput = false,
    this.manualShopAddress,
    this.deliveryStartAt,
    this.segmentStartTime,
    this.totalPauseDurationSeconds = 0,
    this.completedDeliveries = const [],
    this.isPaused = false,
    this.pauseStartTime,
  });

  /// Генерирует UUID v4-подобную строку (8-4-4-4-12) без внешнего пакета.
  ///
  /// На будущее (вариант B) [draftId] станет `client_uuid` заказа.
  static String generateDraftId() {
    final random = Random.secure();
    final bytes = List<int>.generate(16, (_) => random.nextInt(256));
    // Версия 4 и вариант RFC 4122.
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    final hex = bytes.map((b) => b.toRadixString(16).padLeft(2, '0')).join();
    return '${hex.substring(0, 8)}-${hex.substring(8, 12)}-'
        '${hex.substring(12, 16)}-${hex.substring(16, 20)}-'
        '${hex.substring(20, 32)}';
  }

  /// Восстановить черновик из серверного заказа (GET /orders).
  ///
  /// Используется для «Продолжить», когда локального черновика нет:
  /// [draftId] = clientUuid заказа (тот же ключ upsert'а), завершённые
  /// доставки переносятся в [completedDeliveries], GPS-пробег обнуляется.
  /// После завершённых доставок маршрут продолжается с сегмента «К клиенту»
  /// (2), нумерация — со следующей доставки.
  factory OrderDraft.fromServerOrder(Order order) {
    final completed = order.deliveries
        .where((d) => d.status == 'completed')
        .toList()
      ..sort((a, b) => a.number.compareTo(b.number));
    final nextDeliveryNumber =
        completed.isEmpty ? 1 : completed.last.number + 1;
    return OrderDraft(
      draftId: order.clientUuid ?? generateDraftId(),
      shiftId: order.shiftId,
      serviceName: order.serviceName,
      coefficient: order.coefficient,
      orderStartAt: order.startAt ?? DateTime.now(),
      savedAt: DateTime.now(),
      currentSegment: _inferSegment(order),
      deliveryNumber: nextDeliveryNumber,
      distanceToShop: 0.0,
      distanceToClient: 0.0,
      gpsDistance: 0.0,
      shopAddress: order.shopAddress,
      shopAddressForOrder: order.shopAddress,
      completedDeliveries: completed,
    );
  }

  /// Сегмент маршрута для заказа без локального черновика.
  ///
  /// Есть завершённые доставки → «К клиенту» (2). Иначе смотрим текущую
  /// доставку с сервера: введён вес → 2, пройден путь до магазина → 1,
  /// иначе «В магазин» (0).
  static int _inferSegment(Order order) {
    final hasCompleted = order.deliveries.any((d) => d.status == 'completed');
    if (hasCompleted) return 2;
    final current = order.deliveries
        .where((d) => d.status != 'cancelled')
        .toList()
      ..sort((a, b) => a.number.compareTo(b.number));
    if (current.isEmpty) return 0;
    final last = current.last;
    if (last.weight > 0) return 2;
    if (last.distanceToShop > 0) return 1;
    return 0;
  }

  factory OrderDraft.fromJson(Map<String, dynamic> json) {
    return OrderDraft(
      draftId: (json['draftId'] ?? '').toString(),
      shiftId:
          json['shiftId'] != null ? (json['shiftId'] as num).toInt() : null,
      serviceName: (json['serviceName'] ?? '').toString(),
      coefficient: _toDouble(json['coefficient'], 1.0),
      orderStartAt: _parseDate(json['orderStartAt']) ?? DateTime.now(),
      savedAt: _parseDate(json['savedAt']) ?? DateTime.now(),
      currentSegment: _toInt(json['currentSegment'], 0),
      deliveryNumber: _toInt(json['deliveryNumber'], 1),
      distanceToShop: _toDouble(json['distanceToShop'], 0.0),
      distanceToClient: _toDouble(json['distanceToClient'], 0.0),
      paidDistanceNoBypass: _toNullableDouble(json['paidDistanceNoBypass']),
      paidDistanceInput: _toDouble(json['paidDistanceInput'], 0.0),
      weight: _toNullableDouble(json['weight']),
      tip: _toDouble(json['tip'], 0.0),
      useBypass: _toBool(json['useBypass'], false),
      useGps: _toBool(json['useGps'], true),
      distance: _toDouble(json['distance'], 0.0),
      gpsDistance: _toDouble(json['gpsDistance'], 0.0),
      shopAddress: _toNullableString(json['shopAddress']),
      shopAddressForOrder: _toNullableString(json['shopAddressForOrder']),
      isShopAddressManual: _toBool(json['isShopAddressManual'], false),
      showManualShopInput: _toBool(json['showManualShopInput'], false),
      manualShopAddress: _toNullableString(json['manualShopAddress']),
      deliveryStartAt: _parseDate(json['deliveryStartAt']),
      segmentStartTime: _parseDate(json['segmentStartTime']),
      totalPauseDurationSeconds: _toInt(json['totalPauseDurationSeconds'], 0),
      completedDeliveries: (json['completedDeliveries'] as List? ?? const [])
          .whereType<Map>()
          .map((d) => Delivery.fromJson(Map<String, dynamic>.from(d)))
          .toList(),
      isPaused: _toBool(json['isPaused'], false),
      pauseStartTime: _parseDate(json['pauseStartTime']),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'draftId': draftId,
      'shiftId': shiftId,
      'serviceName': serviceName,
      'coefficient': coefficient,
      'orderStartAt': _formatDate(orderStartAt),
      'savedAt': _formatDate(savedAt),
      'currentSegment': currentSegment,
      'deliveryNumber': deliveryNumber,
      'distanceToShop': distanceToShop,
      'distanceToClient': distanceToClient,
      'paidDistanceNoBypass': paidDistanceNoBypass,
      'paidDistanceInput': paidDistanceInput,
      'weight': weight,
      'tip': tip,
      'useBypass': useBypass,
      'useGps': useGps,
      'distance': distance,
      'gpsDistance': gpsDistance,
      'shopAddress': shopAddress,
      'shopAddressForOrder': shopAddressForOrder,
      'isShopAddressManual': isShopAddressManual,
      'showManualShopInput': showManualShopInput,
      'manualShopAddress': manualShopAddress,
      'deliveryStartAt':
          deliveryStartAt != null ? _formatDate(deliveryStartAt!) : null,
      'segmentStartTime':
          segmentStartTime != null ? _formatDate(segmentStartTime!) : null,
      'totalPauseDurationSeconds': totalPauseDurationSeconds,
      'completedDeliveries': completedDeliveries.map(_deliveryToJson).toList(),
      'isPaused': isPaused,
      'pauseStartTime':
          pauseStartTime != null ? _formatDate(pauseStartTime!) : null,
    };
  }

  /// [Delivery.toJson] пишет локальные `DateTime` без таймзоны, а
  /// [Delivery.fromJson] трактует строку без таймзоны как UTC — это сместило бы
  /// время при round-trip. Поэтому явно сохраняем UTC с суффиксом 'Z'.
  static Map<String, dynamic> _deliveryToJson(Delivery d) {
    final json = d.toJson();
    if (d.startAt != null) {
      json['startAt'] = d.startAt!.toUtc().toIso8601String();
    }
    if (d.endAt != null) {
      json['endAt'] = d.endAt!.toUtc().toIso8601String();
    }
    return json;
  }

  static String _formatDate(DateTime value) => value.toUtc().toIso8601String();

  static DateTime? _parseDate(dynamic value) {
    if (value == null) return null;
    if (value is DateTime) return value.toLocal();
    final parsed = DateTime.tryParse(value.toString());
    return parsed?.toLocal();
  }

  static double _toDouble(dynamic value, double fallback) {
    if (value is num) return value.toDouble();
    return fallback;
  }

  static double? _toNullableDouble(dynamic value) {
    if (value is num) return value.toDouble();
    return null;
  }

  static int _toInt(dynamic value, int fallback) {
    if (value is num) return value.toInt();
    return fallback;
  }

  static bool _toBool(dynamic value, bool fallback) {
    if (value is bool) return value;
    return fallback;
  }

  static String? _toNullableString(dynamic value) {
    if (value == null) return null;
    return value.toString();
  }
}

/// Сборка payload доставок для POST /orders (upsert по шагам маршрута).
///
/// Вынесена из экрана маршрута, чтобы покрывать юнит-тестами:
/// - `in_progress`/`paused`: завершённые доставки + текущая (in_progress,
///   endAt = null), если её ещё нет в списке завершённых;
/// - `completed`: только завершённые доставки;
/// - `cancelled`: завершённые + текущая доставка в статусе cancelled.
class OrderSyncPayload {
  OrderSyncPayload._();

  /// Статус доставки для API: legacy-значение 'active' трактуем как completed.
  static String deliveryStatusForApi(String status) {
    switch (status) {
      case 'in_progress':
      case 'completed':
      case 'cancelled':
        return status;
      default:
        return 'completed';
    }
  }

  /// Сериализация завершённой/сохранённой доставки для API.
  /// Время — в UTC (ISO с 'Z').
  static Map<String, dynamic> mapDelivery(Delivery d) {
    return {
      'number': d.number,
      'weight': d.weight,
      'startAt': d.startAt?.toUtc().toIso8601String(),
      'endAt': d.endAt?.toUtc().toIso8601String(),
      'distanceToShop': d.distanceToShop,
      'distanceToClient': d.distanceToClient,
      'paidDistanceNoBypass': d.paidDistanceNoBypass,
      'tip': d.tip,
      'status': deliveryStatusForApi(d.status),
    };
  }

  /// Список доставок для payload заказа в статусе [orderStatus].
  static List<Map<String, dynamic>> buildDeliveries({
    required String orderStatus,
    required List<Delivery> completedDeliveries,
    required int currentDeliveryNumber,
    double? weight,
    double distanceToShop = 0.0,
    double distanceToClient = 0.0,
    double? paidDistanceNoBypass,
    double tip = 0.0,
    DateTime? startAt,
    DateTime? endAt,
  }) {
    final result = completedDeliveries.map(mapDelivery).toList(growable: true);
    final hasCurrent =
        completedDeliveries.any((d) => d.number == currentDeliveryNumber);
    if (hasCurrent) return result;

    if (orderStatus == 'in_progress' || orderStatus == 'paused') {
      result.add({
        'number': currentDeliveryNumber,
        'weight': weight ?? 0.0,
        'startAt': startAt?.toUtc().toIso8601String(),
        'endAt': null,
        'distanceToShop': distanceToShop,
        'distanceToClient': distanceToClient,
        'paidDistanceNoBypass': paidDistanceNoBypass,
        'tip': tip,
        'status': 'in_progress',
      });
    } else if (orderStatus == 'cancelled') {
      result.add({
        'number': currentDeliveryNumber,
        'weight': weight ?? 0.0,
        'startAt': startAt?.toUtc().toIso8601String(),
        'endAt': (endAt ?? DateTime.now()).toUtc().toIso8601String(),
        'distanceToShop': distanceToShop,
        'distanceToClient': distanceToClient,
        'paidDistanceNoBypass': paidDistanceNoBypass,
        'tip': tip,
        'status': 'cancelled',
      });
    }
    return result;
  }
}

/// Сервис локального хранения черновика заказа в [SharedPreferences].
class OrderDraftService {
  static final OrderDraftService _instance = OrderDraftService._();
  factory OrderDraftService() => _instance;
  OrderDraftService._();

  Future<SharedPreferences> get _prefs async =>
      await SharedPreferences.getInstance();

  /// Сохранить (upsert) черновик по [OrderDraft.draftId].
  ///
  /// Черновиков может быть несколько (заказ на паузе + новый заказ),
  /// поэтому хранилище — JSON-объект `{draftId: draftJson}`.
  Future<void> save(OrderDraft draft) async {
    final prefs = await _prefs;
    final map = await _readAll(prefs);
    map[draft.draftId] = draft.toJson();
    await _writeAll(prefs, map);
  }

  /// Черновик конкретного заказа (по `clientUuid`/`draftId`).
  Future<OrderDraft?> loadById(String draftId) async {
    if (draftId.isEmpty) return null;
    final prefs = await _prefs;
    final map = await _readAll(prefs);
    final raw = map[draftId];
    if (raw == null) return null;
    return OrderDraft.fromJson(raw);
  }

  /// Самый свежий черновик (совместимость с прежним API).
  Future<OrderDraft?> load() async {
    final drafts = await loadAll();
    if (drafts.isEmpty) return null;
    return drafts.first;
  }

  /// Все черновики, свежие — первыми.
  Future<List<OrderDraft>> loadAll() async {
    final prefs = await _prefs;
    final map = await _readAll(prefs);
    final drafts = map.values.map(OrderDraft.fromJson).toList()
      ..sort((a, b) => b.savedAt.compareTo(a.savedAt));
    return drafts;
  }

  /// Удалить только один черновик (не трогая остальные заказы).
  Future<void> clearById(String draftId) async {
    if (draftId.isEmpty) return;
    final prefs = await _prefs;
    final map = await _readAll(prefs);
    if (map.remove(draftId) == null) return;
    await _writeAll(prefs, map);
  }

  /// Удалить все черновики.
  Future<void> clear() async {
    final prefs = await _prefs;
    await prefs.remove(OrderDraft.storageKey);
    await prefs.remove(OrderDraft.storageKeyV2);
  }

  /// Чтение карты черновиков + однократная миграция старого одиночного
  /// черновика (`order_draft_v1`) в мульти-формат.
  Future<Map<String, Map<String, dynamic>>> _readAll(
    SharedPreferences prefs,
  ) async {
    final map = <String, Map<String, dynamic>>{};

    final raw = prefs.getString(OrderDraft.storageKeyV2);
    if (raw != null && raw.isNotEmpty) {
      try {
        final decoded = jsonDecode(raw);
        if (decoded is Map) {
          decoded.forEach((key, value) {
            if (value is Map) {
              map[key.toString()] = Map<String, dynamic>.from(value);
            }
          });
        } else {
          await prefs.remove(OrderDraft.storageKeyV2);
        }
      } catch (_) {
        // Битый JSON — удаляем ключ, чтобы черновики не «залипали».
        await prefs.remove(OrderDraft.storageKeyV2);
      }
    }

    final legacy = prefs.getString(OrderDraft.storageKey);
    if (legacy != null && legacy.isNotEmpty) {
      try {
        final decoded = jsonDecode(legacy);
        if (decoded is Map) {
          final draft = OrderDraft.fromJson(Map<String, dynamic>.from(decoded));
          if (draft.draftId.isNotEmpty && !map.containsKey(draft.draftId)) {
            map[draft.draftId] = draft.toJson();
          }
        }
      } catch (_) {
        // Битый legacy-черновик просто отбрасываем.
      }
      await prefs.remove(OrderDraft.storageKey);
      await _writeAll(prefs, map);
    }

    return map;
  }

  Future<void> _writeAll(
    SharedPreferences prefs,
    Map<String, Map<String, dynamic>> map,
  ) async {
    if (map.isEmpty) {
      await prefs.remove(OrderDraft.storageKeyV2);
      return;
    }
    await prefs.setString(OrderDraft.storageKeyV2, jsonEncode(map));
  }
}

final orderDraftServiceProvider = Provider<OrderDraftService>((ref) {
  return OrderDraftService();
});

/// Максимальный возраст черновика, после которого он считается осиротевшим.
const Duration kOrderDraftMaxAge = Duration(hours: 24);

/// Решение о судьбе найденного черновика при запуске приложения.
enum OrderDraftDecision {
  /// Черновик можно продолжить: та же активная смена и он не старше 24 ч.
  resumable,

  /// Черновик осиротел: смена завершена/другая/нет, либо он старше 24 ч.
  /// Восстанавливать нельзя — иначе доход/расход/пробег попали бы в чужую
  /// смену и исказили учёт.
  orphaned,
}

/// Решает, можно ли восстановить черновик [draft] в текущей смене.
///
/// Черновик «свой», если он привязан к той же смене ([OrderDraft.shiftId]),
/// смена активна, не на паузе и не завершена, а сам черновик не старше
/// [kOrderDraftMaxAge]. Иначе — осиротевший.
OrderDraftDecision evaluateOrderDraft({
  required OrderDraft draft,
  required int? activeShiftId,
  required bool isShiftActive,
  required bool isShiftPaused,
  required bool isShiftCompleted,
  DateTime? now,
}) {
  final sameShift = draft.shiftId != null &&
      activeShiftId != null &&
      draft.shiftId == activeShiftId;
  final age = (now ?? DateTime.now()).difference(draft.orderStartAt);
  final isFresh = age <= kOrderDraftMaxAge;
  final isResumable = sameShift &&
      isShiftActive &&
      !isShiftPaused &&
      !isShiftCompleted &&
      isFresh;
  return isResumable
      ? OrderDraftDecision.resumable
      : OrderDraftDecision.orphaned;
}

/// Человекочитаемое время начала заказа для диалога черновика:
/// «сегодня в 09:20», «вчера в 21:05», «10.01.2026 09:20».
String formatDraftStartTime(DateTime startAt, {DateTime? now}) {
  final current = now ?? DateTime.now();
  final today = DateTime(current.year, current.month, current.day);
  final date = DateTime(startAt.year, startAt.month, startAt.day);
  final daysAgo = today.difference(date).inDays;
  final hh = startAt.hour.toString().padLeft(2, '0');
  final mm = startAt.minute.toString().padLeft(2, '0');
  if (daysAgo == 0) return 'сегодня в $hh:$mm';
  if (daysAgo == 1) return 'вчера в $hh:$mm';
  final dd = startAt.day.toString().padLeft(2, '0');
  final mo = startAt.month.toString().padLeft(2, '0');
  return '$dd.$mo.${startAt.year} $hh:$mm';
}
