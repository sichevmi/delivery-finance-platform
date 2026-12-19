import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:delivery_app/logger.dart';
import 'package:delivery_app/core/services/api_service.dart';
import 'package:delivery_app/features/delivery/domain/trip_finance.dart';
import 'package:delivery_app/features/delivery/models/delivery.dart';
import 'package:delivery_app/features/delivery/services/geocoder_service.dart';
import 'package:delivery_app/features/delivery/ui/widgets/segment_progress.dart';
import 'package:delivery_app/features/delivery/ui/widgets/order_card.dart';
import 'package:delivery_app/features/delivery/ui/widgets/gps_control.dart';
import 'package:delivery_app/features/delivery/ui/widgets/segment_content.dart';
import 'package:delivery_app/features/delivery/ui/widgets/action_buttons.dart';
import 'order_summary_screen.dart';
import 'package:delivery_app/features/delivery/providers/pricing_provider.dart';
import 'package:delivery_app/features/delivery/providers/settings_provider.dart';
import 'package:delivery_app/features/delivery/providers/shift_provider.dart';
import 'package:delivery_app/features/delivery/providers/daily_stats_provider.dart';
import 'package:delivery_app/features/delivery/providers/gps_provider.dart';
import 'package:delivery_app/features/delivery/services/gps_service.dart';
import 'package:delivery_app/features/delivery/models/pricing_config.dart';
import 'package:geolocator/geolocator.dart';
import 'package:flutter/foundation.dart' show kIsWeb;

// ===== ЛОКАЛЬНОЕ СОСТОЯНИЕ =====
class _OrderRouteState {
  final int currentSegment;
  final int deliveryNumber;
  final double coefficient;
  final double distance;
  final double gpsDistance;
  final double? weight;
  final String? shopAddress;
  final String? clientAddress;
  final String? apartment;
  final bool isPrivateHouse;
  final bool useGps;
  final bool useBypass; // <-- НОВОЕ
  final double paidDistanceInput; // <-- НОВОЕ
  final bool isPaused;
  final bool isWeightValid;
  final bool isApartmentValid;
  final List<Delivery> completedDeliveries;
  final double totalAllDistance;
  final double totalCost;
  final double totalExpenses;
  final int totalTime;
  final bool showSummary;
  final bool shouldNavigateToHome;
  final int timeToShop;
  final double distanceToShop;
  final int timeReceiving;
  final int timeToClient;
  final double distanceToClient;
  final int timeDelivery;
  final DateTime? segmentStartTime;
  final DateTime? segmentEndTime;
  final Duration totalPauseDuration;
  final DateTime? pauseStartTime;
  final String? shopAddressForOrder;
  final bool isShopAddressManual;
  final String? manualShopAddress;
  final bool isClientAddressManual;
  final String? manualClientAddress;
  final bool showManualShopInput;
  final bool showManualClientInput;
  final double tip;

  _OrderRouteState({
    this.currentSegment = 0,
    this.deliveryNumber = 1,
    this.coefficient = 1.0,
    this.distance = 0.0,
    this.gpsDistance = 0.0,
    this.weight,
    this.shopAddress,
    this.clientAddress,
    this.apartment,
    this.isPrivateHouse = false,
    this.useGps = true,
    this.useBypass = false,
    this.paidDistanceInput = 0.0,
    this.isPaused = false,
    this.isWeightValid = false,
    this.isApartmentValid = false,
    this.completedDeliveries = const [],
    this.totalAllDistance = 0.0,
    this.totalCost = 0.0,
    this.totalExpenses = 0.0,
    this.totalTime = 0,
    this.showSummary = false,
    this.shouldNavigateToHome = false,
    this.timeToShop = 0,
    this.distanceToShop = 0.0,
    this.timeReceiving = 0,
    this.timeToClient = 0,
    this.distanceToClient = 0.0,
    this.timeDelivery = 0,
    this.segmentStartTime,
    this.segmentEndTime,
    this.totalPauseDuration = Duration.zero,
    this.pauseStartTime,
    this.shopAddressForOrder,
    this.isShopAddressManual = false,
    this.manualShopAddress,
    this.isClientAddressManual = false,
    this.manualClientAddress,
    this.showManualShopInput = false,
    this.showManualClientInput = false,
    this.tip = 0.0,
  });

