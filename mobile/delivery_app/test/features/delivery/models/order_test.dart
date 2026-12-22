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
}
