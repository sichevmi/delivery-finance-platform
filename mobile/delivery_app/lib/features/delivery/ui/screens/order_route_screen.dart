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
import 'package:delivery_app/features/delivery/providers/service_tariff_provider.dart';
import 'package:delivery_app/features/delivery/providers/settings_provider.dart';
import 'package:delivery_app/features/delivery/providers/shift_provider.dart';
import 'package:delivery_app/features/delivery/providers/daily_stats_provider.dart';
import 'package:delivery_app/features/delivery/providers/gps_provider.dart';
import 'package:delivery_app/features/delivery/providers/order_activity_provider.dart';
import 'package:delivery_app/features/delivery/providers/tab_provider.dart';
import 'package:delivery_app/features/delivery/services/gps_service.dart';
import 'package:delivery_app/features/delivery/services/order_draft_service.dart';
import 'package:delivery_app/features/delivery/domain/service_tariff.dart';
import 'package:geolocator/geolocator.dart';
import 'package:flutter/foundation.dart' show kIsWeb;

// ===== ЛОКАЛЬНОЕ СОСТОЯНИЕ =====
class _OrderRouteState {
  final int currentSegment;
  final int deliveryNumber;
  final double coefficient;
  final double distance;
  final double gpsDistance;
  // Накопленный GPS-пробег до восстановления из черновика. Служит базой для
  // абсолютного значения: actual = gpsDistanceBase + delta от GpsService.
  final double gpsDistanceBase;
  final double? weight;
  final String? shopAddress;
  final bool useGps;
  final bool useBypass; // <-- НОВОЕ
  final double paidDistanceInput; // <-- НОВОЕ
  // Зафиксированный «Пробег по системе заказчика» для текущей доставки
  // (режим «Объезд»). null — объезда не было.
  final double? paidDistanceNoBypass;
  final bool isPaused;
  final bool isWeightValid;
  final List<Delivery> completedDeliveries;
  final double totalAllDistance;
  final double totalCost;
  final double totalExpenses;
  final bool showSummary;
  final bool shouldNavigateToHome;
  final double distanceToShop;
  final double distanceToClient;
  final DateTime? segmentStartTime;
  final DateTime? segmentEndTime;
  final Duration totalPauseDuration;
  final DateTime? pauseStartTime;
  final String? shopAddressForOrder;
  final bool isShopAddressManual;
  final String? manualShopAddress;
  final bool showManualShopInput;
  final double tip;
  final DateTime? orderStartAt;
  final DateTime? deliveryStartAt;

  _OrderRouteState({
    this.currentSegment = 0,
    this.deliveryNumber = 1,
    this.coefficient = 1.0,
    this.distance = 0.0,
    this.gpsDistance = 0.0,
    this.gpsDistanceBase = 0.0,
    this.weight,
    this.shopAddress,
    this.useGps = true,
    this.useBypass = false,
    this.paidDistanceInput = 0.0,
    this.paidDistanceNoBypass,
    this.isPaused = false,
    this.isWeightValid = false,
    this.completedDeliveries = const [],
    this.totalAllDistance = 0.0,
    this.totalCost = 0.0,
    this.totalExpenses = 0.0,
    this.showSummary = false,
    this.shouldNavigateToHome = false,
    this.distanceToShop = 0.0,
    this.distanceToClient = 0.0,
    this.segmentStartTime,
    this.segmentEndTime,
    this.totalPauseDuration = Duration.zero,
    this.pauseStartTime,
    this.shopAddressForOrder,
    this.isShopAddressManual = false,
    this.manualShopAddress,
    this.showManualShopInput = false,
    this.tip = 0.0,
    this.orderStartAt,
    this.deliveryStartAt,
  });

