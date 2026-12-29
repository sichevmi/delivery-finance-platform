import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:delivery_app/core/services/api_service.dart';
import 'package:delivery_app/features/delivery/domain/service_tariff.dart';
import 'package:delivery_app/features/delivery/domain/trip_finance.dart';
import 'package:delivery_app/features/delivery/models/magnit_settings.dart';
import 'package:delivery_app/features/delivery/models/pricing_config.dart';
import 'package:delivery_app/features/delivery/models/x5_settings.dart';
import 'package:delivery_app/features/delivery/providers/service_tariff_provider.dart';

void main() {
  final fallback = PricingConfig.defaultConfig();
  final x5 = X5Settings(
    pickupPrice: 250.0,
    deliveryPrice: 150.0,
    perKmPrice: 25.0,
    perKgPrice: 10.0,
  );
  final magnit = MagnitSettings(
    pickupPrice: 300.0,
    deliveryPrice: 180.0,
    perKmPrice: 27.5,
    perKgPrice: 12.0,
  );

  group('ServiceTariff.normalizeServiceName', () {
    test('узнаёт X5 в разных написаниях', () {
      expect(ServiceTariff.normalizeServiceName('Группа Х5'), 'x5');
      expect(ServiceTariff.normalizeServiceName('X5'), 'x5');
      expect(ServiceTariff.normalizeServiceName('Пятёрочка'), 'x5');
      expect(ServiceTariff.normalizeServiceName('пятерочка'), 'x5');
    });

    test('узнаёт Магнит', () {
      expect(ServiceTariff.normalizeServiceName('Магнит'), 'magnit');
      expect(ServiceTariff.normalizeServiceName('магнит у дома'), 'magnit');
    });

    test('остальные сервисы не подменяет', () {
      expect(ServiceTariff.normalizeServiceName('Вайлдберриз'), 'вайлдберриз');
      expect(ServiceTariff.normalizeServiceName('Яндекс'), 'яндекс');
      expect(ServiceTariff.normalizeServiceName('Другое'), 'другое');
    });
  });

  group('ServiceTariff.resolve', () {
    test('X5 берёт тарифы из справочника X5', () {
      final tariff = ServiceTariff.resolve(
        serviceName: 'Группа Х5',
        fallback: fallback,
        x5: x5,
        magnit: magnit,
      );

      expect(tariff.receivingFee, 250.0);
      expect(tariff.pricePerKg, 10.0);
      expect(tariff.deliveryFee, 150.0);
      expect(tariff.pricePerKm, 25.0);
    });

    test('Магнит берёт тарифы из справочника Магнита', () {
      final tariff = ServiceTariff.resolve(
        serviceName: 'Магнит',
        fallback: fallback,
        x5: x5,
        magnit: magnit,
      );

      expect(tariff.receivingFee, 300.0);
      expect(tariff.pricePerKg, 12.0);
      expect(tariff.deliveryFee, 180.0);
      expect(tariff.pricePerKm, 27.5);
    });

    test('Вайлдберриз/Яндекс/Другое остаются на PricingConfig', () {
      for (final name in ['Вайлдберриз', 'Яндекс', 'Другое']) {
        final tariff = ServiceTariff.resolve(
          serviceName: name,
          fallback: fallback,
          x5: x5,
          magnit: magnit,
        );

        expect(tariff.receivingFee, 75.0, reason: name);
        expect(tariff.deliveryFee, 105.0, reason: name);
        expect(tariff.pricePerKg, 2.0, reason: name);
        expect(tariff.pricePerKm, 30.0, reason: name);
      }
    });

    test('без справочника X5 падает на PricingConfig', () {
      final tariff = ServiceTariff.resolve(
        serviceName: 'Группа Х5',
        fallback: fallback,
      );

      expect(tariff.receivingFee, fallback.receivingFee);
      expect(tariff.pricePerKm, fallback.pricePerKm);
    });
  });

  group('Доход по справочникам', () {
    double orderIncome(ServiceTariff tariff,
        {double weight = 2.0, double paidKm = 5.0, double coefficient = 1.0}) {
      final shop = TripFinance.shopIncome(
        weight: weight,
        receivingFee: tariff.receivingFee,
        pricePerKg: tariff.pricePerKg,
        coefficient: coefficient,
      );
      final delivery = TripFinance.deliveryIncome(
        paidKm: paidKm,
        deliveryFee: tariff.deliveryFee,
        pricePerKm: tariff.pricePerKm,
        coefficient: coefficient,
      );
      return TripFinance.roundToTwo(shop + delivery);
    }

    test('X5: (250 + 2*10) + (150 + 5*25) = 545', () {
      final tariff = ServiceTariff.resolve(
        serviceName: 'Группа Х5',
        fallback: fallback,
        x5: x5,
        magnit: magnit,
      );

      expect(orderIncome(tariff), 545.0);
    });

    test('Магнит: (300 + 2*12) + (180 + 5*27.5) = 641.5', () {
      final tariff = ServiceTariff.resolve(
        serviceName: 'Магнит',
        fallback: fallback,
        x5: x5,
        magnit: magnit,
      );

      expect(orderIncome(tariff), 641.5);
    });

    test('Вайлдберриз: (75 + 2*2) + (105 + 5*30) = 334', () {
      final tariff = ServiceTariff.resolve(
        serviceName: 'Вайлдберриз',
        fallback: fallback,
        x5: x5,
        magnit: magnit,
      );

      expect(orderIncome(tariff), 334.0);
    });

    test('коэффициент применяется к обеим частям', () {
      final tariff = ServiceTariff.resolve(
        serviceName: 'Магнит',
        fallback: fallback,
        x5: x5,
        magnit: magnit,
      );

      expect(orderIncome(tariff, coefficient: 1.5), 962.25);
    });
  });

  group('serviceTariffProvider', () {
    test('читает справочники из AppCache по названию сервиса', () {
      final cache = AppCache();
      final prevX5 = cache.x5Settings;
      final prevMagnit = cache.magnitSettings;

      cache.x5Settings = x5;
      cache.magnitSettings = magnit;

      final container = ProviderContainer();
      addTearDown(() {
        container.dispose();
        cache.x5Settings = prevX5;
        cache.magnitSettings = prevMagnit;
      });

      expect(container.read(serviceTariffProvider('Группа Х5')).receivingFee,
          250.0);
      expect(container.read(serviceTariffProvider('Магнит')).receivingFee,
          300.0);
      expect(
          container.read(serviceTariffProvider('Вайлдберриз')).receivingFee,
          75.0);
    });
  });
}
