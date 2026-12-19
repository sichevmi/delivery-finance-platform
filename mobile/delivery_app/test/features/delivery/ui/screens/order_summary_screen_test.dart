import 'package:delivery_app/features/delivery/models/delivery.dart';
import 'package:delivery_app/features/delivery/models/pricing_config.dart';
import 'package:delivery_app/features/delivery/providers/pricing_provider.dart';
import 'package:delivery_app/features/delivery/ui/screens/order_summary_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

// Тариф из примера ТЗ: магазин 250 + 10/кг, клиент 150 + 25/км, коэф. 1.
// Настройки по умолчанию (SettingsState): бензин 10 л/100 км * 50 = 5 ₽/км,
// ремонт 2 ₽/км => 7 ₽/км.
const _testPricing = PricingConfig(
  receivingFee: 250.0,
  deliveryFee: 150.0,
  pricePerKg: 10.0,
  pricePerKm: 25.0,
);

Delivery _delivery({double? paidDistanceToClient}) {
  return Delivery(
    id: 0,
    number: 1,
    clientAddress: 'ул. Клиентская, 10',
    apartment: '42',
    weight: 2.0,
    timeToShop: 60,
    distanceToShop: 2.0,
    timeReceiving: 30,
    timeToClient: 180,
    distanceToClient: 5.0,
    paidDistanceToClient: paidDistanceToClient,
    timeDelivery: 30,
  );
}

Widget _buildScreen(OrderSummaryScreen screen) {
  return ProviderScope(
    overrides: [
      pricingProvider.overrideWithValue(_testPricing),
    ],
    child: MaterialApp(home: screen),
  );
}

void main() {
  testWidgets('объезд: доход по 11 км от заказчика, расходы по 7 км факт',
      (tester) async {
    await tester.pumpWidget(
      _buildScreen(
        OrderSummaryScreen(
          serviceName: 'Яндекс Еда',
          coefficient: 1.0,
          deliveries: [_delivery(paidDistanceToClient: 11.0)],
          totalCost: 695.0,
          totalTime: 300,
          totalDistance: 7.0,
          shopAddress: 'ул. Складская, 5',
          totalExpensesOverride: 49.0,
          netProfitOverride: 646.0,
          totalPaidDistanceOverride: 11.0,
        ),
      ),
    );

    // Плашка доставки: фактический пробег 5 км и платный по заказчику 11 км
    expect(find.text('5.00 км'), findsOneWidget);
    expect(find.text('по системе заказчика: 11.00 км'), findsOneWidget);

    // Детали расчёта: раздельные строки факт/платный
    expect(find.text('Фактический пробег (расходы)'), findsOneWidget);
    expect(find.text('Платный пробег (доход)'), findsOneWidget);
    expect(find.text('7.00 км'), findsAtLeastNWidgets(1));

    // Итоги
    expect(find.text('695 руб.'), findsOneWidget);
    expect(find.text('49 руб.'), findsOneWidget);
    expect(find.text('646 руб.'), findsOneWidget);
    // Стоимость доставки посчитана по платному пробегу: 150 + 11*25 = 425
    expect(find.text('425 руб.'), findsOneWidget);
    // Стоимость магазина: 250 + 2*10 = 270
    expect(find.text('270 руб.'), findsOneWidget);

    // Внизу в «Платном пробеге» — км по системе заказчика
    expect(find.text('Платный пробег'), findsOneWidget);
    expect(find.text('11.00 км'), findsAtLeastNWidgets(1));
  });

  testWidgets('обычный режим: доход и расходы по фактическому пробегу 5 км',
      (tester) async {
    await tester.pumpWidget(
      _buildScreen(
        OrderSummaryScreen(
          serviceName: 'Яндекс Еда',
          coefficient: 1.0,
          deliveries: [_delivery()],
          totalCost: 545.0,
          totalTime: 300,
          totalDistance: 7.0,
          shopAddress: 'ул. Складская, 5',
        ),
      ),
    );

    // Без объезда платный пробег = фактический (5 км)
    expect(find.text('Платный пробег (доход)'), findsOneWidget);
    expect(find.text('5.00 км'), findsAtLeastNWidgets(1));
    expect(find.text('по системе заказчика: 11.00 км'), findsNothing);

    // Стоимость доставки: 150 + 5*25 = 275
    expect(find.text('275 руб.'), findsOneWidget);
    // Расходы считаются внутри экрана: 7 км * 7 ₽/км = 49 ₽
    expect(find.text('49 руб.'), findsOneWidget);
    // Прибыль: 545 − 49 = 496
    expect(find.text('496 руб.'), findsOneWidget);
  });
}
