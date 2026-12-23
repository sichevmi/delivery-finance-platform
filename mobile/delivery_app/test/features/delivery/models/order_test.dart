import 'package:delivery_app/features/delivery/models/order.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('Order.clientUuid', () {
    test('fromJson читает clientUuid и статусы', () {
      final order = Order.fromJson({
        'id': 7,
        'clientUuid': '11111111-2222-4333-8444-555555555555',
        'shiftId': 42,
        'serviceName': 'Яндекс Еда',
        'totalIncome': 1500.0,
        'status': 'in_progress',
      });

      expect(order.id, 7);
      expect(order.clientUuid, '11111111-2222-4333-8444-555555555555');
      expect(order.shiftId, 42);
      expect(order.status, 'in_progress');
    });

    test('fromJson без clientUuid (legacy-заказ) даёт null', () {
      final order = Order.fromJson({'id': 1, 'serviceName': 'Заказ'});

      expect(order.clientUuid, isNull);
    });

    test('toJson передаёт clientUuid', () {
      final order = Order(
        id: 1,
        clientUuid: 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee',
        serviceName: 'Заказ',
      );

      expect(
          order.toJson()['clientUuid'], 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee');
    });
  });

  group('Order: единое время (UTC)', () {
    test('toJson пишет startAt/endAt в UTC с Z', () {
      final localStart = DateTime(2026, 1, 10, 12, 0);
      final localEnd = DateTime(2026, 1, 10, 13, 30);
      final json = Order(
        id: 1,
        serviceName: 'Заказ',
        startAt: localStart,
        endAt: localEnd,
      ).toJson();

      expect(json['startAt'], localStart.toUtc().toIso8601String());
      expect(json['endAt'], localEnd.toUtc().toIso8601String());
      expect((json['startAt'] as String).endsWith('Z'), isTrue);
    });

    test('round-trip toJson → fromJson не сдвигает время', () {
      final localStart = DateTime(2026, 1, 10, 12, 0);
      final localEnd = DateTime(2026, 1, 10, 13, 30);
      final order = Order(
        id: 1,
        serviceName: 'Заказ',
        startAt: localStart,
        endAt: localEnd,
      );

      final restored = Order.fromJson(order.toJson());

      expect(restored.startAt!.isAtSameMomentAs(localStart), isTrue);
      expect(restored.endAt!.isAtSameMomentAs(localEnd), isTrue);
    });

    test('fromJson: строка с offset приводится к локальному времени', () {
      final order = Order.fromJson({
        'id': 1,
        'startAt': '2026-01-10T09:00:00+00:00',
        'endAt': '2026-01-10T10:00:00+00:00',
      });

      expect(order.startAt!.isAtSameMomentAs(DateTime.utc(2026, 1, 10, 9)),
          isTrue);
      expect(
          order.endAt!.isAtSameMomentAs(DateTime.utc(2026, 1, 10, 10)), isTrue);
    });
  });
}