  _OrderRouteState copyWith({
    int? currentSegment,
    int? deliveryNumber,
    double? coefficient,
    double? distance,
    double? gpsDistance,
    double? gpsDistanceBase,
    double? weight,
    String? shopAddress,
    bool? useGps,
    bool? useBypass,
    double? paidDistanceInput,
    double? paidDistanceNoBypass,
    bool clearPaidDistanceNoBypass = false,
    bool? isPaused,
    bool? isWeightValid,
    List<Delivery>? completedDeliveries,
    double? totalAllDistance,
    double? totalCost,
    double? totalExpenses,
    bool? showSummary,
    bool? shouldNavigateToHome,
    double? distanceToShop,
    double? distanceToClient,
    DateTime? segmentStartTime,
    DateTime? segmentEndTime,
    Duration? totalPauseDuration,
    DateTime? pauseStartTime,
    String? shopAddressForOrder,
    bool? isShopAddressManual,
    String? manualShopAddress,
    bool? showManualShopInput,
    double? tip,
    DateTime? orderStartAt,
    DateTime? deliveryStartAt,
  }) {
    return _OrderRouteState(
      currentSegment: currentSegment ?? this.currentSegment,
      deliveryNumber: deliveryNumber ?? this.deliveryNumber,
      coefficient: coefficient ?? this.coefficient,
      distance: distance ?? this.distance,
      gpsDistance: gpsDistance ?? this.gpsDistance,
      gpsDistanceBase: gpsDistanceBase ?? this.gpsDistanceBase,
      weight: weight ?? this.weight,
      shopAddress: shopAddress ?? this.shopAddress,
      useGps: useGps ?? this.useGps,
      useBypass: useBypass ?? this.useBypass,
      paidDistanceInput: paidDistanceInput ?? this.paidDistanceInput,
      paidDistanceNoBypass: clearPaidDistanceNoBypass
          ? null
          : (paidDistanceNoBypass ?? this.paidDistanceNoBypass),
      isPaused: isPaused ?? this.isPaused,
      isWeightValid: isWeightValid ?? this.isWeightValid,
      completedDeliveries: completedDeliveries ?? this.completedDeliveries,
      totalAllDistance: totalAllDistance ?? this.totalAllDistance,
      totalCost: totalCost ?? this.totalCost,
      totalExpenses: totalExpenses ?? this.totalExpenses,
      showSummary: showSummary ?? this.showSummary,
      shouldNavigateToHome: shouldNavigateToHome ?? this.shouldNavigateToHome,
      distanceToShop: distanceToShop ?? this.distanceToShop,
      distanceToClient: distanceToClient ?? this.distanceToClient,
      segmentStartTime: segmentStartTime ?? this.segmentStartTime,
      segmentEndTime: segmentEndTime ?? this.segmentEndTime,
      totalPauseDuration: totalPauseDuration ?? this.totalPauseDuration,
      pauseStartTime: pauseStartTime ?? this.pauseStartTime,
      shopAddressForOrder: shopAddressForOrder ?? this.shopAddressForOrder,
      isShopAddressManual: isShopAddressManual ?? this.isShopAddressManual,
      manualShopAddress: manualShopAddress ?? this.manualShopAddress,
      showManualShopInput: showManualShopInput ?? this.showManualShopInput,
      tip: tip ?? this.tip,
      orderStartAt: orderStartAt ?? this.orderStartAt,
      deliveryStartAt: deliveryStartAt ?? this.deliveryStartAt,
    );
  }
}

// ===== ОСНОВНОЙ ЭКРАН =====
class OrderRouteScreen extends ConsumerStatefulWidget {
  final String serviceName;
  final double coefficient;
  final int segmentIndex;

  /// Черновик незавершённого заказа для восстановления. null — новый заказ.
  final OrderDraft? initialDraft;

  const OrderRouteScreen({
    super.key,
    required this.serviceName,
    required this.coefficient,
    this.segmentIndex = 0,
    this.initialDraft,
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

  // ===== ЧЕРНОВИК ЗАКАЗА =====
  final OrderDraftService _draftService = OrderDraftService();
  Timer? _draftTimer;
  Timer? _draftDebounce;
  String _draftId = '';
  bool _isDraftEnabled = true;

  /// Последний известный id смены. Нужен для сохранения черновика в `dispose`,
  /// где `ref` уже недоступен.
  int? _lastShiftId;

  /// Реестр активных заказов для расчёта холостого пробега.
  late final OrderActivityNotifier _orderActivity;

  @override
  void initState() {
    super.initState();
    logMessage('🟢 OrderRouteScreen.initState()');

    _gpsService = ref.read(gpsServiceProvider);
    _orderActivity = ref.read(orderActivityProvider.notifier);

    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (widget.initialDraft != null) {
        _restoreFromDraft(widget.initialDraft!);
      } else {
        _initOrderRoute();
      }
      ref.read(shiftProvider.notifier).startOrder();

      _gpsSubscription = _gpsService.distanceStream.listen((distance) {
        // Пауза заказа: пробег заморожен и не должен попадать в заказ.
        // (Этот же километраж в это время считается холостым.)
        if (_state.isPaused) return;
        if (mounted) {
          final absoluteDistance = _state.gpsDistanceBase + distance;
          setState(() {
            _state = _state.copyWith(gpsDistance: absoluteDistance);
            if (_state.useGps) {
              _state = _state.copyWith(distance: absoluteDistance);
            }
          });
          _scheduleDraftSave();
        }
      });

      _startDraftTimer();
    });
  }

  @override
  void dispose() {
    // Уход с экрана без завершения/отмены заказа → авто-пауза: заказ не
    // «висит» активным и не блокирует холостой пробег, а при «Продолжить»
    // откроется на том же сегменте с тем же пробегом.
    _pauseOnExit(useSetState: false);
    _draftTimer?.cancel();
    _draftDebounce?.cancel();
    _gpsSubscription?.cancel();
    _shopAddressController.dispose();
    super.dispose();
  }

