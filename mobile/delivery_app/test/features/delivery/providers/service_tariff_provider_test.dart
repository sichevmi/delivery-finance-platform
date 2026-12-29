import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:delivery_app/core/services/api_service.dart';
import 'package:delivery_app/features/delivery/models/magnit_settings.dart';
import 'package:delivery_app/features/delivery/models/x5_settings.dart';
import 'package:delivery_app/features/delivery/providers/service_tariff_provider.dart';

void main() {
  final cache = AppCache();
  late X5Settings originalX5;
  late MagnitSettings originalMagnit;

  setUp(() {
    originalX5 = cache.x5Settings;
    originalMagnit = cache.magnitSettings;
    cache.x5Settings = X5Settings(
      pickupPrice: 111.0,
      deliveryPrice: 222.0,
      perKmPrice: 33.0,
      perKgPrice: 4.0,
    );
    cache.magnitSettings = MagnitSettings(
      pickupPrice: 500.0,
      deliveryPrice: 600.0,
      perKmPrice: 70.0,
      perKgPrice: 8.0,
    );
  });

  tearDown(() {
    cache.x5Settings = originalX5;
    cache.magnitSettings = originalMagnit;
  });

  test('X5 читает справочник X5', () {
    final container = ProviderContainer();
    addTearDown(container.dispose);

    final tariff = container.read(serviceTariffProvider('Группа Х5'));

    expect(tariff.receivingFee, 111.0);
    expect(tariff.pricePerKg, 4.0);
    expect(tariff.deliveryFee, 222.0);
    expect(tariff.pricePerKm, 33.0);
  });

  test('Магнит читает справочник Магнита', () {
    final container = ProviderContainer();
    addTearDown(container.dispose);

    final tariff = container.read(serviceTariffProvider('Магнит'));

    expect(tariff.receivingFee, 500.0);
    expect(tariff.pricePerKg, 8.0);
    expect(tariff.deliveryFee, 600.0);
    expect(tariff.pricePerKm, 70.0);
  });

  test('Яндекс остаётся на PricingConfig', () {
    final container = ProviderContainer();
    addTearDown(container.dispose);

    final tariff = container.read(serviceTariffProvider('Яндекс'));

    expect(tariff.receivingFee, 75.0);
    expect(tariff.deliveryFee, 105.0);
    expect(tariff.pricePerKg, 2.0);
    expect(tariff.pricePerKm, 30.0);
  });
}
