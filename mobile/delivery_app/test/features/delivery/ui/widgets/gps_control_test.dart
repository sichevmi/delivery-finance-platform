import 'package:delivery_app/features/delivery/ui/widgets/gps_control.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

/// Харнесс, эмулирующий логику экрана маршрута (_toggleGpsMode/_toggleBypass).
class _Harness extends StatefulWidget {
  final bool showBypassTab;
  const _Harness({this.showBypassTab = true});

  @override
  State<_Harness> createState() => _HarnessState();
}

class _HarnessState extends State<_Harness> {
  bool useGps = true;
  bool useBypass = false;
  // Как на экране маршрута: пока активен GPS, distance = накопленному gpsDistance.
  double distance = 5.0;
  double gpsDistance = 5.0;
  double paid = 0.0;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      home: Scaffold(
        body: SingleChildScrollView(
          child: GpsControl(
            useGps: useGps,
            distance: distance,
            gpsDistance: gpsDistance,
            isPaused: false,
            useBypass: useBypass,
            paidDistanceInput: paid,
            showBypassTab: widget.showBypassTab,
            onToggleGpsMode: () {
              setState(() {
                final newUseGps = !useGps;
                useGps = newUseGps;
                // Как в _toggleGpsMode: GPS → Вручную поле ручного ввода пустое.
                distance = newUseGps ? gpsDistance : 0.0;
              });
            },
            onToggleBypass: () {
              setState(() {
                useBypass = !useBypass;
                if (useBypass) {
                  useGps = true;
                  distance = gpsDistance;
                }
              });
            },
            onManualDistanceChanged: (v) {
              setState(() => distance = v);
            },
            onPaidDistanceChanged: (v) {
              setState(() => paid = v);
            },
            onTogglePause: () {},
          ),
        ),
      ),
    );
  }
}

