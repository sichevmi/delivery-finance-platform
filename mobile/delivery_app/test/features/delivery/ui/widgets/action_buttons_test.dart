import 'package:delivery_app/features/delivery/ui/widgets/action_buttons.dart';
import 'package:delivery_app/features/delivery/ui/widgets/hold_to_confirm.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

Widget _wrap(Widget child, {double width = 420}) {
  return MaterialApp(
    home: Scaffold(
      body: Center(
        child: SizedBox(width: width, child: child),
      ),
    ),
  );
}

/// Удержание дольше 1.5 с — действие должно сработать.
Future<void> _hold(WidgetTester tester, Finder finder) async {
  final gesture = await tester.startGesture(tester.getCenter(finder));
  await tester.pump(const Duration(milliseconds: 120));
  await tester.pump(const Duration(milliseconds: 1700));
  await gesture.up();
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 300));
  await tester.pumpAndSettle();
}

/// Короткое нажатие — действие не должно сработать.
Future<void> _shortPress(WidgetTester tester, Finder finder) async {
  final gesture = await tester.startGesture(tester.getCenter(finder));
  await tester.pump(const Duration(milliseconds: 120));
  await tester.pump(const Duration(milliseconds: 300));
  await gesture.up();
  await tester.pumpAndSettle();
}

void main() {
  group('ActionButtons: удержание', () {
    testWidgets('сегмент 0 — hold «Получить бандероль» вызывает onMainAction',
        (tester) async {
      var calls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 0,
        deliveryNumber: 1,
        isWeightValid: false,
        onMainAction: () => calls++,
      )));

      expect(find.byType(HoldToConfirm), findsOneWidget);
      expect(find.text('Получить бандероль'), findsOneWidget);

      await _shortPress(tester, find.byType(HoldToConfirm));
      expect(calls, 0);

      await _hold(tester, find.byType(HoldToConfirm));
      expect(calls, 1);
    });

    testWidgets('сегмент 1 — вес не валиден, удержание не срабатывает',
        (tester) async {
      var calls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 1,
        deliveryNumber: 1,
        isWeightValid: false,
        onMainAction: () => calls++,
      )));

      expect(find.text('Выехал к получателю'), findsOneWidget);

      await _hold(tester, find.byType(HoldToConfirm));
      expect(calls, 0);
    });

    testWidgets('сегмент 1 — удержание при валидном весе вызывает onMainAction',
        (tester) async {
      var calls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 1,
        deliveryNumber: 2,
        isWeightValid: true,
        onMainAction: () => calls++,
      )));

      expect(find.text('Выехал к получателю #2'), findsOneWidget);

      await _hold(tester, find.byType(HoldToConfirm));
      expect(calls, 1);
    });

    testWidgets('сегмент 2 — короткое нажатие не срабатывает', (tester) async {
      var calls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 2,
        deliveryNumber: 2,
        isWeightValid: true,
        onMainAction: () => calls++,
      )));

      expect(find.text('Выдать бандероль #2'), findsOneWidget);

      await _shortPress(tester, find.byType(HoldToConfirm));
      expect(calls, 0);
    });

    testWidgets('сегмент 2 — удержание вызывает onMainAction', (tester) async {
      var calls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 2,
        deliveryNumber: 1,
        isWeightValid: true,
        onMainAction: () => calls++,
      )));

      expect(find.text('Выдать бандероль'), findsOneWidget);

      await _hold(tester, find.byType(HoldToConfirm));
      expect(calls, 1);
    });
  });

  group('ActionButtons: сегмент 3', () {
    testWidgets('«Возврат в магазин» и «Завершить доставку» на одной строке',
        (tester) async {
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 3,
        deliveryNumber: 1,
        isWeightValid: true,
        onMainAction: () {},
        onReturnToShop: () {},
      )));

      expect(find.byType(HoldToConfirm), findsNWidgets(2));
      expect(find.text('Возврат в магазин'), findsOneWidget);
      expect(find.text('Завершить доставку'), findsOneWidget);

      final row = tester.widget<Row>(
        find
            .ancestor(
              of: find.text('Возврат в магазин'),
              matching: find.byType(Row),
            )
            .last,
      );
      expect(row.children.whereType<Expanded>().length, 2);

      final returnDy = tester.getCenter(find.text('Возврат в магазин')).dy;
      final finishDy = tester.getCenter(find.text('Завершить доставку')).dy;
      expect(returnDy, finishDy);
    });

    testWidgets('«Возврат в магазин» — удержание вызывает onReturnToShop',
        (tester) async {
      var mainCalls = 0;
      var returnCalls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 3,
        deliveryNumber: 1,
        isWeightValid: true,
        onMainAction: () => mainCalls++,
        onReturnToShop: () => returnCalls++,
      )));

      final returnButton = find.ancestor(
        of: find.text('Возврат в магазин'),
        matching: find.byType(HoldToConfirm),
      );

      await _shortPress(tester, returnButton);
      expect(returnCalls, 0);

      await _hold(tester, returnButton);
      expect(returnCalls, 1);
      expect(mainCalls, 0);
    });

    testWidgets('«Завершить доставку» — удержание вызывает onMainAction',
        (tester) async {
      var mainCalls = 0;
      var returnCalls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 3,
        deliveryNumber: 2,
        isWeightValid: true,
        onMainAction: () => mainCalls++,
        onReturnToShop: () => returnCalls++,
      )));

      expect(find.text('Завершить доставку #2'), findsOneWidget);
      final finishButton = find.ancestor(
        of: find.text('Завершить доставку #2'),
        matching: find.byType(HoldToConfirm),
      );

      await _hold(tester, finishButton);
      expect(mainCalls, 1);
      expect(returnCalls, 0);
    });

    testWidgets('без onReturnToShop остаётся только «Завершить доставку»',
        (tester) async {
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 3,
        deliveryNumber: 1,
        isWeightValid: true,
        onMainAction: () {},
      )));

      expect(find.text('Возврат в магазин'), findsNothing);
      expect(find.byType(HoldToConfirm), findsOneWidget);
      expect(find.text('Завершить доставку'), findsOneWidget);
    });
  });
}
