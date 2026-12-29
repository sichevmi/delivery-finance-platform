import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:delivery_app/core/services/api_service.dart';
import 'package:delivery_app/features/delivery/domain/service_tariff.dart';
import 'package:delivery_app/features/delivery/providers/pricing_provider.dart';

/// Тариф сервиса для расчёта дохода заказа.
///
/// X5 → справочник X5, Магнит → справочник Магнита (оба из AppCache,
/// синхронизируются с сервера), остальные сервисы (Вайлдберриз, Яндекс,
/// Другое) → [PricingConfig.defaultConfig].
final serviceTariffProvider =
    Provider.family<ServiceTariff, String>((ref, serviceName) {
  final fallback = ref.watch(pricingProvider);
  final cache = AppCache();
  return ServiceTariff.resolve(
    serviceName: serviceName,
    fallback: fallback,
    x5: cache.x5Settings,
    magnit: cache.magnitSettings,
  );
});
