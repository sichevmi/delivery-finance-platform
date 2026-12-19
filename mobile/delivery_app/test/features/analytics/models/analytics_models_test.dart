import 'package:delivery_app/features/analytics/models/analytics_models.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('OrderDeliveryItem.paidDistanceToClient', () {
    test('fromJson читает paidDistanceToClient', () {
      final item = OrderDeliveryItem.fromJson({
        'number': 1,
        'distanceToClient': 5.0,
        'paidDistanceToClient': 11.0,
      });

      expect(item.distanceToClient, 5.0);
      expect(item.paidDistanceToClient, 11.0);
    });

    test('fromJson без поля paidDistanceToClient даёт null', () {
      final item = OrderDeliveryItem.fromJson({
        'number': 1,
        'distanceToClient': 5.0,
      });

      expect(item.paidDistanceToClient, isNull);
    });
  });
}