  _OrderRouteState copyWith({
    int? currentSegment,
    int? deliveryNumber,
    double? coefficient,
    double? distance,
    double? gpsDistance,
    double? weight,
    String? shopAddress,
    String? clientAddress,
    String? apartment,
    bool? isPrivateHouse,
    bool? useGps,
    bool? useBypass,
    double? paidDistanceInput,
    bool? isPaused,
    bool? isWeightValid,
    bool? isApartmentValid,
    List<Delivery>? completedDeliveries,
    double? totalAllDistance,
    double? totalCost,
    double? totalExpenses,
    int? totalTime,
    bool? showSummary,
    bool? shouldNavigateToHome,
    int? timeToShop,
    double? distanceToShop,
    int? timeReceiving,
    int? timeToClient,
    double? distanceToClient,
    int? timeDelivery,
    DateTime? segmentStartTime,
    DateTime? segmentEndTime,
    Duration? totalPauseDuration,
    DateTime? pauseStartTime,
    String? shopAddressForOrder,
    bool? isShopAddressManual,
    String? manualShopAddress,
    bool? isClientAddressManual,
    String? manualClientAddress,
    bool? showManualShopInput,
    bool? showManualClientInput,
    double? tip,
  }) {
    return _OrderRouteState(
      currentSegment: currentSegment ?? this.currentSegment,
      deliveryNumber: deliveryNumber ?? this.deliveryNumber,
      coefficient: coefficient ?? this.coefficient,
      distance: distance ?? this.distance,
      gpsDistance: gpsDistance ?? this.gpsDistance,
      weight: weight ?? this.weight,
      shopAddress: shopAddress ?? this.shopAddress,
      clientAddress: clientAddress ?? this.clientAddress,
      apartment: apartment ?? this.apartment,
      isPrivateHouse: isPrivateHouse ?? this.isPrivateHouse,
      useGps: useGps ?? this.useGps,
      useBypass: useBypass ?? this.useBypass,
      paidDistanceInput: paidDistanceInput ?? this.paidDistanceInput,
      isPaused: isPaused ?? this.isPaused,
      isWeightValid: isWeightValid ?? this.isWeightValid,
      isApartmentValid: isApartmentValid ?? this.isApartmentValid,
      completedDeliveries: completedDeliveries ?? this.completedDeliveries,
      totalAllDistance: totalAllDistance ?? this.totalAllDistance,
      totalCost: totalCost ?? this.totalCost,
      totalExpenses: totalExpenses ?? this.totalExpenses,
      totalTime: totalTime ?? this.totalTime,
      showSummary: showSummary ?? this.showSummary,
      shouldNavigateToHome: shouldNavigateToHome ?? this.shouldNavigateToHome,
      timeToShop: timeToShop ?? this.timeToShop,
      distanceToShop: distanceToShop ?? this.distanceToShop,
      timeReceiving: timeReceiving ?? this.timeReceiving,
      timeToClient: timeToClient ?? this.timeToClient,
      distanceToClient: distanceToClient ?? this.distanceToClient,
      timeDelivery: timeDelivery ?? this.timeDelivery,
      segmentStartTime: segmentStartTime ?? this.segmentStartTime,
      segmentEndTime: segmentEndTime ?? this.segmentEndTime,
      totalPauseDuration: totalPauseDuration ?? this.totalPauseDuration,
      pauseStartTime: pauseStartTime ?? this.pauseStartTime,
      shopAddressForOrder: shopAddressForOrder ?? this.shopAddressForOrder,
      isShopAddressManual: isShopAddressManual ?? this.isShopAddressManual,
      manualShopAddress: manualShopAddress ?? this.manualShopAddress,
      isClientAddressManual:
          isClientAddressManual ?? this.isClientAddressManual,
      manualClientAddress: manualClientAddress ?? this.manualClientAddress,
      showManualShopInput: showManualShopInput ?? this.showManualShopInput,
      showManualClientInput:
          showManualClientInput ?? this.showManualClientInput,
      tip: tip ?? this.tip,
    );
  }
}

// ===== ОСНОВНОЙ ЭКРАН =====
class OrderRouteScreen extends ConsumerStatefulWidget {
  final String serviceName;
  final double coefficient;
  final int segmentIndex;

  const OrderRouteScreen({
    super.key,
    required this.serviceName,
    required this.coefficient,
    this.segmentIndex = 0,
  });

  @override
  ConsumerState<OrderRouteScreen> createState() => _OrderRouteScreenState();
}

class _OrderRouteScreenState extends ConsumerState<OrderRouteScreen> {
  _OrderRouteState _state = _OrderRouteState();
  bool _isSummaryShown = false;
  bool _isProcessing = false;
  late GpsService _gpsService;
  StreamSubscription<double>? _gpsSubscription;

  final TextEditingController _shopAddressController = TextEditingController();
  final TextEditingController _clientAddressController =
      TextEditingController();

  @override
  void initState() {
    super.initState();
    logMessage('🟢 OrderRouteScreen.initState()');

    _gpsService = ref.read(gpsServiceProvider);

    WidgetsBinding.instance.addPostFrameCallback((_) {
      _initOrderRoute();
      ref.read(shiftProvider.notifier).startOrder();

      _gpsSubscription = _gpsService.distanceStream.listen((distance) {
        if (mounted) {
          setState(() {
            _state = _state.copyWith(gpsDistance: distance);
            if (_state.useGps) {
              _state = _state.copyWith(distance: distance);
            }
          });
        }
      });
    });
  }

  @override
  void dispose() {
    _gpsSubscription?.cancel();
    _shopAddressController.dispose();
    _clientAddressController.dispose();
    super.dispose();
  }

  void _initOrderRoute() {
    logMessage('🟢 OrderRouteScreen._initOrderRoute()');
    setState(() {
      _state = _OrderRouteState(
        coefficient: widget.coefficient,
        currentSegment: widget.segmentIndex,
        deliveryNumber: 1,
        useGps: true,
        useBypass: false,
        paidDistanceInput: 0.0,
        distance: 0.0,
        gpsDistance: 0.0,
      );
    });
    _gpsService.resetDistance();
    _startSegment();
  }

  void _startSegment() {
    logMessage('🟢 _startSegment() сегмент ${_state.currentSegment}');
    setState(() {
      _state = _state.copyWith(
        segmentStartTime: DateTime.now(),
        segmentEndTime: null,
        totalPauseDuration: Duration.zero,
        isPaused: false,
        pauseStartTime: null,
        distance: 0.0,
        gpsDistance: 0.0,
        useGps: true,
        useBypass: false,
        paidDistanceInput: 0.0,
      );
    });
    _gpsService.resetDistance();
  }

