import 'package:delivery_app/features/delivery/models/magnit_settings.dart';
import 'package:delivery_app/features/delivery/models/pricing_config.dart';
import 'package:delivery_app/features/delivery/models/x5_settings.dart';

/// Тарифы сервиса, по которым считается доход заказа:
/// магазин — (receivingFee + вес * pricePerKg) * коэффициент,
/// доставка — (deliveryFee + платный пробег * pricePerKm) * коэффициент.
///
/// Для X5 и Магнита значения берутся из одноимённых справочников,
/// для остальных сервисов — из [PricingConfig.defaultConfig].
class ServiceTariff {
  final double receivingFee;
  final double pricePerKg;
  final double deliveryFee;
  final double pricePerKm;

  const ServiceTariff({
    required this.receivingFee,
    required this.pricePerKg,
    required this.deliveryFee,
    required this.pricePerKm,
  });

  factory ServiceTariff.fromPricingConfig(PricingConfig config) {
    return ServiceTariff(
      receivingFee: config.receivingFee,
      pricePerKg: config.pricePerKg,
      deliveryFee: config.deliveryFee,
      pricePerKm: config.pricePerKm,
    );
  }

  factory ServiceTariff.fromX5(X5Settings settings) {
    return ServiceTariff(
      receivingFee: settings.pickupPrice,
      pricePerKg: settings.perKgPrice,
      deliveryFee: settings.deliveryPrice,
      pricePerKm: settings.perKmPrice,
    );
  }

  factory ServiceTariff.fromMagnit(MagnitSettings settings) {
    return ServiceTariff(
      receivingFee: settings.pickupPrice,
      pricePerKg: settings.perKgPrice,
      deliveryFee: settings.deliveryPrice,
      pricePerKm: settings.perKmPrice,
    );
  }

  /// Тариф по названию сервиса: X5 → справочник X5, Магнит → справочник
  /// Магнита, остальные (Вайлдберриз, Яндекс, Другое) → [fallback].
  static ServiceTariff resolve({
    required String serviceName,
    required PricingConfig fallback,
    X5Settings? x5,
    MagnitSettings? magnit,
  }) {
    final normalized = normalizeServiceName(serviceName);
    if (normalized == 'x5' && x5 != null) {
      return ServiceTariff.fromX5(x5);
    }
    if (normalized == 'magnit' && magnit != null) {
      return ServiceTariff.fromMagnit(magnit);
    }
    return ServiceTariff.fromPricingConfig(fallback);
  }

  /// 'Группа Х5' / 'X5' / 'Пятёрочка' → 'x5', 'Магнит' → 'magnit',
  /// остальное возвращается как есть в нижнем регистре.
  static String normalizeServiceName(String serviceName) {
    final lower = serviceName.toLowerCase().trim();
    if (lower.contains('x5') ||
        lower.contains('х5') ||
        lower.contains('пятёр') ||
        lower.contains('пятер')) {
      return 'x5';
    }
    if (lower.contains('магнит')) {
      return 'magnit';
    }
    return lower;
  }
}
