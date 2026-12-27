import 'package:delivery_app/features/delivery/ui/screens/order_creation_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

Widget _wrap() {
  return const MaterialApp(
    home: OrderCreationScreen(serviceName: 'Тест'),
  );
}

Text _tileText(WidgetTester tester, String coef) {
  return tester.widget<Text>(
    find.descendant(
      of: find.byKey(ValueKey('coefficient_$coef')),
      matching: find.byType(Text),
    ),
  );
}

void main() {
  testWidgets('9 плиток коэффициентов: 3 в ряд, 3 строки', (tester) async {
    await tester.pumpWidget(_wrap());

    const labels = [
      '1',
      '1.1',
      '1.15',
      '1.2',
      '1.25',
      '1.3',
      '1.4',
      '1.5',
      '2'
    ];
    for (final label in labels) {
      expect(find.byKey(ValueKey('coefficient_$label')), findsOneWidget);
      expect(
        find.descendant(
          of: find.byKey(ValueKey('coefficient_$label')),
          matching: find.text(label),
        ),
        findsOneWidget,
      );
    }

    final grid = tester.widget<GridView>(find.byType(GridView));
    final delegate =
        grid.gridDelegate as SliverGridDelegateWithFixedCrossAxisCount;
    expect(delegate.crossAxisCount, 3);

    // Первые три плитки в одной строке (одинаковый top), четвёртая — ниже.
    final top1 =
        tester.getTopLeft(find.byKey(const ValueKey('coefficient_1'))).dy;
    final top11 =
        tester.getTopLeft(find.byKey(const ValueKey('coefficient_1.1'))).dy;
    final top115 =
        tester.getTopLeft(find.byKey(const ValueKey('coefficient_1.15'))).dy;
    final top12 =
        tester.getTopLeft(find.byKey(const ValueKey('coefficient_1.2'))).dy;
    expect(top11, top1);
    expect(top115, top1);
    expect(top12, greaterThan(top1));
  });

  testWidgets('поле «Комментарий» удалено', (tester) async {
    await tester.pumpWidget(_wrap());

    expect(find.text('Комментарий'), findsNothing);
    expect(find.text('Введите комментарий к заказу...'), findsNothing);
  });

  testWidgets('по умолчанию выбран коэффициент 1', (tester) async {
    await tester.pumpWidget(_wrap());

    expect(_tileText(tester, '1').style!.fontWeight, FontWeight.bold);
    expect(_tileText(tester, '2').style!.fontWeight, FontWeight.normal);
  });

  testWidgets('тап по плитке меняет выбранный коэффициент', (tester) async {
    await tester.pumpWidget(_wrap());

    await tester.tap(find.byKey(const ValueKey('coefficient_1.15')));
    await tester.pump();

    expect(_tileText(tester, '1.15').style!.fontWeight, FontWeight.bold);
    expect(_tileText(tester, '1').style!.fontWeight, FontWeight.normal);
  });

  testWidgets('«Ввести вручную» показывает поле ручного коэффициента',
      (tester) async {
    await tester.pumpWidget(_wrap());

    expect(
        find.byKey(const ValueKey('custom_coefficient_field')), findsNothing);

    await tester.ensureVisible(find.byType(Checkbox));
    await tester.pumpAndSettle();
    await tester.tap(find.byType(Checkbox));
    await tester.pumpAndSettle();

    expect(
        find.byKey(const ValueKey('custom_coefficient_field')), findsOneWidget);
    expect(find.text('Введите коэффициент (например, 1.3)'), findsOneWidget);
  });
}
