/// Чистые функции накопления показателей смены при GPS-обновлениях.
///
/// Вынесены из `ShiftNotifier`, чтобы накопление холостого пробега и
/// расходов можно было покрыть юнит-тестами без провайдеров и сети.
class ShiftTotals {
  ShiftTotals._();

  /// Округление денег/километров до 2 знаков (как в моделях и при
  /// синхронизации с сервером).
  static double roundToTwo(double value) {
    return double.parse(value.toStringAsFixed(2));
  }

  /// Начисляет холостой пробег: возвращает новые суммарные показатели смены.
  ///
  /// Пробег и расходы копятся без округления на каждом GPS-тике: шаги
  /// бывают меньше 0.01 км, и раннее округление съедает накопление
  /// (счётчик остаётся 0.0). Округление до 2 знаков выполняется только
  /// при синхронизации с сервером ([roundToTwo]) и при отображении.
  static ShiftTotalsUpdate addIdleDistance({
    required double totalIdleDistance,
    required double totalExpenses,
    required double totalIncome,
    required double distanceKm,
    required double costPerKm,
  }) {
    final newTotalIdleDistance = totalIdleDistance + distanceKm;
    final newTotalExpenses = totalExpenses + distanceKm * costPerKm;
    final newNetProfit = totalIncome - newTotalExpenses;

    return ShiftTotalsUpdate(
      totalIdleDistance: newTotalIdleDistance,
      totalExpenses: newTotalExpenses,
      netProfit: newNetProfit,
    );
  }
}

/// Результат начисления холостого пробега.
class ShiftTotalsUpdate {
  final double totalIdleDistance;
  final double totalExpenses;
  final double netProfit;

  const ShiftTotalsUpdate({
    required this.totalIdleDistance,
    required this.totalExpenses,
    required this.netProfit,
  });
}