  /// Авто-пауза при уходе с экрана заказа.
  ///
  /// Сохраняет в черновик сегмент, пробег и состояние (`isPaused = true`),
  /// помечает заказ как `paused` в реестре активности (чтобы поехавший
  /// километраж считался холостым) и на сервере.
  /// [useSetState] = false используется из `dispose`, где `setState` запрещён.
  void _pauseOnExit({bool useSetState = true}) {
    if (!_isDraftEnabled || _state.isPaused) return;
    void applyPause() {
      _state = _state.copyWith(
        isPaused: true,
        pauseStartTime: DateTime.now(),
        // Замораживаем пробег: накопленное уходит в базу.
        gpsDistanceBase: _state.gpsDistance,
        distance: _state.useGps ? _state.gpsDistance : _state.distance,
      );
    }

    if (useSetState && mounted) {
      setState(applyPause);
    } else {
      applyPause();
    }

    _orderActivity.setPaused(_draftId, true);
    _draftTimer?.cancel();
    _draftTimer = null;
    _draftDebounce?.cancel();
    _draftDebounce = null;
    _draftService.save(_buildDraft());
    _syncOrderToServer(status: 'paused', includeDeliveries: true);
  }

  /// «Назад» с экрана заказа: авто-пауза и возврат в раздел «Заказы»
  /// (а не на экран выбора коэффициентов).
  Future<void> _goBackToOrders() async {
    _pauseOnExit();
    _gpsSubscription?.cancel();
    _gpsSubscription = null;
    if (!mounted) return;
    ref.read(selectedTabProvider.notifier).state = kOrdersTabIndex;
    Navigator.of(context).popUntil((route) => route.isFirst);
  }

  // ===== СОХРАНЕНИЕ / ВОССТАНОВЛЕНИЕ ЧЕРНОВИКА =====

  void _startDraftTimer() {
    _draftTimer?.cancel();
    _draftTimer = Timer.periodic(
      const Duration(seconds: 12),
      (_) {
        _saveDraftNow();
        // Повторный upsert текущего заказа (страховка от сетевых сбоев).
        _syncOrderToServer(
          status: _state.isPaused ? 'paused' : 'in_progress',
          includeDeliveries: true,
        );
      },
    );
  }

  void _scheduleDraftSave() {
    if (!_isDraftEnabled) return;
    _draftDebounce?.cancel();
    _draftDebounce = Timer(
      const Duration(milliseconds: 1500),
      _saveDraftNow,
    );
  }

  /// Слепок текущего состояния экрана в черновик заказа.
  OrderDraft _buildDraft({int? shiftId}) {
    return OrderDraft(
      draftId: _draftId,
      shiftId: shiftId ?? _lastShiftId,
      serviceName: widget.serviceName,
      coefficient: _state.coefficient,
      orderStartAt: _state.orderStartAt ?? DateTime.now(),
      savedAt: DateTime.now(),
      currentSegment: _state.currentSegment,
      deliveryNumber: _state.deliveryNumber,
      distanceToShop: _state.distanceToShop,
      distanceToClient: _state.distanceToClient,
      paidDistanceNoBypass: _state.paidDistanceNoBypass,
      paidDistanceInput: _state.paidDistanceInput,
      weight: _state.weight,
      tip: _state.tip,
      useBypass: _state.useBypass,
      useGps: _state.useGps,
      distance: _state.distance,
      gpsDistance: _state.gpsDistance,
      shopAddress: _state.shopAddress,
      shopAddressForOrder: _state.shopAddressForOrder,
      isShopAddressManual: _state.isShopAddressManual,
      showManualShopInput: _state.showManualShopInput,
      manualShopAddress: _state.manualShopAddress,
      deliveryStartAt: _state.deliveryStartAt,
      segmentStartTime: _state.segmentStartTime,
      totalPauseDurationSeconds: _state.totalPauseDuration.inSeconds,
      isPaused: _state.isPaused,
      pauseStartTime: _state.pauseStartTime,
      completedDeliveries: _state.completedDeliveries,
    );
  }

  void _saveDraftNow() {
    if (!_isDraftEnabled || !mounted) return;
    _lastShiftId = ref.read(shiftProvider).shiftId;
    _draftService.save(_buildDraft(shiftId: _lastShiftId));
  }

  void _disableDraftSaving() {
    _isDraftEnabled = false;
    _draftTimer?.cancel();
    _draftTimer = null;
    _draftDebounce?.cancel();
    _draftDebounce = null;
  }

