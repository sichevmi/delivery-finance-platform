import 'package:delivery_app/features/delivery/domain/trip_finance.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  group('TripFinance.paidDistance', () {
    test('возвращает км от системы заказчика, если они заданы', () {
      expect(
        TripFinance.paidDistance(actualDistance: 5.0, paidDistance: 11.0),
        11.0,
      );
    });

    test('возвращает фактический пробег, если платный не задан', () {
      expect(
        TripFinance.paidDistance(actualDistance: 5.0, paidDistance: null),
        5.0,
      );
    });

    test('возвращает фактический пробег, если платный равен 0', () {
      expect(
        TripFinance.paidDistance(actualDistance: 5.0, paidDistance: 0.0),
        5.0,
      );
    });
  });

  group('TripFinance: пример из ТЗ (объезд 5 км факт / 11 км по системе заказчика)', () {
    // Тариф: магазин 250 + 10/кг (вес 2 кг), клиент 150 + 25/км, коэффициент 1.
    // Себестоимость: бензин 10 л/100 км * 50 руб = 5 руб/км + ремонт 2 руб/км.
    const receivingFee = 250.0;
    const pricePerKg = 10.0;
    const deliveryFee = 150.0;
    const pricePerKm = 25.0;
    const coefficient = 1.0;
    const fuelConsumption = 10.0;
    const fuelPrice = 50.0;
    const repairCost = 2.0;

    test('доход считается по платному пробегу (11 км)', () {
      final shop = TripFinance.shopIncome(
        weight: 2.0,
        receivingFee: receivingFee,
        pricePerKg: pricePerKg,
        coefficient: coefficient,
      );
      final delivery = TripFinance.deliveryIncome(
        paidKm: 11.0,
        deliveryFee: deliveryFee,
        pricePerKm: pricePerKm,
        coefficient: coefficient,
      );

      expect(shop, 270.0);
      expect(delivery, 425.0);
      expect(shop + delivery, 695.0);
    });

    test('расходы считаются по фактическому пробегу (2 км до магазина + 5 км до клиента)', () {
      expect(
        TripFinance.fuelCostPerKm(
          fuelConsumption: fuelConsumption,
          fuelPrice: fuelPrice,
        ),
        5.0,
      );
      expect(
        TripFinance.costPerKm(
          fuelConsumption: fuelConsumption,
          fuelPrice: fuelPrice,
          repairCost: repairCost,
        ),
        7.0,
      );
      expect(
        TripFinance.distanceExpenses(
          distance: 2.0 + 5.0,
          fuelConsumption: fuelConsumption,
          fuelPrice: fuelPrice,
          repairCost: repairCost,
        ),
        49.0,
      );
    });

    test('чистая прибыль = доход по платному пробегу − расходы по фактическому', () {
      expect(
        TripFinance.netProfit(income: 695.0, expenses: 49.0),
        646.0,
      );
    });
  });

  group('TripFinance: обычный режим (без объезда)', () {
    test('доход и расходы считаются по одному и тому же фактическому пробегу', () {
      const actualKm = 5.0;
      final paidKm = TripFinance.paidDistance(
        actualDistance: actualKm,
        paidDistance: null,
      );

      final deliveryIncome = TripFinance.deliveryIncome(
        paidKm: paidKm,
        deliveryFee: 150.0,
        pricePerKm: 25.0,
        coefficient: 1.0,
      );

      expect(deliveryIncome, 275.0);
      expect(
        TripFinance.distanceExpenses(
          distance: actualKm,
          fuelConsumption: 10.0,
          fuelPrice: 50.0,
          repairCost: 2.0,
        ),
        35.0,
      );
    });
  });

  group('TripFinance: коэффициент и округление', () {
    test('коэффициент применяется к доходу доставки', () {
      expect(
        TripFinance.deliveryIncome(
          paidKm: 11.0,
          deliveryFee: 150.0,
          pricePerKm: 25.0,
          coefficient: 1.5,
        ),
        637.5,
      );
    });

    test('результаты округляются до двух знаков', () {
      expect(
        TripFinance.shopIncome(
          weight: 1.333,
          receivingFee: 250.0,
          pricePerKg: 2.0,
          coefficient: 1.0,
        ),
        252.67,
      );
    });

    test('netProfit может быть отрицательным', () {
      expect(
        TripFinance.netProfit(income: 100.0, expenses: 150.0),
        -50.0,
      );
    });
  });
}
