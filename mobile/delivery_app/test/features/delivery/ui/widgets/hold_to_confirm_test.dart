import 'package:delivery_app/features/delivery/ui/widgets/hold_to_confirm.dart';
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

double _progress(WidgetTester tester) {
  final box = tester.widget<FractionallySizedBox>(
    find.byKey(const ValueKey('hold_progress')),
  );
  return box.widthFactor ?? 0;
}

/// Нажатие, удержание дольше holdDuration и отпускание.
Future<void> _hold(WidgetTester tester, Finder finder) async {
  final gesture = await tester.startGesture(tester.getCenter(finder));
  await tester.pump(const Duration(milliseconds: 120));
  await tester.pump(const Duration(milliseconds: 500));
  await tester.pump(const Duration(milliseconds: 1200));
  await gesture.up();
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 300));
  await tester.pumpAndSettle();
}

/// Нажатие и отпускание раньше holdDuration.
Future<void> _shortHold(WidgetTester tester, Finder finder) async {
  final gesture = await tester.startGesture(tester.getCenter(finder));
  await tester.pump(const Duration(milliseconds: 120));
  await tester.pump(const Duration(milliseconds: 400));
  await gesture.up();
  await tester.pump();
}

void main() {
  testWidgets('удержание 1.5 с вызывает onConfirmed ровно один раз',
      (tester) async {
    var confirmed = 0;
    await tester.pumpWidget(_wrap(HoldToConfirm(
      label: 'Тест',
      icon: Icons.check,
      onConfirmed: () => confirmed++,
    )));

    final finder = find.byType(HoldToConfirm);
    final gesture = await tester.startGesture(tester.getCenter(finder));
    await tester.pump(const Duration(milliseconds: 120));

    // Прогресс растёт, но действие ещё не сработало.
    await tester.pump(const Duration(milliseconds: 500));
    expect(_progress(tester), greaterThan(0.1));
    expect(_progress(tester), lessThan(1.0));
    expect(confirmed, 0);

    // Достигли 1.5 с удержания — действие сработало.
    await tester.pump(const Duration(milliseconds: 1200));
    expect(confirmed, 1);

    await gesture.up();
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));
    await tester.pumpAndSettle();

    // Повторно не срабатывает, прогресс сброшен.
    expect(confirmed, 1);
    expect(_progress(tester), 0);
  });

  testWidgets('отпускание раньше — действие не срабатывает, прогресс сброшен',
      (tester) async {
    var confirmed = 0;
    await tester.pumpWidget(_wrap(HoldToConfirm(
      label: 'Тест',
      icon: Icons.check,
      onConfirmed: () => confirmed++,
    )));

    await _shortHold(tester, find.byType(HoldToConfirm));
    expect(confirmed, 0);

    await tester.pumpAndSettle();
    expect(confirmed, 0);
    expect(_progress(tester), 0);
  });

  testWidgets('enabled: false — удержание игнорируется', (tester) async {
    var confirmed = 0;
    await tester.pumpWidget(_wrap(HoldToConfirm(
      label: 'Тест',
      icon: Icons.check,
      enabled: false,
      onConfirmed: () => confirmed++,
    )));

    final finder = find.byType(HoldToConfirm);
    final gesture = await tester.startGesture(tester.getCenter(finder));
    await tester.pump(const Duration(milliseconds: 120));
    await tester.pump(const Duration(milliseconds: 500));
    expect(_progress(tester), 0);

    await tester.pump(const Duration(milliseconds: 1200));
    expect(confirmed, 0);

    await gesture.up();
    await tester.pumpAndSettle();
    expect(confirmed, 0);
  });

  testWidgets('повторное удержание после сброса снова срабатывает',
      (tester) async {
    var confirmed = 0;
    await tester.pumpWidget(_wrap(HoldToConfirm(
      label: 'Тест',
      icon: Icons.check,
      onConfirmed: () => confirmed++,
    )));

    final finder = find.byType(HoldToConfirm);
    await _hold(tester, finder);
    expect(confirmed, 1);

    await _hold(tester, finder);
    expect(confirmed, 2);
  });

  testWidgets('смена label сбрасывает прогресс', (tester) async {
    var confirmed = 0;
    var label = 'Первый';
    late StateSetter setState;

    await tester.pumpWidget(_wrap(StatefulBuilder(
      builder: (context, setStateFn) {
        setState = setStateFn;
        return HoldToConfirm(
          label: label,
          icon: Icons.check,
          onConfirmed: () => confirmed++,
        );
      },
    )));

    final finder = find.byType(HoldToConfirm);
    final gesture = await tester.startGesture(tester.getCenter(finder));
    await tester.pump(const Duration(milliseconds: 120));
    await tester.pump(const Duration(milliseconds: 500));
    expect(_progress(tester), greaterThan(0.1));

    setState(() => label = 'Второй');
    await tester.pump();
    expect(_progress(tester), 0);

    await gesture.up();
    await tester.pumpAndSettle();
    expect(confirmed, 0);
  });

  testWidgets('выключение enabled во время удержания сбрасывает прогресс',
      (tester) async {
    var confirmed = 0;
    var enabled = true;
    late StateSetter setState;

    await tester.pumpWidget(_wrap(StatefulBuilder(
      builder: (context, setStateFn) {
        setState = setStateFn;
        return HoldToConfirm(
          label: 'Тест',
          icon: Icons.check,
          enabled: enabled,
          onConfirmed: () => confirmed++,
        );
      },
    )));

    final finder = find.byType(HoldToConfirm);
    final gesture = await tester.startGesture(tester.getCenter(finder));
    await tester.pump(const Duration(milliseconds: 120));
    await tester.pump(const Duration(milliseconds: 500));
    expect(_progress(tester), greaterThan(0.1));

    setState(() => enabled = false);
    await tester.pump();
    expect(_progress(tester), 0);

    await tester.pump(const Duration(milliseconds: 1200));
    await gesture.up();
    await tester.pumpAndSettle();
    expect(confirmed, 0);
  });
}
