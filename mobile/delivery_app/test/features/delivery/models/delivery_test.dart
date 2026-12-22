import 'package:delivery_app/features/delivery/models/delivery.dart';
import 'package:flutter_test/flutter_test.dart';

Delivery _delivery({double? paidDistanceToClient}) {
  return Delivery(
    id: 0,
    number: 1,
    weight: 2.0,
    timeToShop: 60,
    distanceToShop: 2.0,
    timeReceiving: 30,
    timeToClient: 180,
    distanceToClient: 5.0,
    paidDistanceToClient: paidDistanceToClient,
    timeDelivery: 30,
  );
}

void main() {
  group('Delivery.paidDistanceToClient', () {
    test('toJson передаёт paidDistanceToClient', () {
      final json = _delivery(paidDistanceToClient: 11.0).toJson();

      expect(json['distanceToClient'], 5.0);
      expect(json['paidDistanceToClient'], 11.0);
    });

    test('toJson передаёт null, если платный пробег не задан', () {
      final json = _delivery().toJson();

      expect(json.containsKey('paidDistanceToClient'), isTrue);
      expect(json['paidDistanceToClient'], isNull);
    });

    test('fromJson читает paidDistanceToClient', () {
      final delivery = Delivery.fromJson({
        'id': 1,
        'number': 2,
        'weight': 2.0,
        'timeToShop': 60,
        'distanceToShop': 2.0,
        'timeReceiving': 30,
        'timeToClient': 180,
        'distanceToClient': 5.0,
        'paidDistanceToClient': 11.0,
        'timeDelivery': 30,
      });

      expect(delivery.distanceToClient, 5.0);
      expect(delivery.paidDistanceToClient, 11.0);
    });

    test('fromJson без поля paidDistanceToClient даёт null', () {
      final delivery = Delivery.fromJson({
        'id': 1,
        'distanceToClient': 5.0,
      });

      expect(delivery.paidDistanceToClient, isNull);
    });
  });
  group('Delivery.startAt/endAt', () {
    test('fromJson читает startAt/endAt (naive UTC)', () {
      final delivery = Delivery.fromJson({
        'id': 1,
        'startAt': '2026-01-10T09:20:00',
        'endAt': '2026-01-10T09:50:00',
      });

      expect(delivery.startAt, isNotNull);
      expect(delivery.endAt, isNotNull);
      expect(delivery.startAt!.toUtc(), DateTime.utc(2026, 1, 10, 9, 20));
      expect(delivery.endAt!.toUtc(), DateTime.utc(2026, 1, 10, 9, 50));
    });

    test('toJson передаёт startAt/endAt в ISO', () {
      final json = _delivery()
          .copyWith(
            startAt: DateTime.utc(2026, 1, 10, 9, 20),
            endAt: DateTime.utc(2026, 1, 10, 9, 50),
          )
          .toJson();

      expect(
          json['startAt'], DateTime.utc(2026, 1, 10, 9, 20).toIso8601String());
      expect(json['endAt'], DateTime.utc(2026, 1, 10, 9, 50).toIso8601String());
    });

    test('fromJson без startAt/endAt даёт null', () {
      final delivery = Delivery.fromJson({'id': 1});

      expect(delivery.startAt, isNull);
      expect(delivery.endAt, isNull);
    });
  });
}
