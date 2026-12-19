/// Чистые функции расчёта поездки с раздельным учётом пробега.
///
/// Фактический пробег (GPS или ручной ввод) используется для расходов
/// (бензин + амортизация). Платный пробег (км от системы заказчика,
/// режим «Объезд») используется для доходной части заказа.
class TripFinance {
  TripFinance._();

  /// Округление денег/километров до 2 знаков (как в моделях Order/Delivery).
  static double roundToTwo(double value) {
    return double.parse(value.toStringAsFixed(2));
  }

  /// Платный пробег до клиента: км от системы заказчика, если они заданы (> 0),
  /// иначе фактический пробег.
  static double paidDistance({
    required double actualDistance,
    double? paidDistance,
  }) {
    if (paidDistance != null && paidDistance > 0) return paidDistance;
    return actualDistance;
  }

  /// Стоимость выдачи в магазине: (receivingFee + weight * pricePerKg) * coefficient.
  static double shopIncome({
    required double weight,
    required double receivingFee,
    required double pricePerKg,
    required double coefficient,
  }) {
    return roundToTwo((receivingFee + weight * pricePerKg) * coefficient);
  }

  /// Стоимость выдачи клиенту: (deliveryFee + paidKm * pricePerKm) * coefficient.
  static double deliveryIncome({
    required double paidKm,
    required double deliveryFee,
    required double pricePerKm,
    required double coefficient,
  }) {
    return roundToTwo((deliveryFee + paidKm * pricePerKm) * coefficient);
  }

  /// Стоимость бензина на 1 км.
  static double fuelCostPerKm({
    required double fuelConsumption,
    required double fuelPrice,
  }) {
    return (fuelConsumption / 100) * fuelPrice;
  }

  /// Полная себестоимость 1 км: бензин + амортизация (ремонт).
  static double costPerKm({
    required double fuelConsumption,
    required double fuelPrice,
    required double repairCost,
  }) {
    return fuelCostPerKm(
          fuelConsumption: fuelConsumption,
          fuelPrice: fuelPrice,
        ) +
        repairCost;
  }

  /// Расходы на пробег: distance * costPerKm (по фактическому пробегу).
  static double distanceExpenses({
    required double distance,
    required double fuelConsumption,
    required double fuelPrice,
    required double repairCost,
  }) {
    return roundToTwo(
      distance *
          costPerKm(
            fuelConsumption: fuelConsumption,
            fuelPrice: fuelPrice,
            repairCost: repairCost,
          ),
    );
  }

  /// Чистая прибыль: доход − расходы.
  static double netProfit({
    required double income,
    required double expenses,
  }) {
    return roundToTwo(income - expenses);
  }
}
