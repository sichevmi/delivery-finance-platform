import 'package:delivery_app/features/analytics/models/analytics_models.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('OrderDeliveryItem.paidDistanceNoBypass', () {
    test('fromJson читает paidDistanceNoBypass', () {
      final item = OrderDeliveryItem.fromJson({
        'number': 1,
        'distanceToClient': 5.0,
        'paidDistanceNoBypass': 11.0,
      });

      expect(item.distanceToClient, 5.0);
      expect(item.paidDistanceNoBypass, 11.0);
    });

    test('fromJson без поля paidDistanceNoBypass даёт null', () {
      final item = OrderDeliveryItem.fromJson({
        'number': 1,
        'distanceToClient': 5.0,
      });

      expect(item.paidDistanceNoBypass, isNull);
    });
  });
}
