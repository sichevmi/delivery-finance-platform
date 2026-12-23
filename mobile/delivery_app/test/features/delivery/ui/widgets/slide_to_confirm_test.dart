import 'package:delivery_app/features/delivery/ui/widgets/slide_to_confirm.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

Widget _wrap(Widget child) {
  return MaterialApp(
    home: Scaffold(
      body: Center(
        child: SizedBox(width: 300, child: child),
      ),
    ),
  );
}

/// Полный свайп слева направо до правого края дорожки.
Future<void> _swipe(WidgetTester tester, Finder finder) async {
  final gesture = await tester.startGesture(tester.getCenter(finder));
  await gesture.moveBy(const Offset(80, 0));
  await tester.pump();
  await gesture.moveBy(const Offset(400, 0));
  await tester.pump();
  await gesture.up();
  await tester.pump();
}

/// Частичный свайп (примерно половина дорожки) и отпускание.
Future<void> _partialSwipe(WidgetTester tester, Finder finder) async {
  final gesture = await tester.startGesture(tester.getCenter(finder));
  await gesture.moveBy(const Offset(60, 0));
  await tester.pump();
  await gesture.moveBy(const Offset(60, 0));
  await tester.pump();
  await gesture.up();
  await tester.pump();
}

void main() {
  testWidgets('свайп до конца вызывает onConfirmed ровно один раз',
      (tester) async {
    var confirmed = 0;
    await tester.pumpWidget(_wrap(SlideToConfirm(
      label: 'Тест',
      icon: Icons.check,
      onConfirmed: () => confirmed++,
    )));

    await _swipe(tester, find.byType(SlideToConfirm));
    expect(confirmed, 1);

    // Дожидаемся таймера возврата ползунка (250 мс) и анимации (180 мс).
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pumpAndSettle();
    expect(confirmed, 1);
  });

  testWidgets('частичный свайп не срабатывает и возвращает ползунок',
      (tester) async {
    var confirmed = 0;
    await tester.pumpWidget(_wrap(SlideToConfirm(
      label: 'Тест',
      icon: Icons.check,
      onConfirmed: () => confirmed++,
    )));

    final startX = tester.getCenter(find.byIcon(Icons.arrow_forward)).dx;

    await _partialSwipe(tester, find.byType(SlideToConfirm));
    // Во время отпускания ползунок ещё не в начале — идёт анимация возврата.
    final movedX = tester.getCenter(find.byIcon(Icons.arrow_forward)).dx;
    expect(movedX, greaterThan(startX));
    expect(confirmed, 0);

    await tester.pumpAndSettle();
    final returnedX = tester.getCenter(find.byIcon(Icons.arrow_forward)).dx;
    expect(returnedX, closeTo(startX, 0.5));
    expect(confirmed, 0);
  });

  testWidgets('enabled: false — свайп игнорируется', (tester) async {
    var confirmed = 0;
    await tester.pumpWidget(_wrap(SlideToConfirm(
      label: 'Тест',
      icon: Icons.check,
      enabled: false,
      onConfirmed: () => confirmed++,
    )));

    final startX = tester.getCenter(find.byIcon(Icons.arrow_forward)).dx;

    await _swipe(tester, find.byType(SlideToConfirm));
    await tester.pumpAndSettle();

    expect(confirmed, 0);
    expect(tester.getCenter(find.byIcon(Icons.arrow_forward)).dx,
        closeTo(startX, 0.5));
  });

  testWidgets('включение/выключение enabled сбрасывает положение ползунка',
      (tester) async {
    var confirmed = 0;
    var enabled = true;
    late StateSetter setState;

    await tester.pumpWidget(_wrap(StatefulBuilder(
      builder: (context, setStateFn) {
        setState = setStateFn;
        return SlideToConfirm(
          label: 'Тест',
          icon: Icons.check,
          enabled: enabled,
          onConfirmed: () => confirmed++,
        );
      },
    )));

    final startX = tester.getCenter(find.byIcon(Icons.arrow_forward)).dx;

    final gesture = await tester
        .startGesture(tester.getCenter(find.byType(SlideToConfirm)));
    await gesture.moveBy(const Offset(80, 0));
    await tester.pump();
    await gesture.moveBy(const Offset(40, 0));
    await tester.pump();
    expect(tester.getCenter(find.byIcon(Icons.arrow_forward)).dx,
        greaterThan(startX));

    setState(() => enabled = false);
    await tester.pump();

    await gesture.up();
    await tester.pumpAndSettle();

    expect(confirmed, 0);
    expect(tester.getCenter(find.byIcon(Icons.arrow_forward)).dx,
        closeTo(startX, 0.5));
  });

  testWidgets('повторный свайп после подтверждения снова срабатывает',
      (tester) async {
    var confirmed = 0;
    await tester.pumpWidget(_wrap(SlideToConfirm(
      label: 'Тест',
      icon: Icons.check,
      onConfirmed: () => confirmed++,
    )));

    await _swipe(tester, find.byType(SlideToConfirm));
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pumpAndSettle();
    expect(confirmed, 1);

    await _swipe(tester, find.byType(SlideToConfirm));
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pumpAndSettle();
    expect(confirmed, 2);
  });

  testWidgets('смена label сбрасывает ползунок', (tester) async {
    var confirmed = 0;
    var label = 'Первый';
    late StateSetter setState;

    await tester.pumpWidget(_wrap(StatefulBuilder(
      builder: (context, setStateFn) {
        setState = setStateFn;
        return SlideToConfirm(
          label: label,
          icon: Icons.check,
          onConfirmed: () => confirmed++,
        );
      },
    )));

    final startX = tester.getCenter(find.byIcon(Icons.arrow_forward)).dx;

    final gesture = await tester
        .startGesture(tester.getCenter(find.byType(SlideToConfirm)));
    await gesture.moveBy(const Offset(80, 0));
    await tester.pump();
    await gesture.moveBy(const Offset(40, 0));
    await tester.pump();

    setState(() => label = 'Второй');
    await tester.pump();

    await gesture.up();
    await tester.pumpAndSettle();

    expect(confirmed, 0);
    expect(tester.getCenter(find.byIcon(Icons.arrow_forward)).dx,
        closeTo(startX, 0.5));
  });
}
