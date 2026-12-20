import 'package:delivery_app/features/delivery/domain/shift_totals.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('ShiftTotals.addIdleDistance', () {
    test('накапливает мелкие GPS-шаги без потерь на каждом тике', () {
      // Как в логах с устройства: шаги ~0.0003 км (0.3 м) приходят часто,
      // и раннее округление на каждом тике съедало весь пробег.
      var totalIdle = 0.0;
      var totalExpenses = 0.0;
      var netProfit = 0.0;

      for (var i = 0; i < 1000; i++) {
        final update = ShiftTotals.addIdleDistance(
          totalIdleDistance: totalIdle,
          totalExpenses: totalExpenses,
          totalIncome: 0.0,
          distanceKm: 0.0003,
          costPerKm: 7.0,
        );
        totalIdle = update.totalIdleDistance;
        totalExpenses = update.totalExpenses;
        netProfit = update.netProfit;
      }

      expect(totalIdle, closeTo(0.3, 1e-9));
      expect(totalExpenses, closeTo(2.1, 1e-9));
      expect(netProfit, closeTo(-2.1, 1e-9));
    });

    test('накапливает шаги разных размеров (0.0001–0.0006 км)', () {
      const steps = [0.0001, 0.0002, 0.0006, 0.0004, 0.0003];
      var totalIdle = 0.0;
      var totalExpenses = 0.0;

      for (var round = 0; round < 100; round++) {
        for (final step in steps) {
          final update = ShiftTotals.addIdleDistance(
            totalIdleDistance: totalIdle,
            totalExpenses: totalExpenses,
            totalIncome: 0.0,
            distanceKm: step,
            costPerKm: 7.0,
          );
          totalIdle = update.totalIdleDistance;
          totalExpenses = update.totalExpenses;
        }
      }

      // 100 * (0.0001 + 0.0002 + 0.0006 + 0.0004 + 0.0003) = 0.16 км
      expect(totalIdle, closeTo(0.16, 1e-9));
      expect(totalExpenses, closeTo(1.12, 1e-9));
    });

    test('netProfit = totalIncome - totalExpenses', () {
      final update = ShiftTotals.addIdleDistance(
        totalIdleDistance: 0.0,
        totalExpenses: 10.0,
        totalIncome: 100.0,
        distanceKm: 0.5,
        costPerKm: 7.0,
      );

      expect(update.totalIdleDistance, 0.5);
      expect(update.totalExpenses, 13.5);
      expect(update.netProfit, 86.5);
    });

    test('мелкий шаг не округляется до нуля внутри накопления', () {
      final update = ShiftTotals.addIdleDistance(
        totalIdleDistance: 0.0,
        totalExpenses: 0.0,
        totalIncome: 0.0,
        distanceKm: 0.0003,
        costPerKm: 7.0,
      );

      expect(update.totalIdleDistance, 0.0003);
      expect(update.totalExpenses, closeTo(0.0021, 1e-12));
    });

    test('roundToTwo округляет итог до 2 знаков (для синхронизации)', () {
      expect(ShiftTotals.roundToTwo(0.299999), 0.3);
      expect(ShiftTotals.roundToTwo(0.0003), 0.0);
      expect(ShiftTotals.roundToTwo(2.345), 2.35);
    });
  });
}