  int _getSegmentTime() {
    if (_state.segmentStartTime == null) return 0;
    final endTime = _state.segmentEndTime ?? DateTime.now();
    final rawDuration = endTime.difference(_state.segmentStartTime!);
    final result = rawDuration - _state.totalPauseDuration;
    return result.inSeconds.clamp(0, 86400).toInt();
  }

  double _getDistance() {
    // Фактический пробег (для расходов) зависит только от подрежима GPS/Вручную
    // и не зависит от выбранного таба «Объезд».
    return _state.useGps ? _state.gpsDistance : _state.distance;
  }

  void _saveCurrentSegmentData() {
    final time = _getSegmentTime();
    final distance = _getDistance();
    logMessage('📊 Сохраняем сегмент ${_state.currentSegment}: '
        'time=$time сек, distance=$distance км, '
        'useBypass=${_state.useBypass}, paidInput=${_state.paidDistanceInput}');
    setState(() {
      switch (_state.currentSegment) {
        case 0:
          _state = _state.copyWith(timeToShop: time, distanceToShop: distance);
          break;
        case 1:
          _state = _state.copyWith(timeReceiving: time);
          break;
        case 2:
          _state = _state.copyWith(
            timeToClient: time,
            distanceToClient: distance,
          );
          break;
        case 3:
          _state = _state.copyWith(timeDelivery: time);
          break;
      }
    });
  }

  void _updateTip(double value) {
    setState(() {
      _state = _state.copyWith(tip: value);
    });
  }

  // ===== ГЕОКОДИНГ (без изменений) =====

  void _retryGeocode() async {
    if (_isProcessing) return;
    _isProcessing = true;
    final pos = await _getCurrentPosition();
    if (!mounted) {
      _isProcessing = false;
      return;
    }
    String? addr;
    if (pos != null) {
      addr = await GeocoderService.reverseGeocode(
        pos.latitude,
        pos.longitude,
        onLog: (msg) => logMessage(msg, category: 'GEO'),
      );
    }
    final shopAddr = addr ?? 'Адрес не определён';
    setState(() {
      _state = _state.copyWith(
        shopAddress: shopAddr,
        shopAddressForOrder: shopAddr,
        isShopAddressManual: false,
        manualShopAddress: null,
        showManualShopInput: false,
      );
      if (shopAddr != 'Адрес не определён') {
        _state = _state.copyWith(currentSegment: 1);
        _startSegment();
      } else {
        _state = _state.copyWith(showManualShopInput: true);
      }
    });
    _isProcessing = false;
  }

  void _onManualShopAddressChanged(String value) {
    setState(() {
      _state = _state.copyWith(manualShopAddress: value);
    });
  }

