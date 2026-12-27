import 'package:delivery_app/features/delivery/models/delivery.dart';
import 'package:delivery_app/features/delivery/models/pricing_config.dart';
import 'package:delivery_app/features/delivery/providers/pricing_provider.dart';
import 'package:delivery_app/features/delivery/ui/screens/order_summary_screen.dart';
import 'package:delivery_app/features/delivery/ui/widgets/hold_to_confirm.dart';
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

Delivery _delivery({double? paidDistanceNoBypass}) {
  return Delivery(
    id: 0,
    number: 1,
    weight: 2.0,
    distanceToShop: 2.0,
    distanceToClient: 5.0,
    paidDistanceNoBypass: paidDistanceNoBypass,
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

/// Удержание кнопки дольше 1.5 с — действие должно сработать.
Future<void> _hold(WidgetTester tester, Finder finder) async {
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  final gesture = await tester.startGesture(tester.getCenter(finder));
  await tester.pump(const Duration(milliseconds: 120));
  await tester.pump(const Duration(milliseconds: 1700));
  await gesture.up();
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 300));
  await tester.pumpAndSettle();
}

/// Короткое нажатие — действие не должно срабатывать.
Future<void> _shortPress(WidgetTester tester, Finder finder) async {
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  final gesture = await tester.startGesture(tester.getCenter(finder));
  await tester.pump(const Duration(milliseconds: 120));
  await tester.pump(const Duration(milliseconds: 300));
  await gesture.up();
  await tester.pumpAndSettle();
}

/// Открывает экран итогов через push и возвращает контейнер с результатом pop.
class _Host extends StatefulWidget {
  final Widget screen;
  final ValueChanged<bool?> onResult;

  const _Host({required this.screen, required this.onResult});

  @override
  State<_Host> createState() => _HostState();
}

class _HostState extends State<_Host> {
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Center(
        child: ElevatedButton(
          onPressed: () async {
            final result = await Navigator.push<bool>(
              context,
              MaterialPageRoute(builder: (_) => widget.screen),
            );
            widget.onResult(result);
          },
          child: const Text('Открыть итоги'),
        ),
      ),
    );
  }
}

Widget _buildHost(OrderSummaryScreen screen, ValueChanged<bool?> onResult) {
  return ProviderScope(
    overrides: [
      pricingProvider.overrideWithValue(_testPricing),
    ],
    child: MaterialApp(home: _Host(screen: screen, onResult: onResult)),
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
          deliveries: [_delivery(paidDistanceNoBypass: 11.0)],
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

    // Виджет «Детали расчёта» удалён
    expect(find.text('📊 Детали расчёта'), findsNothing);

    // Итоги
    expect(find.text('695 руб.'), findsOneWidget);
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
    expect(find.text('5.00 км'), findsAtLeastNWidgets(1));
    expect(find.text('по системе заказчика: 11.00 км'), findsNothing);

    // Стоимость доставки: 150 + 5*25 = 275
    expect(find.text('275 руб.'), findsOneWidget);
    // Прибыль: 545 − 49 = 496
    expect(find.text('496 руб.'), findsOneWidget);
  });

  testWidgets('кнопки итогов — HoldToConfirm, удержание «Завершить заказ» → false',
      (tester) async {
    bool? result;
    await tester.pumpWidget(
      _buildHost(
        OrderSummaryScreen(
          serviceName: 'Яндекс Еда',
          coefficient: 1.0,
          deliveries: [_delivery()],
          totalCost: 545.0,
          totalTime: 300,
          totalDistance: 7.0,
          shopAddress: 'ул. Складская, 5',
        ),
        (value) => result = value,
      ),
    );

    await tester.tap(find.text('Открыть итоги'));
    await tester.pumpAndSettle();

    expect(find.byType(HoldToConfirm), findsNWidgets(2));
    expect(find.byType(OutlinedButton), findsNothing);

    final finishButton = find.ancestor(
      of: find.text('Завершить заказ'),
      matching: find.byType(HoldToConfirm),
    );

    // Короткое нажатие не закрывает экран.
    await _shortPress(tester, finishButton);
    expect(result, isNull);
    expect(find.text('Завершить заказ'), findsOneWidget);

    await _hold(tester, finishButton);
    expect(result, isFalse);
    expect(find.text('Открыть итоги'), findsOneWidget);
  });

  testWidgets('удержание «Добавить ещё доставку» закрывает экран с true',
      (tester) async {
    bool? result;
    await tester.pumpWidget(
      _buildHost(
        OrderSummaryScreen(
          serviceName: 'Яндекс Еда',
          coefficient: 1.0,
          deliveries: [_delivery()],
          totalCost: 545.0,
          totalTime: 300,
          totalDistance: 7.0,
          shopAddress: 'ул. Складская, 5',
        ),
        (value) => result = value,
      ),
    );

    await tester.tap(find.text('Открыть итоги'));
    await tester.pumpAndSettle();

    final addButton = find.ancestor(
      of: find.text('Добавить ещё доставку'),
      matching: find.byType(HoldToConfirm),
    );

    await _hold(tester, addButton);
    expect(result, isTrue);
    expect(find.text('Открыть итоги'), findsOneWidget);
  });
}