  Future<void> _clearDraftAndDisable() async {
    _disableDraftSaving();
    await _draftService.clearById(_draftId);
    _orderActivity.unregister(_draftId);
  }

  // ===== СИНХРОНИЗАЦИЯ ЗАКАЗА С СЕРВЕРОМ (upsert по clientUuid = draftId) =====

  /// Upsert заказа на сервере: POST /orders с `clientUuid = _draftId`.
  ///
  /// Сервер начисляет заказ в смену только при переходе в `completed`,
  /// поэтому `in_progress`/`paused`/`cancelled` смену не меняют.
  /// `endAt` передаётся только для терминальных статусов (completed/cancelled),
  /// до завершения `end_at` на сервере остаётся NULL.
  Future<bool> _syncOrderToServer({
    required String status,
    String? serviceName,
    double? totalDistance,
    double? totalIncome,
    double? totalExpenses,
    double? netProfit,
    List<Delivery>? deliveries,
    bool includeDeliveries = false,
    DateTime? endAt,
    int? deliveryNumber,
  }) async {
    if (_draftId.isEmpty) {
      _draftId = OrderDraft.generateDraftId();
    }
    final isTerminal = status == 'completed' || status == 'cancelled';
    final payload = <String, dynamic>{
      'clientUuid': _draftId,
      'status': status,
      'serviceName': serviceName ?? widget.serviceName,
      'coefficient': _state.coefficient,
      'deliveryNumber': deliveryNumber ?? _state.deliveryNumber,
      'totalIncome': totalIncome ?? 0.0,
      'totalExpenses': totalExpenses ?? 0.0,
      'netProfit': netProfit ?? 0.0,
      // Время на сервер — всегда в UTC (ISO с 'Z'); UI показывает в локальном.
      'startAt': _state.orderStartAt?.toUtc().toIso8601String(),
      'shopAddress': _state.shopAddressForOrder ?? '',
    };
    if (isTerminal) {
      // total_distance и endAt имеют смысл только для завершённого заказа.
      payload['totalDistance'] = totalDistance ?? _calculateTotalDistance();
      payload['endAt'] = (endAt ?? DateTime.now()).toUtc().toIso8601String();
    }
    if (includeDeliveries || deliveries != null) {
      payload['deliveries'] = deliveries != null
          ? deliveries.map(OrderSyncPayload.mapDelivery).toList()
          : OrderSyncPayload.buildDeliveries(
              orderStatus: status,
              completedDeliveries: _state.completedDeliveries,
              currentDeliveryNumber: _state.deliveryNumber,
              weight: _state.weight,
              distanceToShop: _state.distanceToShop,
              distanceToClient: _state.distanceToClient,
              paidDistanceNoBypass: _state.paidDistanceNoBypass,
              tip: _state.tip,
              startAt: _state.deliveryStartAt ?? _state.orderStartAt,
              endAt: endAt,
            );
    }
    try {
      await ApiService().createOrder(payload);
      logMessage(
        '✅ [ORDER] Заказ синхронизирован: clientUuid=$_draftId, status=$status',
        category: 'ORDER',
      );
      return true;
    } catch (e) {
      logMessage(
        '⚠️ [ORDER] Ошибка синхронизации заказа ($status): $e',
        category: 'ORDER',
        level: LogLevel.error,
      );
      return false;
    }
  }