void main() {
  testWidgets('по умолчанию активен таб «Обычный» и подрежим GPS',
      (tester) async {
    await tester.pumpWidget(const _Harness());

    expect(find.byKey(const ValueKey('mode_tab_normal')), findsOneWidget);
    expect(find.byKey(const ValueKey('mode_tab_bypass')), findsOneWidget);
    expect(find.byKey(const ValueKey('paid_distance')), findsNothing);
    expect(find.text('5.00 км'), findsOneWidget);
  });

  testWidgets('вне сегмента «путь до клиента» табы объезда скрыты',
      (tester) async {
    await tester.pumpWidget(const _Harness(showBypassTab: false));

    expect(find.byKey(const ValueKey('mode_tab_normal')), findsNothing);
    expect(find.byKey(const ValueKey('mode_tab_bypass')), findsNothing);
    expect(find.byKey(const ValueKey('paid_distance')), findsNothing);
    expect(find.byKey(const ValueKey('gps_mode_chip')), findsOneWidget);
    expect(find.byKey(const ValueKey('manual_mode_chip')), findsOneWidget);
  });

  testWidgets('нажатие на таб «Объезд» показывает поле платного пробега',
      (tester) async {
    await tester.pumpWidget(const _Harness());

    await tester.tap(find.byKey(const ValueKey('mode_tab_bypass')));
    await tester.pump();

    expect(find.byKey(const ValueKey('paid_distance')), findsOneWidget);
    // По умолчанию фактический пробег в объезде считается по GPS
    expect(find.text('5.00 км'), findsOneWidget);
  });

  testWidgets(
      'ввод платного пробега в объезде передаётся в onPaidDistanceChanged',
      (tester) async {
    await tester.pumpWidget(const _Harness());
    await tester.tap(find.byKey(const ValueKey('mode_tab_bypass')));
    await tester.pump();

    await tester.enterText(find.byKey(const ValueKey('paid_distance')), '11');
    await tester.pump();

    final state = tester.state<_HarnessState>(find.byType(_Harness));
    expect(state.paid, 11.0);
    expect(find.text('11'), findsOneWidget);
  });

  testWidgets(
      'переключение GPS/Вручную внутри объезда не сбрасывает таб и платный пробег',
      (tester) async {
    await tester.pumpWidget(const _Harness());
    await tester.tap(find.byKey(const ValueKey('mode_tab_bypass')));
    await tester.pump();
    await tester.enterText(find.byKey(const ValueKey('paid_distance')), '11');
    await tester.pump();

    await tester.tap(find.byKey(const ValueKey('manual_mode_chip')));
    await tester.pump();

    final state = tester.state<_HarnessState>(find.byType(_Harness));
    expect(state.useBypass, isTrue);
    expect(state.useGps, isFalse);
    expect(state.paid, 11.0);
    // Поле платного пробега осталось на месте и сохранило значение
    expect(find.byKey(const ValueKey('paid_distance')), findsOneWidget);
    expect(find.text('11'), findsOneWidget);
    // Появилось поле ручного ввода фактического пробега
    expect(find.byKey(const ValueKey('manual_distance')), findsOneWidget);
  });

  testWidgets('в объезде можно вручную ввести фактический пробег',
      (tester) async {
    await tester.pumpWidget(const _Harness());
    await tester.tap(find.byKey(const ValueKey('mode_tab_bypass')));
    await tester.pump();
    await tester.tap(find.byKey(const ValueKey('manual_mode_chip')));
    await tester.pump();

    await tester.enterText(find.byKey(const ValueKey('manual_distance')), '5');
    await tester.pump();

    final state = tester.state<_HarnessState>(find.byType(_Harness));
    expect(state.distance, 5.0);
    expect(state.gpsDistance, 5.0);
    expect(state.useBypass, isTrue);
  });

  testWidgets('возврат на таб «Обычный» скрывает поле платного пробега',
      (tester) async {
    await tester.pumpWidget(const _Harness());
    await tester.tap(find.byKey(const ValueKey('mode_tab_bypass')));
    await tester.pump();
    expect(find.byKey(const ValueKey('paid_distance')), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('mode_tab_normal')));
    await tester.pump();

    final state = tester.state<_HarnessState>(find.byType(_Harness));
    expect(state.useBypass, isFalse);
    expect(find.byKey(const ValueKey('paid_distance')), findsNothing);
  });

  testWidgets(
      'GPS → Вручную: поле ручного ввода пустое, GPS-значение не подставляется',
      (tester) async {
    await tester.pumpWidget(const _Harness(showBypassTab: false));
    final before = tester.state<_HarnessState>(find.byType(_Harness));
    expect(before.useGps, isTrue);
    expect(before.gpsDistance, 5.0);
    expect(before.distance, 5.0);

    await tester.tap(find.byKey(const ValueKey('manual_mode_chip')));
    await tester.pump();

    final state = tester.state<_HarnessState>(find.byType(_Harness));
    expect(state.useGps, isFalse);
    expect(state.distance, 0.0);
    expect(state.gpsDistance, 5.0); // накопленный GPS не теряется

    final field =
        tester.widget<TextField>(find.byKey(const ValueKey('manual_distance')));
    expect(field.controller!.text, isEmpty);
    expect(find.text('Пробег, км'), findsOneWidget);
    expect(find.text('5.00'), findsNothing);
  });

  testWidgets('Вручную → GPS → Вручную: GPS-значение снова не подставляется',
      (tester) async {
    await tester.pumpWidget(const _Harness(showBypassTab: false));

    await tester.tap(find.byKey(const ValueKey('manual_mode_chip')));
    await tester.pump();
    await tester.enterText(find.byKey(const ValueKey('manual_distance')), '3');
    await tester.pump();
    expect(tester.state<_HarnessState>(find.byType(_Harness)).distance, 3.0);

    // Обратно в GPS: подставляется накопленный GPS-пробег.
    await tester.tap(find.byKey(const ValueKey('gps_mode_chip')));
    await tester.pump();
    expect(tester.state<_HarnessState>(find.byType(_Harness)).distance, 5.0);
    expect(find.text('5.00 км'), findsOneWidget);

    // Снова вручную: поле пустое, введённое ранее «3» не возвращается.
    await tester.tap(find.byKey(const ValueKey('manual_mode_chip')));
    await tester.pump();

    final state = tester.state<_HarnessState>(find.byType(_Harness));
    expect(state.useGps, isFalse);
    expect(state.distance, 0.0);
    final field =
        tester.widget<TextField>(find.byKey(const ValueKey('manual_distance')));
    expect(field.controller!.text, isEmpty);
    expect(find.text('3'), findsNothing);
  });

  testWidgets('компактно: подписи «Режим пробега» нет, есть пауза и тултип',
      (tester) async {
    await tester.pumpWidget(const _Harness(showBypassTab: false));

    expect(find.text('Режим пробега'), findsNothing);
    expect(find.byKey(const ValueKey('pause_button')), findsOneWidget);
    expect(find.byTooltip('Фактический пробег'), findsOneWidget);
    expect(find.text('5.00 км'), findsOneWidget);
  });

  testWidgets('вне сегмента «путь до клиента» всё в одну строку',
      (tester) async {
    await tester.pumpWidget(const _Harness(showBypassTab: false));

    final pause =
        tester.getCenter(find.byKey(const ValueKey('pause_button'))).dy;
    final chip =
        tester.getCenter(find.byKey(const ValueKey('gps_mode_chip'))).dy;
    final distance = tester.getCenter(find.text('5.00 км')).dy;

    expect(pause, moreOrLessEquals(chip, epsilon: 1.0));
    expect(distance, moreOrLessEquals(chip, epsilon: 1.0));
  });

  testWidgets('сегмент «путь до клиента»: табы выше строки с чипами и паузой',
      (tester) async {
    await tester.pumpWidget(const _Harness());

    expect(find.byKey(const ValueKey('pause_button')), findsOneWidget);
    expect(find.text('Режим пробега'), findsNothing);

    final tabBottom =
        tester.getBottomLeft(find.byKey(const ValueKey('mode_tab_normal'))).dy;
    final chipTop =
        tester.getTopLeft(find.byKey(const ValueKey('gps_mode_chip'))).dy;
    expect(chipTop, greaterThan(tabBottom));
  });

  testWidgets('нажатие на паузу вызывает onTogglePause', (tester) async {
    var paused = 0;
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: GpsControl(
          useGps: true,
          distance: 0,
          gpsDistance: 0,
          isPaused: false,
          useBypass: false,
          paidDistanceInput: 0,
          onToggleGpsMode: () {},
          onManualDistanceChanged: (_) {},
          onTogglePause: () => paused++,
          onToggleBypass: () {},
          onPaidDistanceChanged: (_) {},
        ),
      ),
    ));

    await tester.tap(find.byKey(const ValueKey('pause_button')));
    await tester.pump();
    expect(paused, 1);
  });
}
