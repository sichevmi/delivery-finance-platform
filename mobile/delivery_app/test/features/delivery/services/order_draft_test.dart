import 'dart:convert';

import 'package:delivery_app/features/delivery/models/delivery.dart';
import 'package:delivery_app/features/delivery/models/order.dart';
import 'package:delivery_app/features/delivery/services/order_draft_service.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

OrderDraft _sampleDraft() {
  final orderStart = DateTime(2026, 1, 10, 9, 20);
  final savedAt = DateTime(2026, 1, 10, 9, 35);
  final firstStart = DateTime(2026, 1, 10, 9, 25);
  final firstEnd = DateTime(2026, 1, 10, 9, 30);
  return OrderDraft(
    draftId: '11111111-2222-4333-8444-555555555555',
    shiftId: 42,
    serviceName: 'Яндекс Еда',
    coefficient: 1.25,
    orderStartAt: orderStart,
    savedAt: savedAt,
    currentSegment: 2,
    deliveryNumber: 2,
    distanceToShop: 3.4,
    distanceToClient: 5.6,
    paidDistanceNoBypass: 11.0,
    paidDistanceInput: 11.0,
    weight: 2.5,
    tip: 100.0,
    useBypass: true,
    useGps: false,
    distance: 7.8,
    gpsDistance: 7.2,
    shopAddress: 'ул. Складская, 5',
    shopAddressForOrder: 'ул. Складская, 5',
    isShopAddressManual: true,
    showManualShopInput: false,
    manualShopAddress: null,
    deliveryStartAt: firstStart,
    segmentStartTime: firstEnd,
    totalPauseDurationSeconds: 120,
    completedDeliveries: [
      Delivery(
        id: 0,
        number: 1,
        weight: 2.0,
        distanceToShop: 2.0,
        distanceToClient: 5.0,
        paidDistanceNoBypass: 11.0,
        tip: 50.0,
        status: 'completed',
        startAt: firstStart,
        endAt: firstEnd,
      ),
      Delivery(
        id: 0,
        number: 2,
        weight: 2.5,
        distanceToShop: 2.0,
        distanceToClient: 5.6,
        tip: 50.0,
        startAt: firstStart,
        endAt: firstEnd,
      ),
    ],
  );
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  setUp(() {
    SharedPreferences.setMockInitialValues({});
  });

  group('OrderDraft.generateDraftId', () {
    test('формат 8-4-4-4-12 и версия 4', () {
      final id = OrderDraft.generateDraftId();
      final regex = RegExp(
        r'^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$',
      );
      expect(regex.hasMatch(id), isTrue, reason: 'id=$id');
    });

    test('разные вызовы дают разные id', () {
      expect(OrderDraft.generateDraftId(), isNot(OrderDraft.generateDraftId()));
    });
  });

  group('OrderDraft.toJson/fromJson', () {
    test('round-trip сохраняет все поля и доставки', () {
      final draft = _sampleDraft();
      final decoded = jsonDecode(jsonEncode(draft.toJson())) as Map;
      final restored = OrderDraft.fromJson(Map<String, dynamic>.from(decoded));

      expect(restored.draftId, draft.draftId);
      expect(restored.shiftId, draft.shiftId);
      expect(restored.serviceName, draft.serviceName);
      expect(restored.coefficient, draft.coefficient);
      expect(restored.currentSegment, draft.currentSegment);
      expect(restored.deliveryNumber, draft.deliveryNumber);
      expect(restored.distanceToShop, draft.distanceToShop);
      expect(restored.distanceToClient, draft.distanceToClient);
      expect(restored.paidDistanceNoBypass, 11.0);
      expect(restored.paidDistanceInput, 11.0);
      expect(restored.weight, 2.5);
      expect(restored.tip, 100.0);
      expect(restored.useBypass, isTrue);
      expect(restored.useGps, isFalse);
      expect(restored.distance, 7.8);
      expect(restored.gpsDistance, 7.2);
      expect(restored.shopAddress, 'ул. Складская, 5');
      expect(restored.shopAddressForOrder, 'ул. Складская, 5');
      expect(restored.isShopAddressManual, isTrue);
      expect(restored.showManualShopInput, isFalse);
      expect(restored.manualShopAddress, isNull);
      expect(restored.totalPauseDurationSeconds, 120);

      // Даты сохраняют тот же момент времени (без сдвига из-за таймзоны).
      expect(
          restored.orderStartAt.isAtSameMomentAs(draft.orderStartAt), isTrue);
      expect(restored.savedAt.isAtSameMomentAs(draft.savedAt), isTrue);
      expect(
        restored.deliveryStartAt!.isAtSameMomentAs(draft.deliveryStartAt!),
        isTrue,
      );
      expect(
        restored.segmentStartTime!.isAtSameMomentAs(draft.segmentStartTime!),
        isTrue,
      );

      // Доставки сериализуются со всеми полями.
      expect(restored.completedDeliveries, hasLength(2));
      final first = restored.completedDeliveries.first;
      expect(first.number, 1);
      expect(first.weight, 2.0);
      expect(first.distanceToShop, 2.0);
      expect(first.distanceToClient, 5.0);
      expect(first.paidDistanceNoBypass, 11.0);
      expect(first.tip, 50.0);
      expect(first.status, 'completed');
      expect(
        first.startAt!.isAtSameMomentAs(draft.completedDeliveries[0].startAt!),
        isTrue,
      );
      expect(
        first.endAt!.isAtSameMomentAs(draft.completedDeliveries[0].endAt!),
        isTrue,
      );

      final second = restored.completedDeliveries[1];
      expect(second.paidDistanceNoBypass, isNull);
      expect(second.distanceToClient, 5.6);

      // Повторная сериализация стабильна.
      expect(
        jsonEncode(restored.toJson()),
        jsonEncode(draft.toJson()),
      );
    });
  });

  group('OrderDraft.fromServerOrder', () {
    test('восстанавливает черновик из серверного заказа', () {
      final start = DateTime(2026, 1, 10, 9, 0);
      final order = Order(
        id: 5,
        clientUuid: '11111111-2222-4333-8444-555555555555',
        shiftId: 42,
        serviceName: 'Яндекс Еда',
        coefficient: 1.5,
        totalIncome: 1500.0,
        status: 'in_progress',
        startAt: start,
        shopAddress: 'ул. Складская, 5',
        deliveries: [
          Delivery(
            id: 1,
            number: 1,
            weight: 2.0,
            distanceToShop: 2.0,
            distanceToClient: 5.0,
            status: 'completed',
          ),
          Delivery(
            id: 2,
            number: 2,
            weight: 1.0,
            distanceToShop: 1.0,
            distanceToClient: 3.0,
            status: 'in_progress',
          ),
        ],
      );

      final draft = OrderDraft.fromServerOrder(order);

      expect(draft.draftId, order.clientUuid);
      expect(draft.shiftId, 42);
      expect(draft.serviceName, 'Яндекс Еда');
      expect(draft.coefficient, 1.5);
      expect(draft.orderStartAt.isAtSameMomentAs(start), isTrue);
      expect(draft.shopAddress, 'ул. Складская, 5');
      expect(draft.shopAddressForOrder, 'ул. Складская, 5');
      expect(draft.gpsDistance, 0.0);
      // Только завершённые доставки переносятся, нумерация — со следующей.
      expect(draft.completedDeliveries, hasLength(1));
      expect(draft.completedDeliveries.first.number, 1);
      expect(draft.deliveryNumber, 2);
      expect(draft.currentSegment, 2);
    });

    test('заказ без завершённых доставок — сегмент 0, доставка №1', () {
      final order = Order(
        id: 1,
        clientUuid: 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee',
        serviceName: 'Заказ',
        status: 'in_progress',
        startAt: DateTime(2026, 1, 10, 9, 0),
      );

      final draft = OrderDraft.fromServerOrder(order);

      expect(draft.currentSegment, 0);
      expect(draft.deliveryNumber, 1);
      expect(draft.completedDeliveries, isEmpty);
    });

    test('без clientUuid генерируется новый draftId', () {
      final order = Order(id: 1, serviceName: 'Заказ', status: 'in_progress');

      final draft = OrderDraft.fromServerOrder(order);

      expect(draft.draftId, isNotEmpty);
    });
  });

  group('OrderSyncPayload.buildDeliveries', () {
    final completed = [
      Delivery(
        id: 0,
        number: 1,
        weight: 2.0,
        distanceToShop: 2.0,
        distanceToClient: 5.0,
        status: 'completed',
        startAt: DateTime(2026, 1, 10, 9, 20),
        endAt: DateTime(2026, 1, 10, 9, 50),
      ),
    ];

    test('in_progress: завершённые + текущая доставка in_progress', () {
      final list = OrderSyncPayload.buildDeliveries(
        orderStatus: 'in_progress',
        completedDeliveries: completed,
        currentDeliveryNumber: 2,
        weight: 3.5,
        distanceToShop: 0.0,
        distanceToClient: 4.2,
        tip: 50.0,
        startAt: DateTime(2026, 1, 10, 10, 0),
      );

      expect(list, hasLength(2));
      expect(list[0]['number'], 1);
      expect(list[0]['status'], 'completed');
      final current = list[1];
      expect(current['number'], 2);
      expect(current['status'], 'in_progress');
      expect(current['endAt'], isNull);
      expect(current['weight'], 3.5);
      expect(current['distanceToClient'], 4.2);
      expect(current['tip'], 50.0);
      expect(current['startAt'], isNotNull);
    });

    test('paused: текущая доставка остаётся in_progress', () {
      final list = OrderSyncPayload.buildDeliveries(
        orderStatus: 'paused',
        completedDeliveries: completed,
        currentDeliveryNumber: 2,
        distanceToShop: 1.1,
      );

      expect(list, hasLength(2));
      expect(list[1]['status'], 'in_progress');
      expect(list[1]['distanceToShop'], 1.1);
      expect(list[1]['endAt'], isNull);
    });

    test('текущая доставка уже в списке завершённых — не дублируется', () {
      final list = OrderSyncPayload.buildDeliveries(
        orderStatus: 'in_progress',
        completedDeliveries: completed,
        currentDeliveryNumber: 1,
      );

      expect(list, hasLength(1));
      expect(list[0]['number'], 1);
      expect(list[0]['status'], 'completed');
    });

    test('completed: только завершённые доставки', () {
      final list = OrderSyncPayload.buildDeliveries(
        orderStatus: 'completed',
        completedDeliveries: completed,
        currentDeliveryNumber: 2,
      );

      expect(list, hasLength(1));
      expect(list[0]['number'], 1);
    });

    test('cancelled: текущая доставка помечается cancelled с endAt', () {
      final end = DateTime(2026, 1, 10, 11, 0);
      final list = OrderSyncPayload.buildDeliveries(
        orderStatus: 'cancelled',
        completedDeliveries: completed,
        currentDeliveryNumber: 2,
        distanceToShop: 1.5,
        endAt: end,
      );

      expect(list, hasLength(2));
      final current = list[1];
      expect(current['number'], 2);
      expect(current['status'], 'cancelled');
      expect(current['endAt'], end.toUtc().toIso8601String());
      expect(current['distanceToShop'], 1.5);
    });

    test('время в payload — UTC с Z (startAt/endAt доставок и заказа)', () {
      final start = DateTime(2026, 1, 10, 10, 0);
      final end = DateTime(2026, 1, 10, 11, 0);
      final list = OrderSyncPayload.buildDeliveries(
        orderStatus: 'cancelled',
        completedDeliveries: completed,
        currentDeliveryNumber: 2,
        startAt: start,
        endAt: end,
      );

      // Завершённая доставка: время уже в UTC
      expect(list[0]['startAt'], startsWith('2026-01-10T'));
      expect(list[0]['startAt'], endsWith('Z'));
      // Текущая (cancelled): переведена из локального в UTC
      expect(list[1]['startAt'], start.toUtc().toIso8601String());
      expect(list[1]['endAt'], end.toUtc().toIso8601String());
      expect(list[1]['endAt'], endsWith('Z'));
    });

    test('legacy-статус active маппится в completed', () {
      final list = OrderSyncPayload.buildDeliveries(
        orderStatus: 'completed',
        completedDeliveries: [
          Delivery(
            id: 0,
            number: 1,
            weight: 1.0,
            distanceToShop: 1.0,
            distanceToClient: 1.0,
            status: 'active',
          ),
        ],
        currentDeliveryNumber: 2,
      );

      expect(list, hasLength(1));
      expect(list[0]['status'], 'completed');
    });
  });

  group('OrderDraftService', () {
    test('save/load/clear', () async {
      final service = OrderDraftService();
      final draft = _sampleDraft();

      expect(await service.load(), isNull);

      await service.save(draft);
      final loaded = await service.load();
      expect(loaded, isNotNull);
      expect(loaded!.draftId, draft.draftId);
      expect(loaded.completedDeliveries, hasLength(2));
      expect(loaded.completedDeliveries.first.paidDistanceNoBypass, 11.0);

      await service.clear();
      expect(await service.load(), isNull);
    });

    test('битый JSON -> load() возвращает null и очищает ключ', () async {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(OrderDraft.storageKey, '{bad json');

      final loaded = await OrderDraftService().load();

      expect(loaded, isNull);
      expect(prefs.getString(OrderDraft.storageKey), isNull);
    });

    test('JSON не-объект -> load() возвращает null и очищает ключ', () async {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(OrderDraft.storageKey, '[]');

      final loaded = await OrderDraftService().load();

      expect(loaded, isNull);
      expect(prefs.getString(OrderDraft.storageKey), isNull);
    });
  });

  group('OrderDraft: пауза', () {
    test('isPaused/pauseStartTime переживают round-trip', () {
      final pausedAt = DateTime(2026, 1, 10, 9, 40);
      final draft = OrderDraft(
        draftId: '11111111-2222-4333-8444-555555555555',
        shiftId: 42,
        serviceName: 'Магнит',
        coefficient: 1.0,
        orderStartAt: DateTime(2026, 1, 10, 9, 0),
        savedAt: pausedAt,
        currentSegment: 2,
        gpsDistance: 4.4,
        distance: 4.4,
        isPaused: true,
        pauseStartTime: pausedAt,
      );

      final restored = OrderDraft.fromJson(
        Map<String, dynamic>.from(jsonDecode(jsonEncode(draft.toJson())) as Map),
      );

      expect(restored.isPaused, isTrue);
      expect(
        restored.pauseStartTime!.isAtSameMomentAs(pausedAt),
        isTrue,
      );
      // Пауза сохраняет сегмент и пробег — «Продолжить» вернёт на сегмент 2.
      expect(restored.currentSegment, 2);
      expect(restored.gpsDistance, 4.4);
    });

    test('по умолчанию заказ не на паузе', () {
      final draft = OrderDraft.fromJson(
        Map<String, dynamic>.from(
          jsonDecode(jsonEncode(_sampleDraft().toJson())) as Map,
        ),
      );

      expect(draft.isPaused, isFalse);
      expect(draft.pauseStartTime, isNull);
    });
  });

  group('OrderDraft.fromServerOrder: эвристика сегмента', () {
    Order orderWith(List<Delivery> deliveries) => Order(
          id: 1,
          clientUuid: 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee',
          serviceName: 'Магнит',
          status: 'in_progress',
          startAt: DateTime(2026, 1, 10, 9, 0),
          deliveries: deliveries,
        );

    test('вес введён -> сегмент «К клиенту» (2)', () {
      final draft = OrderDraft.fromServerOrder(
        orderWith([
          Delivery(
            id: 1,
            number: 1,
            weight: 2.5,
            distanceToShop: 3.0,
            distanceToClient: 5.0,
          ),
        ]),
      );

      expect(draft.currentSegment, 2);
    });

    test('путь до магазина пройден -> сегмент 1', () {
      final draft = OrderDraft.fromServerOrder(
        orderWith([
          Delivery(
            id: 1,
            number: 1,
            weight: 0.0,
            distanceToShop: 3.0,
            distanceToClient: 0.0,
          ),
        ]),
      );

      expect(draft.currentSegment, 1);
    });

    test('ничего не пройдено -> сегмент 0', () {
      final draft = OrderDraft.fromServerOrder(
        orderWith([
          Delivery(
            id: 1,
            number: 1,
            weight: 0.0,
            distanceToShop: 0.0,
            distanceToClient: 0.0,
          ),
        ]),
      );

      expect(draft.currentSegment, 0);
    });
  });

  group('OrderDraftService: мульти-черновики', () {
    OrderDraft draftWith(String id, {DateTime? savedAt, bool isPaused = false}) {
      return OrderDraft(
        draftId: id,
        shiftId: 42,
        serviceName: 'Магнит',
        coefficient: 1.0,
        orderStartAt: DateTime(2026, 1, 10, 9, 0),
        savedAt: savedAt ?? DateTime(2026, 1, 10, 9, 30),
        currentSegment: 2,
        gpsDistance: 4.4,
        distance: 4.4,
        isPaused: isPaused,
      );
    }

    test('второй заказ не затирает первый (loadById)', () async {
      final service = OrderDraftService();
      await service.save(draftWith('draft-1', isPaused: true));
      await service.save(draftWith('draft-2'));

      final first = await service.loadById('draft-1');
      final second = await service.loadById('draft-2');

      expect(first, isNotNull);
      expect(first!.draftId, 'draft-1');
      // Первый заказ сохранил паузу и сегмент — вернёмся на сегмент 2.
      expect(first.isPaused, isTrue);
      expect(first.currentSegment, 2);
      expect(first.gpsDistance, 4.4);

      expect(second, isNotNull);
      expect(second!.draftId, 'draft-2');
      expect(await service.loadAll(), hasLength(2));
    });

    test('повторный save обновляет тот же черновик (upsert)', () async {
      final service = OrderDraftService();
      await service.save(draftWith('draft-1'));
      await service.save(draftWith('draft-1', isPaused: true));

      final all = await service.loadAll();

      expect(all, hasLength(1));
      expect(all.first.isPaused, isTrue);
    });

    test('load() возвращает самый свежий черновик', () async {
      final service = OrderDraftService();
      await service.save(
        draftWith('draft-1', savedAt: DateTime(2026, 1, 10, 9, 30)),
      );
      await service.save(
        draftWith('draft-2', savedAt: DateTime(2026, 1, 10, 9, 45)),
      );

      final latest = await service.load();

      expect(latest!.draftId, 'draft-2');
    });

    test('clearById удаляет только свой заказ', () async {
      final service = OrderDraftService();
      await service.save(draftWith('draft-1'));
      await service.save(draftWith('draft-2'));

      await service.clearById('draft-1');

      expect(await service.loadById('draft-1'), isNull);
      expect(await service.loadById('draft-2'), isNotNull);
      expect(await service.loadAll(), hasLength(1));
    });

    test('clearById неизвестного id ничего не ломает', () async {
      final service = OrderDraftService();
      await service.save(draftWith('draft-1'));

      await service.clearById('unknown');

      expect(await service.loadAll(), hasLength(1));
    });

    test('миграция order_draft_v1 -> order_drafts_v2', () async {
      final prefs = await SharedPreferences.getInstance();
      final legacy = draftWith('legacy-1', isPaused: true);
      await prefs.setString(OrderDraft.storageKey, jsonEncode(legacy.toJson()));

      final service = OrderDraftService();
      final loaded = await service.loadById('legacy-1');

      expect(loaded, isNotNull);
      expect(loaded!.draftId, 'legacy-1');
      expect(loaded.isPaused, isTrue);
      expect(loaded.currentSegment, 2);
      // Старый ключ удаляется, данные переезжают в v2.
      expect(prefs.getString(OrderDraft.storageKey), isNull);
      expect(prefs.getString(OrderDraft.storageKeyV2), isNotNull);
    });
  });

  group('evaluateOrderDraft', () {
    final now = DateTime(2026, 1, 10, 12, 0);

    OrderDraft draft({int? shiftId = 42, DateTime? orderStartAt}) {
      return OrderDraft(
        draftId: 'draft-id',
        shiftId: shiftId,
        serviceName: 'Яндекс Еда',
        coefficient: 1.0,
        orderStartAt: orderStartAt ?? DateTime(2026, 1, 10, 9, 0),
        savedAt: now,
      );
    }

    test('та же активная смена и свежий черновик -> resumable', () {
      final decision = evaluateOrderDraft(
        draft: draft(),
        activeShiftId: 42,
        isShiftActive: true,
        isShiftPaused: false,
        isShiftCompleted: false,
        now: now,
      );
      expect(decision, OrderDraftDecision.resumable);
    });

    test('смена не активна -> orphaned', () {
      final decision = evaluateOrderDraft(
        draft: draft(),
        activeShiftId: 42,
        isShiftActive: false,
        isShiftPaused: false,
        isShiftCompleted: true,
        now: now,
      );
      expect(decision, OrderDraftDecision.orphaned);
    });

    test('другая смена -> orphaned', () {
      final decision = evaluateOrderDraft(
        draft: draft(),
        activeShiftId: 43,
        isShiftActive: true,
        isShiftPaused: false,
        isShiftCompleted: false,
        now: now,
      );
      expect(decision, OrderDraftDecision.orphaned);
    });

    test('смены нет (shiftId == null) -> orphaned', () {
      final decision = evaluateOrderDraft(
        draft: draft(),
        activeShiftId: null,
        isShiftActive: true,
        isShiftPaused: false,
        isShiftCompleted: false,
        now: now,
      );
      expect(decision, OrderDraftDecision.orphaned);
    });

    test('черновик без shiftId -> orphaned', () {
      final decision = evaluateOrderDraft(
        draft: draft(shiftId: null),
        activeShiftId: null,
        isShiftActive: true,
        isShiftPaused: false,
        isShiftCompleted: false,
        now: now,
      );
      expect(decision, OrderDraftDecision.orphaned);
    });

    test('смена на паузе -> orphaned', () {
      final decision = evaluateOrderDraft(
        draft: draft(),
        activeShiftId: 42,
        isShiftActive: true,
        isShiftPaused: true,
        isShiftCompleted: false,
        now: now,
      );
      expect(decision, OrderDraftDecision.orphaned);
    });

    test('черновик старше 24 ч -> orphaned', () {
      final decision = evaluateOrderDraft(
        draft: draft(orderStartAt: now.subtract(const Duration(hours: 25))),
        activeShiftId: 42,
        isShiftActive: true,
        isShiftPaused: false,
        isShiftCompleted: false,
        now: now,
      );
      expect(decision, OrderDraftDecision.orphaned);
    });

    test('черновик ровно 24 ч -> resumable (граница включительна)', () {
      final decision = evaluateOrderDraft(
        draft: draft(orderStartAt: now.subtract(const Duration(hours: 24))),
        activeShiftId: 42,
        isShiftActive: true,
        isShiftPaused: false,
        isShiftCompleted: false,
        now: now,
      );
      expect(decision, OrderDraftDecision.resumable);
    });
  });

  group('formatDraftStartTime', () {
    final now = DateTime(2026, 1, 10, 12, 0);

    test('сегодня', () {
      expect(
        formatDraftStartTime(DateTime(2026, 1, 10, 9, 5), now: now),
        'сегодня в 09:05',
      );
    });

    test('вчера', () {
      expect(
        formatDraftStartTime(DateTime(2026, 1, 9, 21, 30), now: now),
        'вчера в 21:30',
      );
    });

    test('раньше — дата и время', () {
      expect(
        formatDraftStartTime(DateTime(2026, 1, 8, 7, 45), now: now),
        '08.01.2026 07:45',
      );
    });
  });
}