  void _initOrderRoute() {
    logMessage('🟢 OrderRouteScreen._initOrderRoute()');
    _draftId = OrderDraft.generateDraftId();
    _orderActivity.register(_draftId);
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
        orderStartAt: DateTime.now(),
      );
    });
    _gpsService.resetDistance();
    _startSegment();
    _saveDraftNow();
    // Заказ появляется на сервере сразу (in_progress), чтобы его можно было
    // продолжить/отменить с вкладки «Заказы».
    _syncOrderToServer(status: 'in_progress', includeDeliveries: true);
  }

  void _restoreFromDraft(OrderDraft draft) {
    logMessage('🟢 OrderRouteScreen._restoreFromDraft() '
        'segment=${draft.currentSegment} isPaused=${draft.isPaused}');
    _draftId =
        draft.draftId.isEmpty ? OrderDraft.generateDraftId() : draft.draftId;
    // «Продолжить» сразу снимает паузу: пользователь открыл заказ, чтобы
    // ехать дальше, поэтому заказ снова «едет» (холостой не считается).
    _orderActivity.setPaused(_draftId, false);
    // Время паузы, начавшейся перед уходом с экрана, добавляем к накопленному.
    final now = DateTime.now();
    final pauseStart = draft.pauseStartTime;
    final pauseDuration = draft.totalPauseDurationSeconds +
        (draft.isPaused && pauseStart != null
            ? now.difference(pauseStart).inSeconds
            : 0);
    setState(() {
      _state = _OrderRouteState(
        coefficient: widget.coefficient,
        currentSegment: draft.currentSegment,
        deliveryNumber: draft.deliveryNumber,
        distance: draft.useGps ? draft.gpsDistance : draft.distance,
        gpsDistance: draft.gpsDistance,
        gpsDistanceBase: draft.gpsDistance,
        weight: draft.weight,
        isWeightValid: (draft.weight ?? 0) > 0,
        shopAddress: draft.shopAddress,
        useGps: draft.useGps,
        useBypass: draft.useBypass,
        paidDistanceInput: draft.paidDistanceInput,
        paidDistanceNoBypass: draft.paidDistanceNoBypass,
        isPaused: false,
        pauseStartTime: null,
        completedDeliveries: draft.completedDeliveries,
        distanceToShop: draft.distanceToShop,
        distanceToClient: draft.distanceToClient,
        segmentStartTime: draft.segmentStartTime ?? now,
        totalPauseDuration: Duration(seconds: pauseDuration),
        shopAddressForOrder: draft.shopAddressForOrder,
        isShopAddressManual: draft.isShopAddressManual,
        manualShopAddress: draft.manualShopAddress,
        showManualShopInput: draft.showManualShopInput,
        tip: draft.tip,
        orderStartAt: draft.orderStartAt,
        deliveryStartAt: draft.deliveryStartAt,
      );
    });
    // Новый отсчёт GPS без скачка: gpsDistanceBase уже содержит накопленное,
    // resetDistance() обнуляет внутренний счётчик GpsService и эмитит 0.0.
    _gpsService.resetDistance();
    // Заказ открыт «Продолжить» → пауза снята, сразу сохраняем черновик.
    _saveDraftNow();
    // Подстраховка: если заказ ещё не создан на сервере — создаём с тем же id.
    _syncOrderToServer(status: 'in_progress', includeDeliveries: true);
  }

  void _startSegment() {
    logMessage('🟢 _startSegment() сегмент ${_state.currentSegment}');
    final segmentStartedAt = DateTime.now();
    setState(() {
      _state = _state.copyWith(
        segmentStartTime: segmentStartedAt,
        segmentEndTime: null,
        deliveryStartAt: _state.currentSegment == 2
            ? segmentStartedAt
            : _state.deliveryStartAt,
        totalPauseDuration: Duration.zero,
        isPaused: false,
        pauseStartTime: null,
        distance: 0.0,
        gpsDistance: 0.0,
        gpsDistanceBase: 0.0,
        useGps: true,
        useBypass: false,
        paidDistanceInput: 0.0,
      );
    });
    _gpsService.resetDistance();
    _scheduleDraftSave();
  }

  double _getDistance() {
    // Фактический пробег (для расходов) зависит только от подрежима GPS/Вручную
    // и не зависит от выбранного таба «Объезд».
    return _state.useGps ? _state.gpsDistance : _state.distance;
  }

  void _saveCurrentSegmentData() {
    final distance = _getDistance();
    logMessage('📊 Сохраняем сегмент ${_state.currentSegment}: '
        'distance=$distance км, '
        'useBypass=${_state.useBypass}, paidInput=${_state.paidDistanceInput}');
    setState(() {
      switch (_state.currentSegment) {
        case 0:
          _state = _state.copyWith(distanceToShop: distance);
          break;
        case 2:
          // Фиксируем введённый вручную «Пробег по системе заказчика»
          // (режим «Объезд») до перехода в сегмент 3, где состояние
          // useBypass/paidDistanceInput сбрасывается.
          final paidNoBypass = _state.useBypass && _state.paidDistanceInput > 0
              ? _state.paidDistanceInput
              : null;
          _state = _state.copyWith(
            distanceToClient: distance,
            paidDistanceNoBypass: paidNoBypass,
            clearPaidDistanceNoBypass: paidNoBypass == null,
          );
          break;
      }
    });
    _scheduleDraftSave();
  }

  void _updateTip(double value) {
    setState(() {
      _state = _state.copyWith(tip: value);
    });
    _scheduleDraftSave();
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
    _scheduleDraftSave();
    if (_state.currentSegment == 1) {
      // Шаг «магазин»: адрес магазина сохранён, заказ создан/обновлён.
      _syncOrderToServer(status: 'in_progress', includeDeliveries: true);
    }
  }

  void _onManualShopAddressChanged(String value) {
    setState(() {
      _state = _state.copyWith(manualShopAddress: value);
    });
    _scheduleDraftSave();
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
    // Шаг «магазин»: адрес введён вручную, заказ создан/обновлён.
    _syncOrderToServer(status: 'in_progress', includeDeliveries: true);
  }

  // ===== ОСНОВНОЕ ДЕЙСТВИЕ =====

  Future<void> _handleMainAction() async {
    if (_isProcessing) return;

    // Режим «Объезд»: без платного пробега по системе заказчика
    // завершать сегмент «К клиенту» нельзя — показываем подсказку
    if (_state.currentSegment == 2 &&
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
      _gpsService.resetDistance();
      _orderActivity.setPaused(_draftId, false);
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
          _scheduleDraftSave();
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
          // Шаг «магазин»: distance_to_shop записан.
          _syncOrderToServer(status: 'in_progress', includeDeliveries: true);
        }
        _isProcessing = false;
        break;

      case 1:
        if (_state.weight == null || _state.weight! <= 0) {
          _isProcessing = false;
          return;
        }
        setState(() {
          _state = _state.copyWith(currentSegment: 2);
        });
        _startSegment();
        // Шаг «вес»: weight записан.
        _syncOrderToServer(status: 'in_progress', includeDeliveries: true);
        _isProcessing = false;
        break;

      case 2:
        setState(() {
          _state = _state.copyWith(currentSegment: 3);
        });
        _startSegment();
        // Шаг «к клиенту»: distance_to_client записан.
        _syncOrderToServer(status: 'in_progress', includeDeliveries: true);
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

    // ===== ВАЖНО: Фактический и платный пробег =====
    final actualDistance = _state.distanceToClient;
    // «Пробег по системе заказчика» зафиксирован в _saveCurrentSegmentData
    // (сегмент 2); null — объезда не было.
    final paidDistance = _state.paidDistanceNoBypass;

    final delivery = Delivery(
      id: 0,
      number: _state.deliveryNumber,
      weight: _state.weight ?? 0.0,
      distanceToShop: _state.distanceToShop,
      distanceToClient: actualDistance,
      paidDistanceNoBypass: paidDistance,
      tip: _state.tip,
      status: 'completed',
      startAt: _state.deliveryStartAt ?? _state.orderStartAt,
      endAt: _state.segmentEndTime ?? DateTime.now(),
    );

    final updatedList = List<Delivery>.from(_state.completedDeliveries)
      ..add(delivery);

    setState(() {
      _state = _state.copyWith(completedDeliveries: updatedList);
    });
    _scheduleDraftSave();
  }

  void _toggleGpsMode() {
    // Переключение подрежима фактического пробега (GPS / Вручную) внутри
    // активного таба. Таб «Объезд» и введённый платный пробег не сбрасываются.
    setState(() {
      final newUseGps = !_state.useGps;
      _state = _state.copyWith(
        useGps: newUseGps,
        // При переходе в ручной режим поле ввода всегда пустое:
        // накопленный GPS-пробег остаётся в gpsDistance и в ручное поле
        // не подставляется (пользователь вводит значение сам).
        distance: newUseGps ? _state.gpsDistance : 0.0,
      );
    });
    _scheduleDraftSave();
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
    _scheduleDraftSave();
  }

  void _updatePaidDistance(double value) {
    setState(() {
      _state = _state.copyWith(paidDistanceInput: value);
    });
    _scheduleDraftSave();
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
      } else {
        setState(() {
          _state = _state.copyWith(isPaused: false);
        });
      }
      // Продолжаем с того же пробега: база уже содержит накопленное,
      // внутренний счётчик GpsService начинаем с нуля.
      _gpsService.resetDistance();
      _orderActivity.setPaused(_draftId, false);
    } else {
      // Замораживаем пробег: всё, что накапало до паузы, уходит в базу,
      // а новые дельты от GpsService игнорируются (см. слушателя выше).
      setState(() {
        _state = _state.copyWith(
          pauseStartTime: DateTime.now(),
          isPaused: true,
          gpsDistanceBase: _state.gpsDistance,
          distance: _state.useGps ? _state.gpsDistance : _state.distance,
        );
      });
      _gpsService.resetDistance();
      _orderActivity.setPaused(_draftId, true);
    }
    // Пауза должна попасть в черновик сразу, не дожидаясь debounce.
    _saveDraftNow();
    _syncOrderToServer(
      status: _state.isPaused ? 'paused' : 'in_progress',
      includeDeliveries: true,
    );
  }

  void _updateWeight(double value) {
    setState(() {
      _state = _state.copyWith(weight: value, isWeightValid: value > 0);
    });
    _scheduleDraftSave();
  }

  void _addDelivery() {
    final alreadyExists = _state.completedDeliveries
        .any((d) => d.number == _state.deliveryNumber);

    List<Delivery> newCompletedDeliveries =
        List.from(_state.completedDeliveries);

    if (!alreadyExists) {
      final actualDistance = _state.distanceToClient;
      final paidDistance = _state.paidDistanceNoBypass;
      final currentDelivery = Delivery(
        id: 0,
        number: _state.deliveryNumber,
        weight: _state.weight ?? 0.0,
        distanceToShop: _state.distanceToShop,
        distanceToClient: actualDistance,
        paidDistanceNoBypass: paidDistance,
        tip: _state.tip,
        status: 'completed',
        startAt: _state.deliveryStartAt ?? _state.orderStartAt,
        endAt: _state.segmentEndTime ?? DateTime.now(),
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
        isWeightValid: false,
        distance: 0.0,
        gpsDistance: 0.0,
        gpsDistanceBase: 0.0,
        showSummary: false,
        useGps: true,
        useBypass: false,
        paidDistanceInput: 0.0,
        clearPaidDistanceNoBypass: true,
        distanceToShop: 0.0,
        distanceToClient: 0.0,
        showManualShopInput: false,
        tip: 0.0,
      );
    });

    _gpsService.resetDistance();
    _startSegment();
    // Сообщаем серверу о завершённой доставке (upsert, статус заказа прежний).
    _syncOrderToServer(status: 'in_progress', includeDeliveries: true);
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
      // Отмена на сервере: тот же заказ → cancelled (текущая доставка cancelled).
      await _syncOrderToServer(
        status: 'cancelled',
        serviceName: widget.serviceName,
        endAt: DateTime.now(),
        includeDeliveries: true,
      );
      await _clearDraftAndDisable();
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
    final totalTime = _calculateTotalTime();

    final shiftNotifier = ref.read(shiftProvider.notifier);
    shiftNotifier.finishOrder(
      paidDistance: totalDistance,
      income: orderCost,
      expenses: totalExpenses,
      orderDuration: Duration(seconds: totalTime),
      // Отмена: 0 дохода и 0 в счётчике заказов, расходы/пробег остаются
      countsAsOrder: false,
    );

    final cancelDelivery = Delivery(
      id: 0,
      number: 1,
      weight: 0,
      startAt: _state.orderStartAt,
      endAt: end,
      distanceToShop: distanceToShop,
      distanceToClient: 0,
      paidDistanceNoBypass: null,
      tip: 0,
      status: 'cancelled',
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
      // Отмена = перевод того же заказа в cancelled (без начисления в смену).
      await _syncOrderToServer(
        status: 'cancelled',
        serviceName: widget.serviceName,
        totalDistance: totalDistance,
        totalIncome: orderCost,
        totalExpenses: totalExpenses,
        netProfit: netProfit,
        deliveries: [cancelDelivery],
        includeDeliveries: true,
        endAt: end,
        deliveryNumber: 1,
      );
      // Сначала POST /orders, затем PATCH смены (duration/idle) и перечитываем
      // серверные totals (единый источник истины).
      await ref.read(shiftProvider.notifier).syncShiftToServer();
      await ref.read(shiftProvider.notifier).reloadFromServer();
      if (mounted) {
        try {
          await ref.refreshStats();
        } catch (_) {}
      }
      await _clearDraftAndDisable();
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
    final end = DateTime.now();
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
      weight: _state.weight ?? 0,
      startAt: _state.deliveryStartAt ?? _state.orderStartAt,
      endAt: end,
      distanceToShop: distanceToShop,
      distanceToClient: distanceToClient,
      paidDistanceNoBypass: null,
      tip: 0,
      status: 'completed',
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
        await _clearDraftAndDisable();
        if (mounted) {
          setState(() => _state = _state.copyWith(shouldNavigateToHome: true));
        }
      } else {
        // Возврат в магазин = завершение того же заказа (completed, 1 доставка).
        await _syncOrderToServer(
          status: 'completed',
          serviceName: widget.serviceName,
          totalDistance: totalDistance,
          totalIncome: orderCost,
          totalExpenses: totalExpenses,
          netProfit: netProfit,
          deliveries: [returnDelivery],
          includeDeliveries: true,
          endAt: end,
          deliveryNumber: 1,
        );
        // Сначала POST /orders (сервер пересчитывает totals смены), затем
        // PATCH смены (duration/idle) и перечитываем серверные totals.
        await ref.read(shiftProvider.notifier).syncShiftToServer();
        await ref.read(shiftProvider.notifier).reloadFromServer();
        if (mounted) {
          try {
            await ref.refreshStats();
          } catch (_) {}
        }
        await _clearDraftAndDisable();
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

    final tariff = ref.read(serviceTariffProvider(widget.serviceName));
    final settings = ref.read(settingsProvider);

    final end = DateTime.now();
    final totalTime = _calculateTotalTime();
    // Фактический пробег (магазин + до клиентов) — база для расходов
    final actualTotalDistance = _calculateTotalDistance();
    // Платный пробег до клиентов (км по системе заказчика) — база для дохода
    final paidClientDistance = _calculatePaidClientDistance();
    // Доход считается по платному пробегу
    final totalCost = _calculateTotalCost(tariff);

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
        // Завершение заказа: сервер пересчитывает totals смены из заказов
        // (completed → доход/счётчик); PATCH смены отправляется после POST.
        await _syncOrderToServer(
          status: 'completed',
          totalDistance: actualTotalDistance,
          totalIncome: totalCost,
          totalExpenses: totalExpenses,
          netProfit: netProfit,
          deliveries: _state.completedDeliveries,
          includeDeliveries: true,
          endAt: end,
        );
        await ref.read(shiftProvider.notifier).syncShiftToServer();
        await ref.read(shiftProvider.notifier).reloadFromServer();
        if (mounted) {
          try {
            await ref.refreshStats();
          } catch (_) {}
        }
        await _clearDraftAndDisable();
        if (mounted) {
          setState(() => _state = _state.copyWith(shouldNavigateToHome: true));
        }
        _isProcessing = false;
      }
    });
  }

  int _calculateTotalTime() {
    final start = _state.orderStartAt;
    if (start == null) return 0;
    return DateTime.now().difference(start).inSeconds.clamp(0, 86400).toInt();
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
            paidDistance: d.paidDistanceNoBypass,
          ),
    );
  }

  double _calculateTotalCost(ServiceTariff tariff) {
    if (_state.completedDeliveries.isEmpty) return 0.0;
    final first = _state.completedDeliveries.first;
    double total = TripFinance.shopIncome(
      weight: first.weight,
      receivingFee: tariff.receivingFee,
      pricePerKg: tariff.pricePerKg,
      coefficient: _state.coefficient,
    );
    for (final d in _state.completedDeliveries) {
      final paid = TripFinance.paidDistance(
        actualDistance: d.distanceToClient,
        paidDistance: d.paidDistanceNoBypass,
      );
      total += TripFinance.deliveryIncome(
        paidKm: paid,
        deliveryFee: tariff.deliveryFee,
        pricePerKm: tariff.pricePerKm,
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

    return PopScope(
      // Системная кнопка «назад»/жест не должна возвращать на экран выбора
      // коэффициентов: активный заказ уходит на авто-паузу и открывается
      // раздел «Заказы».
      canPop: false,
      onPopInvokedWithResult: (didPop, result) {
        if (didPop) return;
        _handleBackNavigation();
      },
      child: _buildScreen(context),
    );
  }

  /// «Назад» (кнопка в AppBar или системный жест):
  /// - заказ завершён/отменён → обычный возврат;
  /// - заказ активен → авто-пауза и переход в раздел «Заказы».
  void _handleBackNavigation() {
    if (!_isDraftEnabled) {
      Navigator.of(context).pop();
      return;
    }
    _goBackToOrders();
  }

  Widget _buildScreen(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        leading: IconButton(
          icon: const Icon(Icons.arrow_back),
          tooltip: 'В заказы',
          onPressed: _handleBackNavigation,
        ),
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
            ),
            const SizedBox(height: 10),
            // Виджет пробега нужен только на сегментах «в магазин» (0)
            // и «путь до клиента» (2).
            if (_state.currentSegment == 0 || _state.currentSegment == 2) ...[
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
                  _scheduleDraftSave();
                },
                onTogglePause: _togglePause,
                onToggleBypass:
                    _state.currentSegment == 2 ? _toggleBypass : () {},
                onPaidDistanceChanged: _updatePaidDistance,
              ),
              const SizedBox(height: 12),
            ],
            SegmentContent(
              currentSegment: _state.currentSegment,
              weight: _state.weight,
              isWeightValid: _state.isWeightValid,
              shopAddress: _state.shopAddress,
              showManualShopInput: _state.showManualShopInput,
              isShopAddressManual: _state.isShopAddressManual,
              manualShopAddress: _state.manualShopAddress,
              tip: _state.tip,
              shopAddressController: _shopAddressController,
              onWeightChanged: _updateWeight,
              onRetryGeocode: _retryGeocode,
              onManualShopAddressChanged: _onManualShopAddressChanged,
              onManualShopAddressConfirm: _onManualShopAddressConfirm,
              onTipChanged: _updateTip,
            ),
            const SizedBox(height: 20),
            ActionButtons(
              currentSegment: _state.currentSegment,
              deliveryNumber: _state.deliveryNumber,
              isWeightValid: _state.isWeightValid,
              onMainAction: _handleMainAction,
              onReturnToShop: () => _handleReturnToShop(),
            ),
          ],
        ),
      ),
    );
  }

  double _roundToTwo(double value) => double.parse(value.toStringAsFixed(2));
}
