import 'package:flutter_test/flutter_test.dart';
import 'package:delivery_app/features/delivery/models/magnit_settings.dart';

void main() {
  group('MagnitSettings', () {
    test('defaults возвращает 250/150/25/10', () {
      final settings = MagnitSettings.defaults();

      expect(settings.pickupPrice, 250.0);
      expect(settings.deliveryPrice, 150.0);
      expect(settings.perKmPrice, 25.0);
      expect(settings.perKgPrice, 10.0);
      expect(settings.version, 1);
    });

    test('fromJson читает поля с сервера', () {
      final settings = MagnitSettings.fromJson({
        'id': 7,
        'pickupPrice': 300.5,
        'deliveryPrice': 175.25,
        'perKmPrice': 30.0,
        'perKgPrice': 12.5,
        'version': 3,
      });

      expect(settings.id, 7);
      expect(settings.pickupPrice, 300.5);
      expect(settings.deliveryPrice, 175.25);
      expect(settings.perKmPrice, 30.0);
      expect(settings.perKgPrice, 12.5);
      expect(settings.version, 3);
    });

    test('fromJson подставляет дефолты при отсутствии полей', () {
      final settings = MagnitSettings.fromJson({});

      expect(settings.pickupPrice, 250.0);
      expect(settings.deliveryPrice, 150.0);
      expect(settings.perKmPrice, 25.0);
      expect(settings.perKgPrice, 10.0);
      expect(settings.version, 1);
    });

    test('toJson округляет до двух знаков и не содержит id/version', () {
      final settings = MagnitSettings(
        pickupPrice: 250.126,
        deliveryPrice: 150.004,
        perKmPrice: 25.999,
        perKgPrice: 10.567,
        version: 4,
      );

      final json = settings.toJson();

      expect(json, {
        'pickupPrice': 250.13,
        'deliveryPrice': 150.0,
        'perKmPrice': 26.0,
        'perKgPrice': 10.57,
      });
    });

    test('round-trip toJson → fromJson сохраняет значения', () {
      final original = MagnitSettings(
        pickupPrice: 310.0,
        deliveryPrice: 180.5,
        perKmPrice: 27.25,
        perKgPrice: 11.1,
      );

      final restored = MagnitSettings.fromJson(original.toJson());

      expect(restored.pickupPrice, original.pickupPrice);
      expect(restored.deliveryPrice, original.deliveryPrice);
      expect(restored.perKmPrice, original.perKmPrice);
      expect(restored.perKgPrice, original.perKgPrice);
    });
  });
}
