import 'package:delivery_app/features/delivery/ui/widgets/action_buttons.dart';
import 'package:delivery_app/features/delivery/ui/widgets/segment_content.dart';
import 'package:delivery_app/features/delivery/ui/widgets/slide_to_confirm.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

Widget _wrap(Widget child, {double width = 300}) {
  return MaterialApp(
    home: Scaffold(
      body: Center(
        child: SizedBox(width: width, child: child),
      ),
    ),
  );
}

Future<void> _swipe(WidgetTester tester, Finder finder) async {
  final gesture = await tester.startGesture(tester.getCenter(finder));
  await gesture.moveBy(const Offset(80, 0));
  await tester.pump();
  await gesture.moveBy(const Offset(400, 0));
  await tester.pump();
  await gesture.up();
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 300));
  await tester.pumpAndSettle();
}

void main() {
  group('ActionButtons', () {
    testWidgets('сегмент 0 — обычная кнопка, тап срабатывает', (tester) async {
      var calls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 0,
        deliveryNumber: 1,
        isWeightValid: false,
        onMainAction: () => calls++,
      )));

      expect(find.byType(SlideToConfirm), findsNothing);
      await tester.tap(find.text('Получить бандероль'));
      await tester.pump();
      expect(calls, 1);
    });

    testWidgets('сегмент 2 — свайп-кнопка, тап не срабатывает', (tester) async {
      var calls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 2,
        deliveryNumber: 2,
        isWeightValid: true,
        onMainAction: () => calls++,
      )));

      expect(find.byType(SlideToConfirm), findsOneWidget);
      expect(find.text('Выдать бандероль #2'), findsOneWidget);
      await tester.tap(find.text('Выдать бандероль #2'));
      await tester.pump();
      expect(calls, 0);
    });

    testWidgets('сегмент 2 — свайп вызывает onMainAction', (tester) async {
      var calls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 2,
        deliveryNumber: 1,
        isWeightValid: true,
        onMainAction: () => calls++,
      )));

      expect(find.text('Выдать бандероль'), findsOneWidget);
      await _swipe(tester, find.byType(SlideToConfirm));
      expect(calls, 1);
    });

    testWidgets('сегмент 2 — частичный свайп не срабатывает', (tester) async {
      var calls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 2,
        deliveryNumber: 2,
        isWeightValid: true,
        onMainAction: () => calls++,
      )));

      final finder = find.byType(SlideToConfirm);
      final gesture = await tester.startGesture(tester.getCenter(finder));
      await gesture.moveBy(const Offset(60, 0));
      await tester.pump();
      await gesture.moveBy(const Offset(60, 0));
      await tester.pump();
      await gesture.up();
      await tester.pumpAndSettle();

      expect(calls, 0);
    });

    testWidgets('сегмент 1 — свайп-кнопка, вес не валиден → не срабатывает',
        (tester) async {
      var calls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 1,
        deliveryNumber: 1,
        isWeightValid: false,
        onMainAction: () => calls++,
      )));

      expect(find.byType(SlideToConfirm), findsOneWidget);
      expect(find.text('Выехал к получателю'), findsOneWidget);

      await _swipe(tester, find.byType(SlideToConfirm));
      expect(calls, 0);
    });

    testWidgets('сегмент 1 — свайп при валидном весе вызывает onMainAction',
        (tester) async {
      var calls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 1,
        deliveryNumber: 2,
        isWeightValid: true,
        onMainAction: () => calls++,
      )));

      expect(find.text('Выехал к получателю #2'), findsOneWidget);

      await _swipe(tester, find.byType(SlideToConfirm));
      expect(calls, 1);
    });

    testWidgets('сегмент 3 — свайп «Завершить доставку» вызывает onMainAction',
        (tester) async {
      var calls = 0;
      await tester.pumpWidget(_wrap(ActionButtons(
        currentSegment: 3,
        deliveryNumber: 1,
        isWeightValid: true,
        onMainAction: () => calls++,
      )));

      expect(find.byType(SlideToConfirm), findsOneWidget);
      expect(find.text('Завершить доставку'), findsOneWidget);

      await _swipe(tester, find.byType(SlideToConfirm));
      expect(calls, 1);
    });
  });

  group('SegmentContent: возврат в магазин', () {
    Widget buildSegment3(VoidCallback onReturn) {
      // Ширина 420: _TipInput с чипами чаевых не помещается в 300.
      return _wrap(
          width: 420,
          SegmentContent(
            currentSegment: 3,
            weight: 1.0,
            isWeightValid: true,
            showManualShopInput: false,
            isShopAddressManual: false,
            tip: 0,
            onWeightChanged: (_) {},
            onRetryGeocode: () {},
            onManualShopAddressChanged: (_) {},
            onManualShopAddressConfirm: () {},
            onTipChanged: (_) {},
            onReturnToShop: onReturn,
          ));
    }

    testWidgets('«Возврат в магазин» — свайп вызывает onReturnToShop',
        (tester) async {
      var calls = 0;
      await tester.pumpWidget(buildSegment3(() => calls++));

      expect(find.text('Возврат в магазин'), findsOneWidget);
      final swipeFinder = find.byType(SlideToConfirm);
      expect(swipeFinder, findsOneWidget);

      await _swipe(tester, swipeFinder);
      expect(calls, 1);
    });

    testWidgets('«Возврат в магазин» — частичный свайп не срабатывает',
        (tester) async {
      var calls = 0;
      await tester.pumpWidget(buildSegment3(() => calls++));

      final finder = find.byType(SlideToConfirm);
      final gesture = await tester.startGesture(tester.getCenter(finder));
      await gesture.moveBy(const Offset(60, 0));
      await tester.pump();
      await gesture.moveBy(const Offset(60, 0));
      await tester.pump();
      await gesture.up();
      await tester.pumpAndSettle();

      expect(calls, 0);
    });
  });
}
