import 'package:delivery_app/features/delivery/models/delivery.dart';
import 'package:flutter_test/flutter_test.dart';

Delivery _delivery({double? paidDistanceToClient}) {
  return Delivery(
    id: 0,
    number: 1,
    clientAddress: 'ул. Клиентская, 10',
    apartment: '42',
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
        'clientAddress': 'ул. Клиентская, 10',
        'apartment': '42',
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
}
