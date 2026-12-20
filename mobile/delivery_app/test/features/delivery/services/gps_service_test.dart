import 'dart:async';

import 'package:delivery_app/features/delivery/services/gps_service.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:geolocator/geolocator.dart';

Position _position({
  required double latitude,
  double longitude = 0.0,
  DateTime? timestamp,
  double accuracy = 5.0,
}) {
  return Position(
    latitude: latitude,
    longitude: longitude,
    timestamp: timestamp ?? DateTime.now(),
    accuracy: accuracy,
    altitude: 0.0,
    altitudeAccuracy: 0.0,
    heading: 0.0,
    headingAccuracy: 0.0,
    speed: 0.0,
    speedAccuracy: 0.0,
  );
}

void main() {
  // 0.001 градуса широты = 1 метр (упрощённый расчёт для теста).
  double fakeDistance(double lat1, double lon1, double lat2, double lon2) =>
      (lat2 - lat1).abs() * 1000;

  late List<StreamController<Position>> controllers;
  late List<double> streamValues;
  late List<double> deltas;
  StreamSubscription<double>? streamSubscription;

  StreamController<Position> newController() {
    final controller = StreamController<Position>.broadcast();
    controllers.add(controller);
    return controller;
  }

  GpsService createService({
    required PositionStreamFactory positionStreamFactory,
    DistanceBetween? distanceBetween,
  }) {
    final gps = GpsService.forTesting(
      positionStreamFactory: positionStreamFactory,
      distanceBetween: distanceBetween ?? fakeDistance,
    );
    gps.setOnDistanceUpdate((deltaKm, isPaid) => deltas.add(deltaKm));
    streamSubscription = gps.distanceStream.listen(streamValues.add);
    return gps;
  }

  setUp(() {
    controllers = [];
    streamValues = [];
    deltas = [];
    streamSubscription = null;
  });

  tearDown(() async {
    await streamSubscription?.cancel();
    for (final controller in controllers) {
      if (!controller.isClosed) {
        await controller.close();
      }
    }
  });

  test('накапливает пробег из потока позиций и отдаёт дельту в колбэк', () async {
    final controller = newController();
    final gps = createService(positionStreamFactory: (_) => controller.stream);

    gps.startTracking();
    controller.add(_position(latitude: 0.000)); // первая точка — якорь
    await pumpEventQueue();
    controller.add(_position(latitude: 0.050)); // +50 м
    await pumpEventQueue();

    expect(gps.currentDistance, closeTo(0.05, 1e-9));
    expect(streamValues.last, closeTo(0.05, 1e-9));
    expect(deltas, hasLength(1));
    expect(deltas.single, closeTo(0.05, 1e-9));

    gps.stopTracking();
  });

  test('resetDistance обнуляет пробег и точку отсчёта', () async {
    final controller = newController();
    final gps = createService(positionStreamFactory: (_) => controller.stream);

    gps.startTracking();
    controller.add(_position(latitude: 0.000));
    await pumpEventQueue();
    controller.add(_position(latitude: 0.050));
    await pumpEventQueue();
    expect(gps.currentDistance, closeTo(0.05, 1e-9));

    gps.resetDistance();
    await pumpEventQueue();
    expect(gps.currentDistance, 0.0);
    expect(streamValues.last, 0.0);

    // После сброса первая точка становится новым якорем.
    controller.add(_position(latitude: 1.000));
    await pumpEventQueue();
    expect(gps.currentDistance, 0.0);

    controller.add(_position(latitude: 1.050));
    await pumpEventQueue();
    expect(gps.currentDistance, closeTo(0.05, 1e-9));

    gps.stopTracking();
  });

  test('устаревшие и неточные позиции игнорируются', () async {
    final controller = newController();
    final gps = createService(positionStreamFactory: (_) => controller.stream);

    gps.startTracking();
    controller.add(_position(
      latitude: 0.100,
      timestamp: DateTime.now().subtract(const Duration(minutes: 5)),
    ));
    controller.add(_position(latitude: 0.200, accuracy: 300.0));
    await pumpEventQueue();
    expect(gps.currentDistance, 0.0);
    expect(deltas, isEmpty);

    // Первая валидная точка становится якорем, а не добавляет расстояние.
    controller.add(_position(latitude: 0.300));
    await pumpEventQueue();
    expect(gps.currentDistance, 0.0);

    controller.add(_position(latitude: 0.350));
    await pumpEventQueue();
    expect(gps.currentDistance, closeTo(0.05, 1e-9));

    gps.stopTracking();
  });

  test('слишком маленький шаг не сдвигает точку отсчёта', () async {
    final controller = newController();
    final gps = createService(positionStreamFactory: (_) => controller.stream);

    gps.startTracking();
    controller.add(_position(latitude: 0.300));
    await pumpEventQueue();

    controller.add(_position(latitude: 0.30005)); // 0.05 м < 0.1 м
    await pumpEventQueue();
    expect(gps.currentDistance, 0.0);

    // 0.15 м уже от исходного якоря — принимается.
    controller.add(_position(latitude: 0.30015));
    await pumpEventQueue();
    expect(gps.currentDistance, closeTo(0.00015, 1e-9));

    gps.stopTracking();
  });

  test('скачок больше 100 м не замораживает счётчик', () async {
    final controller = newController();
    final gps = createService(positionStreamFactory: (_) => controller.stream);

    gps.startTracking();
    controller.add(_position(latitude: 0.000));
    await pumpEventQueue();
    controller.add(_position(latitude: 0.050)); // +50 м
    await pumpEventQueue();
    expect(gps.currentDistance, closeTo(0.05, 1e-9));

    // Прыжок на 200 м: позиция должна стать новой точкой отсчёта,
    // иначе все следующие шаги будут сравниваться со старым якорем.
    controller.add(_position(latitude: 0.250));
    await pumpEventQueue();
    expect(gps.currentDistance, closeTo(0.05, 1e-9));

    controller.add(_position(latitude: 0.300)); // +50 м от новой точки
    await pumpEventQueue();
    expect(gps.currentDistance, closeTo(0.10, 1e-9));

    gps.stopTracking();
  });

  test('ошибка потока не блокирует повторный startTracking', () async {
    final first = newController();
    final second = newController();
    var calls = 0;
    final gps = createService(positionStreamFactory: (_) {
      calls++;
      return calls == 1 ? first.stream : second.stream;
    });

    gps.startTracking();
    first.addError(Exception('boom'));
    await pumpEventQueue();

    gps.startTracking();
    expect(calls, 2);

    second.add(_position(latitude: 0.000));
    await pumpEventQueue();
    second.add(_position(latitude: 0.050));
    await pumpEventQueue();
    expect(gps.currentDistance, closeTo(0.05, 1e-9));

    gps.stopTracking();
  });

  test('завершение потока не блокирует повторный startTracking', () async {
    final first = newController();
    final second = newController();
    var calls = 0;
    final gps = createService(positionStreamFactory: (_) {
      calls++;
      return calls == 1 ? first.stream : second.stream;
    });

    gps.startTracking();
    await first.close();
    await pumpEventQueue();

    gps.startTracking();
    expect(calls, 2);

    second.add(_position(latitude: 0.000));
    await pumpEventQueue();
    second.add(_position(latitude: 0.050));
    await pumpEventQueue();
    expect(gps.currentDistance, closeTo(0.05, 1e-9));

    gps.stopTracking();
  });

  test('stopTracking затем startTracking снова считает пробег', () async {
    final first = newController();
    final second = newController();
    var calls = 0;
    final gps = createService(positionStreamFactory: (_) {
      calls++;
      return calls == 1 ? first.stream : second.stream;
    });

    gps.startTracking();
    first.add(_position(latitude: 0.000));
    await pumpEventQueue();
    first.add(_position(latitude: 0.050));
    await pumpEventQueue();
    expect(gps.currentDistance, closeTo(0.05, 1e-9));

    gps.stopTracking();
    expect(gps.currentDistance, 0.0);

    gps.startTracking();
    expect(calls, 2);

    second.add(_position(latitude: 0.000));
    await pumpEventQueue();
    second.add(_position(latitude: 0.050));
    await pumpEventQueue();
    expect(gps.currentDistance, closeTo(0.05, 1e-9));

    gps.stopTracking();
  });
}