  void _onManualShopAddressConfirm() {
    final address = _shopAddressController.text.trim();
    if (address.isEmpty) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
              content: Text('Введите адрес магазина'),
              backgroundColor: Colors.orange),
        );
      }
      return;
    }
    setState(() {
      _state = _state.copyWith(
        shopAddress: address,
        shopAddressForOrder: address,
        isShopAddressManual: true,
        manualShopAddress: null,
        showManualShopInput: false,
        currentSegment: 1,
      );
    });
    _shopAddressController.clear();
    _startSegment();
  }

  void _retryClientGeocode() async {
    if (_isProcessing) return;
    _isProcessing = true;
    final pos = await _getCurrentPosition();
    if (!mounted) {
      _isProcessing = false;
      return;
    }
    String? addr;
    if (pos != null) {
      addr = await GeocoderService.reverseGeocode(
        pos.latitude,
        pos.longitude,
        onLog: (msg) => logMessage(msg, category: 'GEO'),
      );
    }
    final clientAddr = addr ?? 'Адрес не определён';
    setState(() {
      _state = _state.copyWith(
        clientAddress: clientAddr,
        isClientAddressManual: false,
        manualClientAddress: null,
        showManualClientInput: false,
      );
      if (clientAddr != 'Адрес не определён') {
        _state = _state.copyWith(currentSegment: 3);
        _startSegment();
      } else {
        _state = _state.copyWith(showManualClientInput: true);
      }
    });
    _isProcessing = false;
  }

  void _onManualClientAddressChanged(String value) {
    setState(() {
      _state = _state.copyWith(manualClientAddress: value);
    });
  }

  void _onManualClientAddressConfirm() {
    final address = _clientAddressController.text.trim();
    if (address.isEmpty) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
              content: Text('Введите адрес клиента'),
              backgroundColor: Colors.orange),
        );
      }
      return;
    }
    setState(() {
      _state = _state.copyWith(
        clientAddress: address,
        isClientAddressManual: true,
        manualClientAddress: null,
        showManualClientInput: false,
        currentSegment: 3,
      );
    });
    _clientAddressController.clear();
    _startSegment();
  }

  // ===== ОСНОВНОЕ ДЕЙСТВИЕ =====

  Future<void> _handleMainAction() async {
    if (_isProcessing) return;

    // Режим «Объезд»: без платного пробега по системе заказчика
    // завершать доставку нельзя — показываем подсказку
    if (_state.currentSegment == 3 &&
        _state.useBypass &&
        _state.paidDistanceInput <= 0) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Режим «Объезд»: введите пробег по системе заказчика'),
          backgroundColor: Colors.orange,
        ),
      );
      return;
    }

    _isProcessing = true;

    final end = DateTime.now();
    if (_state.isPaused && _state.pauseStartTime != null) {
      final added = end.difference(_state.pauseStartTime!);
      setState(() {
        _state = _state.copyWith(
          totalPauseDuration: _state.totalPauseDuration + added,
          pauseStartTime: null,
          isPaused: false,
        );
      });
    }
    setState(() {
      _state = _state.copyWith(segmentEndTime: end);
    });
    _saveCurrentSegmentData();

    switch (_state.currentSegment) {
      case 0:
        final pos = await _getCurrentPosition();
        if (!mounted) {
          _isProcessing = false;
          return;
        }
        String? addr;
        if (pos != null) {
          addr = await GeocoderService.reverseGeocode(
            pos.latitude,
            pos.longitude,
            onLog: (msg) => logMessage(msg, category: 'GEO'),
          );
        }
        final shopAddr = addr ?? 'Адрес не определён';
        if (shopAddr == 'Адрес не определён') {
          setState(() {
            _state = _state.copyWith(
              shopAddress: shopAddr,
              shopAddressForOrder: null,
              showManualShopInput: true,
            );
          });
        } else {
          setState(() {
            _state = _state.copyWith(
              shopAddress: shopAddr,
              shopAddressForOrder: shopAddr,
              showManualShopInput: false,
              currentSegment: 1,
            );
          });
          _startSegment();
        }
        _isProcessing = false;
        break;

      case 1:
        if (_state.weight == null || _state.weight! <= 0) {
          _isProcessing = false;
          return;
        }
        setState(() {
          _state = _state.copyWith(
            clientAddress: 'Адрес клиента будет определён позже',
            currentSegment: 2,
          );
        });
        _startSegment();
        _isProcessing = false;
        break;

      case 2:
        final posClient = await _getCurrentPosition();
        if (!mounted) {
          _isProcessing = false;
          return;
        }
        String? clientAddr;
        if (posClient != null) {
          clientAddr = await GeocoderService.reverseGeocode(
            posClient.latitude,
            posClient.longitude,
            onLog: (msg) => logMessage(msg, category: 'GEO'),
          );
        }
        final clientAddress = clientAddr ?? 'Адрес не определён';
        if (clientAddress == 'Адрес не определён') {
          setState(() {
            _state = _state.copyWith(
              clientAddress: clientAddress,
              showManualClientInput: true,
            );
          });
        } else {
          setState(() {
            _state = _state.copyWith(
              clientAddress: clientAddress,
              showManualClientInput: false,
              currentSegment: 3,
            );
          });
          _startSegment();
        }
        _isProcessing = false;
        break;

      case 3:
        await _completeDelivery();
        _isProcessing = false;
        if (mounted) {
          setState(() {
            _state = _state.copyWith(showSummary: true);
          });
        }
        break;
    }
  }

  Future<Position?> _getCurrentPosition() async {
    try {
      if (kIsWeb) {
        return await Geolocator.getCurrentPosition(
          desiredAccuracy: LocationAccuracy.bestForNavigation,
        ).timeout(const Duration(seconds: 15));
      }
      final lastPosition = await Geolocator.getLastKnownPosition();
      if (lastPosition != null) return lastPosition;
      return await Geolocator.getCurrentPosition(
        desiredAccuracy: LocationAccuracy.bestForNavigation,
      ).timeout(const Duration(seconds: 15));
    } catch (e) {
      logMessage('❌ Ошибка получения позиции: $e', category: 'GPS');
      return null;
    }
  }

  Future<void> _completeDelivery() async {
    if (_state.completedDeliveries
        .any((d) => d.number == _state.deliveryNumber)) {
      return;
    }

    String apartment = _state.apartment?.trim() ?? '';
    if (!_state.isPrivateHouse && apartment.isEmpty) {
      _isProcessing = false;
      return;
    }
    if (_state.isPrivateHouse) apartment = 'частный дом (1)';

    // ===== ВАЖНО: Фактический и платный пробег =====
    final actualDistance = _state.distanceToClient;
    final paidDistance = _state.useBypass
        ? TripFinance.paidDistance(
            actualDistance: actualDistance,
            paidDistance: _state.paidDistanceInput,
          )
        : actualDistance;

    final delivery = Delivery(
      id: 0,
      number: _state.deliveryNumber,
      clientAddress: _state.clientAddress ?? 'Неизвестный адрес',
      apartment: apartment,
      weight: _state.weight ?? 0.0,
      timeToShop: _state.timeToShop,
      distanceToShop: _state.distanceToShop,
      timeReceiving: _state.timeReceiving,
      timeToClient: _state.timeToClient,
      distanceToClient: actualDistance,
      paidDistanceToClient: paidDistance,
      timeDelivery: _state.timeDelivery,
      tip: _state.tip,
    );

    final updatedList = List<Delivery>.from(_state.completedDeliveries)
      ..add(delivery);

    setState(() {
      _state = _state.copyWith(completedDeliveries: updatedList);
    });
  }

  void _toggleGpsMode() {
    // Переключение подрежима фактического пробега (GPS / Вручную) внутри
    // активного таба. Таб «Объезд» и введённый платный пробег не сбрасываются.
    setState(() {
      final newUseGps = !_state.useGps;
      _state = _state.copyWith(
        useGps: newUseGps,
        distance: newUseGps ? _state.gpsDistance : _state.distance,
      );
    });
  }

  void _toggleBypass() {
    // Переключение таба «Обычный» / «Объезд».
    // При включении объезда фактический пробег по умолчанию считается по GPS.
    setState(() {
      final newValue = !_state.useBypass;
      _state = _state.copyWith(
        useBypass: newValue,
        useGps: newValue ? true : _state.useGps,
        distance: newValue ? _state.gpsDistance : _state.distance,
      );
    });
  }

  void _updatePaidDistance(double value) {
    setState(() {
      _state = _state.copyWith(paidDistanceInput: value);
    });
  }

  void _togglePause() {
    if (_state.isPaused) {
      final now = DateTime.now();
      if (_state.pauseStartTime != null) {
        final added = now.difference(_state.pauseStartTime!);
        setState(() {
          _state = _state.copyWith(
            totalPauseDuration: _state.totalPauseDuration + added,
            pauseStartTime: null,
            isPaused: false,
          );
        });
      }
    } else {
      setState(() {
        _state = _state.copyWith(
          pauseStartTime: DateTime.now(),
          isPaused: true,
        );
      });
    }
  }

  void _updateWeight(double value) {
    setState(() {
      _state = _state.copyWith(weight: value, isWeightValid: value > 0);
    });
  }

  void _updateApartment(String value) {
    setState(() {
      _state = _state.copyWith(
        apartment: value,
        isApartmentValid: value.trim().isNotEmpty || _state.isPrivateHouse,
      );
    });
  }

  void _togglePrivateHouse(bool value) {
    setState(() {
      _state = _state.copyWith(
        isPrivateHouse: value,
        apartment: value ? '1' : '',
        isApartmentValid: value,
      );
    });
  }

  void _addDelivery() {
    final alreadyExists = _state.completedDeliveries
        .any((d) => d.number == _state.deliveryNumber);

    List<Delivery> newCompletedDeliveries =
        List.from(_state.completedDeliveries);

    if (!alreadyExists &&
        _state.clientAddress != null &&
        _state.clientAddress != 'Адрес клиента будет определён позже') {
      final actualDistance = _state.distanceToClient;
      final paidDistance = _state.useBypass
          ? TripFinance.paidDistance(
              actualDistance: actualDistance,
              paidDistance: _state.paidDistanceInput,
            )
          : actualDistance;
      final currentDelivery = Delivery(
        id: 0,
        number: _state.deliveryNumber,
        clientAddress: _state.clientAddress ?? 'Неизвестный адрес',
        apartment: _state.apartment ?? '',
        weight: _state.weight ?? 0.0,
        timeToShop: _state.timeToShop,
        distanceToShop: _state.distanceToShop,
        timeReceiving: _state.timeReceiving,
        timeToClient: _state.timeToClient,
        distanceToClient: actualDistance,
        paidDistanceToClient: paidDistance,
        timeDelivery: _state.timeDelivery,
        tip: _state.tip,
      );
      newCompletedDeliveries.add(currentDelivery);
    }

    _isSummaryShown = false;

    setState(() {
      _state = _state.copyWith(
        completedDeliveries: newCompletedDeliveries,
        deliveryNumber: _state.deliveryNumber + 1,
        currentSegment: 2,
        weight: null,
        apartment: null,
        isWeightValid: false,
        isApartmentValid: false,
        isPrivateHouse: false,
        distance: 0.0,
        gpsDistance: 0.0,
        showSummary: false,
        useGps: true,
        useBypass: false,
        paidDistanceInput: 0.0,
        timeToShop: 0,
        distanceToShop: 0.0,
        timeReceiving: 0,
        timeToClient: 0,
        distanceToClient: 0.0,
        timeDelivery: 0,
        clientAddress: 'Адрес клиента будет определён позже',
        showManualShopInput: false,
        showManualClientInput: false,
        tip: 0.0,
      );
    });

    _gpsService.resetDistance();
    _startSegment();
  }

  // ===== ОТМЕНА =====

  Future<void> _cancelOrder() async {
    if (_state.currentSegment == 0) {
      final shouldCancel = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          backgroundColor: const Color(0xFF1E1E1E),
          title: const Text('Отмена заказа',
              style: TextStyle(color: Colors.white)),
          content: const Text(
            'Заказ отменён. Мы учтём пройденный километраж до магазина как расходы.',
            style: TextStyle(color: Color(0xFFB0B0B0)),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Остаться',
                  style: TextStyle(color: Color(0xFF888888))),
            ),
            ElevatedButton(
              onPressed: () => Navigator.pop(context, true),
              style: ElevatedButton.styleFrom(backgroundColor: Colors.red),
              child: const Text('Отменить заказ',
                  style: TextStyle(color: Colors.white)),
            ),
          ],
        ),
      );
      if (shouldCancel == true && mounted) {
        await _showCancelSummary();
      }
      return;
    }

    final shouldCancel = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: const Color(0xFF1E1E1E),
        title:
            const Text('Отмена заказа', style: TextStyle(color: Colors.white)),
        content: const Text(
          'Вы уверены, что хотите отменить заказ?',
          style: TextStyle(color: Color(0xFFB0B0B0)),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child:
                const Text('Нет', style: TextStyle(color: Color(0xFF888888))),
          ),
          ElevatedButton(
            onPressed: () => Navigator.pop(context, true),
            style: ElevatedButton.styleFrom(backgroundColor: Colors.red),
            child:
                const Text('Отменить', style: TextStyle(color: Colors.white)),
          ),
        ],
      ),
    );

    if (shouldCancel == true && mounted) {
      _gpsSubscription?.cancel();
      ref.read(shiftProvider.notifier).cancelOrder();
      if (mounted) Navigator.of(context).pop();
    }
  }

  Future<void> _showCancelSummary() async {
    if (_isProcessing) return;
    _isProcessing = true;

    final end = DateTime.now();
    setState(() => _state = _state.copyWith(segmentEndTime: end));
    _saveCurrentSegmentData();

    final settings = ref.read(settingsProvider);
    final fuelCostPerKm = (settings.fuelConsumption / 100) * settings.fuelPrice;
    final totalCostPerKm = fuelCostPerKm + settings.repairCost;

    final distanceToShop = _getDistance();
    final totalDistance = distanceToShop;
    final totalExpenses = _roundToTwo(totalDistance * totalCostPerKm);
    const orderCost = 0.0;
    final netProfit = _roundToTwo(orderCost - totalExpenses);
    final totalTime = _getSegmentTime();

    final shiftNotifier = ref.read(shiftProvider.notifier);
    shiftNotifier.finishOrder(
      paidDistance: totalDistance,
      income: orderCost,
      expenses: totalExpenses,
      orderDuration: Duration(seconds: totalTime),
    );

    final cancelDelivery = Delivery(
      id: 0,
      number: 1,
      clientAddress: 'Заказ отменён',
      apartment: '',
      weight: 0,
      timeToShop: totalTime,
      distanceToShop: distanceToShop,
      timeReceiving: 0,
      timeToClient: 0,
      distanceToClient: 0,
      paidDistanceToClient: 0,
      timeDelivery: 0,
      tip: 0,
    );

    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => OrderSummaryScreen(
          serviceName: 'Отмена заказа',
          coefficient: _state.coefficient,
          deliveries: [cancelDelivery],
          totalCost: orderCost,
          totalTime: totalTime,
          totalDistance: totalDistance,
          shopAddress: _state.shopAddressForOrder,
          totalExpensesOverride: totalExpenses,
          netProfitOverride: netProfit,
          totalPaidDistanceOverride: 0.0,
        ),
      ),
    ).then((_) async {
      if (!mounted) {
        _isProcessing = false;
        return;
      }
      try {
        final apiService = ApiService();
        await apiService.createOrder({
          'serviceName': 'Отмена заказа',
          'coefficient': _state.coefficient,
          'deliveryNumber': 1,
          'totalPaidDistance': totalDistance,
          'totalIncome': orderCost,
          'totalExpenses': totalExpenses,
          'netProfit': netProfit,
          'totalTimeSeconds': totalTime,
          'shopAddress': _state.shopAddressForOrder ?? '',
          'deliveries': [
            {
              'number': 1,
              'clientAddress': 'Заказ отменён',
              'apartment': '',
              'weight': 0,
              'timeToShop': totalTime,
              'distanceToShop': distanceToShop,
              'timeReceiving': 0,
              'timeToClient': 0,
              'distanceToClient': 0,
              'paidDistanceToClient': 0.0,
              'timeDelivery': 0,
              'tip': 0,
              'status': 'cancelled',
            }
          ],
        });
      } catch (e) {
        logMessage('❌ Ошибка создания заказа-отмены: $e', category: 'ORDER');
      }
      if (mounted) {
        setState(() => _state = _state.copyWith(shouldNavigateToHome: true));
      }
      _isProcessing = false;
    });
  }

  // ===== ВОЗВРАТ =====

  Future<void> _handleReturnToShop() async {
    final shouldReturn = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: const Color(0xFF1E1E1E),
        title: const Text('Возврат в магазин',
            style: TextStyle(color: Colors.white)),
        content: const Text(
          'Вы уверены, что хотите вернуть заказ в магазин?',
          style: TextStyle(color: Color(0xFFB0B0B0)),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Отменить',
                style: TextStyle(color: Color(0xFF888888))),
          ),
          ElevatedButton(
            onPressed: () => Navigator.pop(context, true),
            style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFF6C63FF)),
            child: const Text('Вернуть', style: TextStyle(color: Colors.white)),
          ),
        ],
      ),
    );

    if (shouldReturn != true || !mounted) return;
    _isProcessing = true;

    final settings = ref.read(settingsProvider);
    final fuelCostPerKm = (settings.fuelConsumption / 100) * settings.fuelPrice;
    final totalCostPerKm = fuelCostPerKm + settings.repairCost;

    final distanceToShop = _state.distanceToShop;
    final distanceToClient = _state.distanceToClient;
    final totalDistance = distanceToShop + distanceToClient;
    final totalExpenses = _roundToTwo(totalDistance * totalCostPerKm);
    const orderCost = 175.0;
    final netProfit = _roundToTwo(orderCost - totalExpenses);
    final totalTime = _calculateTotalTime();

    ref.read(shiftProvider.notifier).finishOrder(
          paidDistance: totalDistance,
          income: orderCost,
          expenses: totalExpenses,
          orderDuration: Duration(seconds: totalTime),
        );

    final returnDelivery = Delivery(
      id: 0,
      number: 1,
      clientAddress: _state.clientAddress ?? 'Возврат в магазин',
      apartment: '',
      weight: _state.weight ?? 0,
      timeToShop: _state.timeToShop,
      distanceToShop: distanceToShop,
      timeReceiving: _state.timeReceiving,
      timeToClient: _state.timeToClient,
      distanceToClient: distanceToClient,
      paidDistanceToClient: distanceToClient,
      timeDelivery: _state.timeDelivery,
      tip: 0,
    );

    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => OrderSummaryScreen(
          serviceName: 'Возврат в магазин',
          coefficient: _state.coefficient,
          deliveries: [returnDelivery],
          totalCost: orderCost,
          totalTime: totalTime,
          totalDistance: totalDistance,
          shopAddress: _state.shopAddressForOrder,
          totalExpensesOverride: totalExpenses,
          netProfitOverride: netProfit,
          totalPaidDistanceOverride: distanceToClient,
          isReturn: true,
        ),
      ),
    ).then((result) async {
      if (!mounted) {
        _isProcessing = false;
        return;
      }
      if (result == true) {
        _isProcessing = false;
        if (mounted) {
          setState(() => _state = _state.copyWith(shouldNavigateToHome: true));
        }
      } else {
        try {
          final apiService = ApiService();
          await apiService.createOrder({
            'serviceName': 'Возврат в магазин',
            'coefficient': _state.coefficient,
            'deliveryNumber': _state.deliveryNumber,
            'totalPaidDistance': totalDistance,
            'totalIncome': orderCost,
            'totalExpenses': totalExpenses,
            'netProfit': netProfit,
            'totalTimeSeconds': totalTime,
            'shopAddress': _state.shopAddressForOrder ?? '',
            'deliveries': [
              {
                'number': 1,
                'clientAddress': _state.clientAddress ?? 'Возврат в магазин',
                'apartment': '',
                'weight': _state.weight ?? 0,
                'timeToShop': _state.timeToShop,
                'distanceToShop': distanceToShop,
                'timeReceiving': _state.timeReceiving,
                'timeToClient': _state.timeToClient,
                'distanceToClient': distanceToClient,
                'paidDistanceToClient': distanceToClient,
                'timeDelivery': _state.timeDelivery,
                'tip': 0,
                'status': 'completed',
              }
            ],
          });
        } catch (e) {
          logMessage('❌ Ошибка создания заказа возврата: $e');
        }
        if (mounted) {
          setState(() => _state = _state.copyWith(shouldNavigateToHome: true));
        }
        _isProcessing = false;
      }
    });
  }

  // ===== ИТОГИ =====

  void _showSummary(BuildContext context) {
    if (_isProcessing) return;
    _isProcessing = true;

    final pricing = ref.read(pricingProvider);
    final settings = ref.read(settingsProvider);

    final totalTime = _calculateTotalTime();
    // Фактический пробег (магазин + до клиентов) — база для расходов
    final actualTotalDistance = _calculateTotalDistance();
    // Платный пробег до клиентов (км по системе заказчика) — база для дохода
    final paidClientDistance = _calculatePaidClientDistance();
    // Доход считается по платному пробегу
    final totalCost = _calculateTotalCost(pricing);

    // Расходы считаются по фактическому пробегу
    final totalExpenses = TripFinance.distanceExpenses(
      distance: actualTotalDistance,
      fuelConsumption: settings.fuelConsumption,
      fuelPrice: settings.fuelPrice,
      repairCost: settings.repairCost,
    );
    final netProfit = TripFinance.netProfit(
      income: totalCost,
      expenses: totalExpenses,
    );

    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => OrderSummaryScreen(
          serviceName: widget.serviceName,
          coefficient: _state.coefficient,
          deliveries: _state.completedDeliveries,
          totalCost: totalCost,
          totalTime: totalTime,
          totalDistance: actualTotalDistance,
          shopAddress: _state.shopAddressForOrder,
          totalExpensesOverride: totalExpenses,
          netProfitOverride: netProfit,
          totalPaidDistanceOverride: paidClientDistance,
        ),
      ),
    ).then((result) async {
      if (!mounted) {
        _isProcessing = false;
        return;
      }

      if (result == true) {
        _isProcessing = false;
        _addDelivery();
      } else {
        ref.read(shiftProvider.notifier).finishOrder(
              // В смену пишем фактический пробег (вариант 2.1)
              paidDistance: actualTotalDistance,
              income: totalCost,
              expenses: totalExpenses,
              orderDuration: Duration(seconds: totalTime),
            );
        if (mounted) {
          try {
            await ref.refreshStats();
          } catch (_) {}
        }
        try {
          final apiService = ApiService();
          await apiService.createOrder({
            'serviceName': widget.serviceName,
            'coefficient': _state.coefficient,
            'deliveryNumber': _state.deliveryNumber,
            'totalPaidDistance': actualTotalDistance,
            'totalIncome': totalCost,
            'totalExpenses': totalExpenses,
            'netProfit': netProfit,
            'totalTimeSeconds': totalTime,
            'shopAddress': _state.shopAddressForOrder ?? '',
            'deliveries': _state.completedDeliveries
                .map((d) => {
                      'number': d.number,
                      'clientAddress': d.clientAddress,
                      'apartment': d.apartment,
                      'weight': d.weight,
                      'timeToShop': d.timeToShop,
                      'distanceToShop': d.distanceToShop,
                      'timeReceiving': d.timeReceiving,
                      'timeToClient': d.timeToClient,
                      'distanceToClient': d.distanceToClient,
                      'paidDistanceToClient': d.paidDistanceToClient,
                      'timeDelivery': d.timeDelivery,
                      'tip': d.tip,
                      'status': d.status,
                    })
                .toList(),
          });
        } catch (e) {
          logMessage('❌ Ошибка создания заказа: $e');
        }
        if (mounted) {
          setState(() => _state = _state.copyWith(shouldNavigateToHome: true));
        }
        _isProcessing = false;
      }
    });
  }

  int _calculateTotalTime() {
    if (_state.completedDeliveries.isEmpty) return 0;
    final first = _state.completedDeliveries.first;
    int total = first.timeToShop + first.timeReceiving;
    for (final d in _state.completedDeliveries) {
      total += d.timeToClient + d.timeDelivery;
    }
    return total;
  }

  double _calculateTotalDistance() {
    if (_state.completedDeliveries.isEmpty) return 0.0;
    double total = _state.completedDeliveries.first.distanceToShop;
    for (final d in _state.completedDeliveries) {
      total += d.distanceToClient;
    }
    return total;
  }

  /// Платный пробег до клиентов: км по системе заказчика,
  /// иначе фактический пробег до клиента.
  double _calculatePaidClientDistance() {
    return _state.completedDeliveries.fold(
      0.0,
      (sum, d) =>
          sum +
          TripFinance.paidDistance(
            actualDistance: d.distanceToClient,
            paidDistance: d.paidDistanceToClient,
          ),
    );
  }

  double _calculateTotalCost(PricingConfig pricing) {
    if (_state.completedDeliveries.isEmpty) return 0.0;
    final first = _state.completedDeliveries.first;
    double total = TripFinance.shopIncome(
      weight: first.weight,
      receivingFee: pricing.receivingFee,
      pricePerKg: pricing.pricePerKg,
      coefficient: _state.coefficient,
    );
    for (final d in _state.completedDeliveries) {
      final paid = TripFinance.paidDistance(
        actualDistance: d.distanceToClient,
        paidDistance: d.paidDistanceToClient,
      );
      total += TripFinance.deliveryIncome(
        paidKm: paid,
        deliveryFee: pricing.deliveryFee,
        pricePerKm: pricing.pricePerKm,
        coefficient: _state.coefficient,
      );
    }
    return TripFinance.roundToTwo(total);
  }

  @override
  Widget build(BuildContext context) {
    if (_state.shouldNavigateToHome) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) {
          ref.invalidate(dailyStatsProvider);
          Navigator.of(context).popUntil((route) => route.isFirst);
        }
      });
    }

    if (_state.showSummary && !_isSummaryShown) {
      _isSummaryShown = true;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _showSummary(context);
      });
    }

    return Scaffold(
      appBar: AppBar(
        title: Row(
          children: [
            Text(widget.serviceName),
            if (_state.deliveryNumber > 1) ...[
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                decoration: BoxDecoration(
                  color: const Color(0xFF6C63FF).withOpacity(0.2),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Text(
                  'Доставка #${_state.deliveryNumber}',
                  style: const TextStyle(
                    fontSize: 11,
                    color: Color(0xFF6C63FF),
                    fontWeight: FontWeight.w600,
                  ),
                ),
              ),
            ],
          ],
        ),
        backgroundColor: const Color(0xFF1E1E1E),
        actions: [
          TextButton(
            onPressed: _cancelOrder,
            style: TextButton.styleFrom(foregroundColor: Colors.red),
            child: const Text('Отменить',
                style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
          ),
        ],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            SegmentProgress(currentSegment: _state.currentSegment),
            const SizedBox(height: 12),
            OrderCard(
              serviceName: widget.serviceName,
              coefficient: _state.coefficient,
              currentSegment: _state.currentSegment,
              deliveryNumber: _state.deliveryNumber,
              weight: _state.weight,
              distance: _state.distance,
              shopAddress: _state.shopAddress,
              clientAddress: _state.clientAddress,
            ),
            const SizedBox(height: 10),
            GpsControl(
              useGps: _state.useGps,
              distance: _state.distance,
              gpsDistance: _state.gpsDistance,
              isPaused: _state.isPaused,
              useBypass: _state.useBypass && _state.currentSegment == 2,
              paidDistanceInput: _state.paidDistanceInput,
              showBypassTab: _state.currentSegment == 2,
              onToggleGpsMode: _toggleGpsMode,
              onManualDistanceChanged: (v) {
                setState(() => _state = _state.copyWith(distance: v));
              },
              onTogglePause: _togglePause,
              onToggleBypass:
                  _state.currentSegment == 2 ? _toggleBypass : () {},
              onPaidDistanceChanged: _updatePaidDistance,
            ),
            const SizedBox(height: 12),
            SegmentContent(
              currentSegment: _state.currentSegment,
              weight: _state.weight,
              isWeightValid: _state.isWeightValid,
              apartment: _state.apartment,
              isApartmentValid: _state.isApartmentValid,
              isPrivateHouse: _state.isPrivateHouse,
              shopAddress: _state.shopAddress,
              showManualShopInput: _state.showManualShopInput,
              isShopAddressManual: _state.isShopAddressManual,
              manualShopAddress: _state.manualShopAddress,
              clientAddress: _state.clientAddress,
              showManualClientInput: _state.showManualClientInput,
              isClientAddressManual: _state.isClientAddressManual,
              manualClientAddress: _state.manualClientAddress,
              tip: _state.tip,
              shopAddressController: _shopAddressController,
              clientAddressController: _clientAddressController,
              onReturnToShop: () => _handleReturnToShop(),
              onWeightChanged: _updateWeight,
              onApartmentChanged: _updateApartment,
              onPrivateHouseChanged: _togglePrivateHouse,
              onRetryGeocode: _retryGeocode,
              onManualShopAddressChanged: _onManualShopAddressChanged,
              onManualShopAddressConfirm: _onManualShopAddressConfirm,
              onRetryClientGeocode: _retryClientGeocode,
              onManualClientAddressChanged: _onManualClientAddressChanged,
              onManualClientAddressConfirm: _onManualClientAddressConfirm,
              onTipChanged: _updateTip,
            ),
            const SizedBox(height: 20),
            ActionButtons(
              currentSegment: _state.currentSegment,
              deliveryNumber: _state.deliveryNumber,
              isWeightValid: _state.isWeightValid,
              isApartmentValid: _state.isApartmentValid,
              isPrivateHouse: _state.isPrivateHouse,
              onMainAction: _handleMainAction,
            ),
          ],
        ),
      ),
    );
  }

  double _roundToTwo(double value) => double.parse(value.toStringAsFixed(2));
}
