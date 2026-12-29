import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:delivery_app/logger.dart';
import 'package:delivery_app/features/auth/providers/auth_provider.dart';
import 'package:delivery_app/features/delivery/providers/shift_provider.dart';
import 'package:delivery_app/features/delivery/providers/settings_provider.dart';
import 'package:delivery_app/features/delivery/providers/tab_provider.dart';
import 'package:delivery_app/features/delivery/providers/daily_stats_provider.dart';
import 'package:delivery_app/features/delivery/providers/targets_provider.dart';
import 'package:delivery_app/features/delivery/ui/tabs/orders_tab.dart';
import 'package:delivery_app/features/delivery/ui/tabs/analytics_tab.dart';
import 'package:delivery_app/features/delivery/ui/tabs/directories_tab.dart';
import 'package:delivery_app/features/delivery/ui/tabs/more_tab.dart';
import 'package:delivery_app/features/delivery/services/order_draft_service.dart';
import 'package:delivery_app/features/delivery/ui/screens/order_route_screen.dart';
import 'package:delivery_app/core/services/api_service.dart';

class HomeScreen extends ConsumerStatefulWidget {
  const HomeScreen({super.key});

  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen>
    with WidgetsBindingObserver {
  final List<GlobalKey<NavigatorState>> _navigatorKeys = [
    GlobalKey<NavigatorState>(),
    GlobalKey<NavigatorState>(),
    GlobalKey<NavigatorState>(),
    GlobalKey<NavigatorState>(),
    GlobalKey<NavigatorState>(),
  ];

  final List<String> _tabLabels = const [
    'Главная',
    'Заказы',
    'Справочники',
    'Аналитика',
    'Ещё',
  ];

  final List<IconData> _tabIcons = const [
    Icons.home_outlined,
    Icons.shopping_bag_outlined,
    Icons.folder_outlined,
    Icons.bar_chart_outlined,
    Icons.more_horiz,
  ];

  bool _isLoading = true;
  bool _isLoadingData = false;

  /// Проверка черновика незавершённого заказа выполняется один раз за запуск.
  bool _draftChecked = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _loadData();
    // ===== ВАЖНО: НЕ создаём _midnightCheckTimer здесь =====
    // Проверка смены дня выполняется в ShiftNotifier каждую минуту
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  Future<void> _loadData() async {
    if (_isLoadingData) {
      logMessage('⚠️ [HOME] _loadData() уже выполняется, пропускаем',
          category: 'SYSTEM');
      return;
    }
    _isLoadingData = true;

    OrderDraft? draftToShow;

    try {
      logMessage('🔄 [HOME] _loadData() начат', category: 'SYSTEM');

      final apiService = ApiService();
      await apiService.loadAllData();
      logMessage('🔄 [HOME] Данные загружены с сервера', category: 'SYSTEM');

      final shiftNotifier = ref.read(shiftProvider.notifier);
      await shiftNotifier.loadFromCache();
      logMessage('🔄 [HOME] Смена загружена', category: 'SYSTEM');

      // Проверяем черновик незавершённого заказа один раз за запуск
      // (после загрузки смены, т.к. нужно знать её состояние).
      draftToShow = await _loadPendingDraft();

      if (mounted) {
        await ref.read(dailyStatsProvider.notifier).refresh();
        logMessage('🔄 [HOME] Статистика обновлена', category: 'SYSTEM');
      }

      if (mounted) {
        setState(() => _isLoading = false);
      }
      logMessage('🔄 [HOME] _loadData() завершён', category: 'SYSTEM');
    } catch (e) {
      logMessage('⚠️ [HOME] Ошибка загрузки данных: $e',
          category: 'SYSTEM', level: LogLevel.error);
      if (mounted) {
        setState(() => _isLoading = false);
      }
    } finally {
      _isLoadingData = false;
    }

    if (draftToShow != null && mounted) {
      final draft = draftToShow;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _showDraftDialog(draft);
      });
    }
  }

  /// Загружает черновик незавершённого заказа один раз за запуск.
  Future<OrderDraft?> _loadPendingDraft() async {
    if (_draftChecked) return null;
    _draftChecked = true;
    try {
      final draft = await OrderDraftService().load();
      if (draft != null) {
        logMessage(
            '📝 [HOME] Найден черновик заказа: ${draft.serviceName}, '
            'начат ${draft.orderStartAt}',
            category: 'ORDER');
      }
      return draft;
    } catch (e) {
      logMessage('⚠️ [HOME] Ошибка загрузки черновика: $e',
          category: 'ORDER', level: LogLevel.error);
      return null;
    }
  }

  /// Диалог «Есть незавершённый заказ».
  ///
  /// - та же активная смена → «Продолжить» / «Удалить»;
  /// - смена другая/завершена/нет или черновик старше 24 ч →
  ///   «Удалить» / «Оставить» (не восстанавливаем, чтобы не исказить учёт).
  Future<void> _showDraftDialog(OrderDraft draft) async {
    final shiftState = ref.read(shiftProvider);
    final decision = evaluateOrderDraft(
      draft: draft,
      activeShiftId: shiftState.shiftId,
      isShiftActive: shiftState.isActive,
      isShiftPaused: shiftState.isPaused,
      isShiftCompleted: shiftState.isCompleted,
    );
    final isResumable = decision == OrderDraftDecision.resumable;
    final startedAtText = formatDraftStartTime(draft.orderStartAt);
    final deliveriesText = draft.completedDeliveries.length;

    final action = await showDialog<_DraftDialogAction>(
      context: context,
      barrierDismissible: false,
      builder: (context) => AlertDialog(
        backgroundColor: const Color(0xFF1E1E1E),
        title: const Text(
          'Есть незавершённый заказ',
          style: TextStyle(color: Colors.white),
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              draft.serviceName.isEmpty ? 'Заказ' : draft.serviceName,
              style: const TextStyle(
                color: Colors.white,
                fontSize: 16,
                fontWeight: FontWeight.w600,
              ),
            ),
            const SizedBox(height: 8),
            Text(
              'Начат $startedAtText\nДоставок: $deliveriesText',
              style: const TextStyle(color: Color(0xFFB0B0B0)),
            ),
            if (!isResumable) ...[
              const SizedBox(height: 12),
              const Text(
                'Смена, в которой был начат заказ, уже завершена или '
                'изменилась. Продолжить заказ в текущей смене нельзя — '
                'это исказит учёт дохода, расхода и пробега.',
                style: TextStyle(color: Color(0xFFFFB74D)),
              ),
            ],
          ],
        ),
        actions: isResumable
            ? [
                TextButton(
                  onPressed: () =>
                      Navigator.pop(context, _DraftDialogAction.delete),
                  child: const Text(
                    'Удалить',
                    style: TextStyle(color: Color(0xFF888888)),
                  ),
                ),
                ElevatedButton(
                  onPressed: () =>
                      Navigator.pop(context, _DraftDialogAction.resume),
                  child: const Text(
                    'Продолжить',
                    style: TextStyle(color: Colors.white),
                  ),
                ),
              ]
            : [
                TextButton(
                  onPressed: () =>
                      Navigator.pop(context, _DraftDialogAction.keep),
                  child: const Text(
                    'Оставить',
                    style: TextStyle(color: Color(0xFF888888)),
                  ),
                ),
                ElevatedButton(
                  onPressed: () =>
                      Navigator.pop(context, _DraftDialogAction.delete),
                  style: ElevatedButton.styleFrom(backgroundColor: Colors.red),
                  child: const Text(
                    'Удалить',
                    style: TextStyle(color: Colors.white),
                  ),
                ),
              ],
      ),
    );

    if (action == null || !mounted) return;

    switch (action) {
      case _DraftDialogAction.resume:
        _resumeDraft(draft);
        break;
      case _DraftDialogAction.delete:
        try {
          // Удаляем только этот черновик: остальные активные заказы
          // (мульти-черновики) не должны пропадать.
          await OrderDraftService().clearById(draft.draftId);
          logMessage('🗑️ [HOME] Черновик заказа удалён', category: 'ORDER');
        } catch (e) {
          logMessage('⚠️ [HOME] Ошибка удаления черновика: $e',
              category: 'ORDER', level: LogLevel.error);
        }
        break;
      case _DraftDialogAction.keep:
        // Оставляем черновик как есть (покажется баннером на вкладке «Заказы»).
        break;
    }
  }

  /// Открывает экран маршрута с восстановлением из черновика.
  void _resumeDraft(OrderDraft draft) {
    Navigator.push(
      context,
      MaterialPageRoute(
        builder: (context) => OrderRouteScreen(
          serviceName: draft.serviceName,
          coefficient: draft.coefficient,
          segmentIndex: draft.currentSegment,
          initialDraft: draft,
        ),
      ),
    );
  }

  Color _getLoadFactorColor(double value) {
    final targets = ref.watch(targetsProvider);
    if (value >= targets.loadFactorGreen) return Colors.green;
    if (value >= targets.loadFactorYellow) return Colors.amber;
    return Colors.red;
  }

  Color _getOrdersPerHourColor(double value) {
    final targets = ref.watch(targetsProvider);
    if (value >= targets.ordersPerHourGreen) return Colors.green;
    if (value >= targets.ordersPerHourYellow) return Colors.amber;
    return Colors.red;
  }

  Color _getProfitPerHourColor(double value) {
    final targets = ref.watch(targetsProvider);
    if (value >= targets.profitPerHourGreen) return Colors.green;
    if (value >= targets.profitPerHourYellow) return Colors.amber;
    return Colors.red;
  }

  @override
  Widget build(BuildContext context) {
    if (_isLoading) {
      return const Scaffold(
        backgroundColor: Color(0xFF121212),
        body: Center(
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              CircularProgressIndicator(color: Color(0xFF6C63FF)),
              SizedBox(height: 16),
              Text('Загрузка данных...',
                  style: TextStyle(color: Color(0xFF888888))),
            ],
          ),
        ),
      );
    }

    final authState = ref.watch(authProvider);
    final shiftState = ref.watch(shiftProvider);
    final selectedTab = ref.watch(selectedTabProvider);
    final settings = ref.watch(settingsProvider);

    return Scaffold(
      appBar: AppBar(
        title: const Text('FinFlow Доставка'),
        toolbarHeight: 44,
        actions: [
          IconButton(
            icon: const Icon(Icons.notifications_outlined, size: 20),
            onPressed: () {},
            padding: EdgeInsets.zero,
          ),
          CircleAvatar(
            radius: 12,
            backgroundColor: const Color(0xFF6C63FF),
            child: Text(
              authState.user?.name.isNotEmpty == true
                  ? authState.user!.name[0].toUpperCase()
                  : 'К',
              style: const TextStyle(
                  color: Colors.white,
                  fontSize: 9,
                  fontWeight: FontWeight.bold),
            ),
          ),
          const SizedBox(width: 6),
        ],
      ),
      body: IndexedStack(
        index: selectedTab,
        children: [
          _buildHomeTab(shiftState, settings),
          Navigator(
            key: _navigatorKeys[1],
            onGenerateRoute: (_) =>
                MaterialPageRoute(builder: (_) => const OrdersTab()),
          ),
          Navigator(
            key: _navigatorKeys[2],
            onGenerateRoute: (_) =>
                MaterialPageRoute(builder: (_) => const DirectoriesTab()),
          ),
          Navigator(
            key: _navigatorKeys[3],
            onGenerateRoute: (_) =>
                MaterialPageRoute(builder: (_) => const AnalyticsTab()),
          ),
          Navigator(
            key: _navigatorKeys[4],
            onGenerateRoute: (_) =>
                MaterialPageRoute(builder: (_) => const MoreTab()),
          ),
        ],
      ),
      bottomNavigationBar: BottomNavigationBar(
        currentIndex: selectedTab,
        type: BottomNavigationBarType.fixed,
        onTap: (index) {
          if (index == selectedTab) {
            _navigatorKeys[index]
                .currentState
                ?.popUntil((route) => route.isFirst);
          } else {
            ref.read(selectedTabProvider.notifier).state = index;
          }
        },
        items: List.generate(
          _tabLabels.length,
          (index) => BottomNavigationBarItem(
            icon: Icon(_tabIcons[index]),
            label: _tabLabels[index],
          ),
        ),
      ),
    );
  }

  Widget _buildHomeTab(ShiftState shiftState, SettingsState settings) {
    final fuelCostPerKm = (settings.fuelConsumption / 100) * settings.fuelPrice;
    final totalCostPerKm = fuelCostPerKm + settings.repairCost;

    return Container(
      padding: const EdgeInsets.all(6.0),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Дата и статус смены
          Row(
            children: [
              const Icon(Icons.calendar_today,
                  size: 11, color: Color(0xFF888888)),
              const SizedBox(width: 4),
              Text(
                _getTodayDate(),
                style: const TextStyle(fontSize: 10, color: Color(0xFF888888)),
              ),
              const Spacer(),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                decoration: BoxDecoration(
                  color: shiftState.isActive &&
                          !shiftState.isPaused &&
                          !shiftState.isCompleted
                      ? Colors.green.withOpacity(0.15)
                      : shiftState.isPaused
                          ? Colors.orange.withOpacity(0.15)
                          : Colors.grey.withOpacity(0.15),
                  borderRadius: BorderRadius.circular(6),
                ),
                child: Row(
                  children: [
                    Container(
                      width: 5,
                      height: 5,
                      decoration: BoxDecoration(
                        color: shiftState.isActive &&
                                !shiftState.isPaused &&
                                !shiftState.isCompleted
                            ? Colors.green
                            : shiftState.isPaused
                                ? Colors.orange
                                : Colors.grey,
                        shape: BoxShape.circle,
                      ),
                    ),
                    const SizedBox(width: 4),
                    Text(
                      shiftState.isCompleted
                          ? 'Завершена'
                          : shiftState.isPaused
                              ? 'Приостановлена'
                              : shiftState.isActive
                                  ? 'Активна'
                                  : 'Не начата',
                      style: TextStyle(
                        fontSize: 9,
                        color: shiftState.isCompleted
                            ? Colors.grey
                            : shiftState.isPaused
                                ? Colors.orange
                                : shiftState.isActive
                                    ? Colors.green
                                    : Colors.grey,
                        fontWeight: FontWeight.w500,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),

          // ===== ВЕРХНЯЯ СТРОКА: Время работы | Стоимость км | Время простоя =====
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const _TimeDisplay(),
              _buildCostPerKm(totalCostPerKm),
              const _IdleTimeDisplay(),
            ],
          ),
          const SizedBox(height: 6),

          // ===== ПЕРВАЯ СТРОКА: Количество заказов =====
          const _OrdersCountMetric(),
          const SizedBox(height: 6),

          // ===== ВТОРАЯ И ТРЕТЬЯ СТРОКИ =====
          IntrinsicHeight(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Expanded(
                  flex: 1,
                  child: Column(
                    children: [
                      const _TotalDistanceMetric(),
                      const SizedBox(height: 4),
                      const _IdleDistanceMetric(),
                    ],
                  ),
                ),
                const SizedBox(width: 4),
                Expanded(
                  flex: 1,
                  child: const _ProfitMetric(),
                ),
                const SizedBox(width: 4),
                Expanded(
                  flex: 1,
                  child: Column(
                    children: [
                      const _ProfitPerKmMetric(),
                      const SizedBox(height: 4),
                      const _ProfitPerHourMetric(),
                    ],
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 6),

          const _ExpensesMetric(),
          const SizedBox(height: 6),

          // ===== ДОПОЛНИТЕЛЬНЫЕ МЕТРИКИ ЭФФЕКТИВНОСТИ =====
          IntrinsicHeight(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _buildEfficiencyMetric(
                  shiftState.formattedOrderTime,
                  'Время заказов',
                  Icons.timer,
                  Colors.teal,
                ),
                const SizedBox(width: 4),
                _buildEfficiencyMetric(
                  shiftState.formattedLoadFactor,
                  'Загрузка',
                  Icons.speed,
                  _getLoadFactorColor(shiftState.loadFactor),
                ),
                const SizedBox(width: 4),
                _buildEfficiencyMetric(
                  shiftState.formattedOrdersPerHour,
                  'Заказов/час',
                  Icons.trending_up,
                  _getOrdersPerHourColor(shiftState.ordersPerHour),
                ),
                const SizedBox(width: 4),
                _buildEfficiencyMetric(
                  shiftState.currentWorkTime.inSeconds >= 3600
                      ? '${shiftState.formattedEfficiency} ₽/ч'
                      : '—',
                  'Прибыль/час',
                  Icons.attach_money,
                  shiftState.currentWorkTime.inSeconds >= 3600
                      ? _getProfitPerHourColor(shiftState.efficiency)
                      : Colors.grey,
                ),
              ],
            ),
          ),

          const Expanded(child: SizedBox()),

          SizedBox(
            height: 48,
            width: double.infinity,
            child: _buildShiftButton(shiftState),
          ),
        ],
      ),
    );
  }

  Widget _buildEfficiencyMetric(
      String value, String label, IconData icon, Color color) {
    return Expanded(
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 4, vertical: 6),
        decoration: BoxDecoration(
          color: const Color(0xFF1E1E1E),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(color: const Color(0xFF2C2C2C), width: 0.5),
        ),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(icon, size: 12, color: color),
                const SizedBox(width: 4),
                Text(
                  value,
                  style: const TextStyle(
                    fontSize: 14,
                    fontWeight: FontWeight.bold,
                    color: Colors.white,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ],
            ),
            Text(
              label,
              style: const TextStyle(
                fontSize: 8,
                color: Color(0xFF888888),
              ),
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildShiftButton(ShiftState shiftState) {
    if (shiftState.isCompleted || !shiftState.isActive) {
      return ElevatedButton(
        onPressed: null,
        style: ElevatedButton.styleFrom(
          backgroundColor: Colors.grey,
          foregroundColor: Colors.white,
          shape:
              RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
        ),
        child: const Text(
          'Смена завершена',
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
        ),
      );
    }

    if (shiftState.isPaused) {
      return ElevatedButton(
        onPressed: () async {
          logMessage('🔄 [HOME] Возобновление работы', category: 'SYSTEM');
          final notifier = ref.read(shiftProvider.notifier);
          await notifier.resumeShift();
          if (mounted) {
            await ref.read(dailyStatsProvider.notifier).refresh();
          }
        },
        style: ElevatedButton.styleFrom(
          backgroundColor: Colors.green,
          foregroundColor: Colors.white,
          shape:
              RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
        ),
        child: const Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.play_arrow, size: 20),
            SizedBox(width: 6),
            Text('Возобновить работу',
                style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
          ],
        ),
      );
    } else {
      return ElevatedButton(
        onPressed: () async {
          logMessage('🔄 [HOME] Приостановка работы', category: 'SYSTEM');
          final notifier = ref.read(shiftProvider.notifier);
          await notifier.pauseShift();
          if (mounted) {
            await ref.read(dailyStatsProvider.notifier).refresh();
          }
        },
        style: ElevatedButton.styleFrom(
          backgroundColor: Colors.orange,
          foregroundColor: Colors.white,
          shape:
              RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
        ),
        child: const Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Icon(Icons.pause, size: 20),
            SizedBox(width: 6),
            Text('Приостановить работу',
                style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
          ],
        ),
      );
    }
  }

  String _getTodayDate() {
    final now = DateTime.now();
    const weekdays = [
      'Понедельник',
      'Вторник',
      'Среда',
      'Четверг',
      'Пятница',
      'Суббота',
      'Воскресенье'
    ];
    const months = [
      'января',
      'февраля',
      'марта',
      'апреля',
      'мая',
      'июня',
      'июля',
      'августа',
      'сентября',
      'октября',
      'ноября',
      'декабря'
    ];
    return '${weekdays[now.weekday - 1]}, ${now.day} ${months[now.month - 1]}';
  }

  Widget _buildCostPerKm(double totalCostPerKm) {
    return Text(
      '${totalCostPerKm.toStringAsFixed(2)} ₽/км',
      style: const TextStyle(
        fontSize: 13,
        fontWeight: FontWeight.bold,
        color: Colors.white,
      ),
    );
  }
}

// ============================================================
// КАРТОЧКА МЕТРИКИ
// ============================================================
class _MetricCard extends StatelessWidget {
  final String value;
  final String label;
  final IconData icon;
  final Color color;
  final double? fontSize;

  const _MetricCard({
    required this.value,
    required this.label,
    required this.icon,
    required this.color,
    this.fontSize,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 6),
      decoration: BoxDecoration(
        color: const Color(0xFF1E1E1E),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: const Color(0xFF2C2C2C), width: 0.5),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(icon, size: 14, color: color),
          const SizedBox(width: 4),
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              Text(
                value,
                style: TextStyle(
                  fontSize: fontSize ?? 13,
                  fontWeight: FontWeight.bold,
                  color: Colors.white,
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              Text(
                label,
                style: const TextStyle(
                  fontSize: 8,
                  color: Color(0xFF888888),
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ],
          ),
        ],
      ),
    );
  }
}

// ============================================================
// КОЛИЧЕСТВО ЗАКАЗОВ
// ============================================================
class _OrdersCountMetric extends ConsumerWidget {
  const _OrdersCountMetric({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final count = ref.watch(
      dailyStatsProvider.select((stats) => stats.ordersCount),
    );

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
      decoration: BoxDecoration(
        color: const Color(0xFF1E1E1E),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: const Color(0xFF2C2C2C), width: 0.5),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const Icon(Icons.shopping_bag, size: 18, color: Color(0xFF6C63FF)),
          const SizedBox(width: 6),
          Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    '$count',
                    style: const TextStyle(
                      fontSize: 20,
                      fontWeight: FontWeight.bold,
                      color: Colors.white,
                    ),
                  ),
                  const SizedBox(width: 6),
                  Text(
                    _getOrdersText(count),
                    style: const TextStyle(
                      fontSize: 13,
                      color: Color(0xFF888888),
                    ),
                  ),
                ],
              ),
              // Метрика = завершённые заказы текущей смены (серверный агрегат)
              const Text(
                'за смену',
                style: TextStyle(
                  fontSize: 9,
                  color: Color(0xFF888888),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  String _getOrdersText(int count) {
    if (count % 10 == 1 && count % 100 != 11) return 'заказ';
    if (count % 10 >= 2 &&
        count % 10 <= 4 &&
        (count % 100 < 10 || count % 100 >= 20)) return 'заказа';
    return 'заказов';
  }
}

// ============================================================
// ДОХОД
// ============================================================
class _ProfitMetric extends ConsumerStatefulWidget {
  const _ProfitMetric({super.key});

  @override
  ConsumerState<_ProfitMetric> createState() => _ProfitMetricState();
}

class _ProfitMetricState extends ConsumerState<_ProfitMetric> {
  Timer? _timer;
  String _value = '0 ₽';

  @override
  void initState() {
    super.initState();
    _updateValue();
    _timer =
        Timer.periodic(const Duration(seconds: 1), (timer) => _updateValue());
  }

  void _updateValue() {
    final stats = ref.read(dailyStatsProvider);
    final newValue = '${stats.netProfit.toStringAsFixed(0)} ₽';
    if (_value != newValue) {
      setState(() => _value = newValue);
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 6),
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [
            const Color(0xFF6C63FF).withOpacity(0.2),
            const Color(0xFF6C63FF).withOpacity(0.05),
          ],
        ),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(
            color: const Color(0xFF6C63FF).withOpacity(0.3), width: 1),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.center,
        mainAxisAlignment: MainAxisAlignment.center,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              const Icon(Icons.trending_up, size: 16, color: Color(0xFF6C63FF)),
              const SizedBox(width: 4),
              Text(
                _value,
                style: const TextStyle(
                  fontSize: 22,
                  fontWeight: FontWeight.bold,
                  color: Colors.green,
                ),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ],
          ),
          const Text(
            'Доход',
            style: TextStyle(
              fontSize: 8,
              color: Color(0xFF888888),
            ),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ],
      ),
    );
  }
}

// ============================================================
// ПРОБЕГ
// ============================================================
class _TotalDistanceMetric extends ConsumerStatefulWidget {
  const _TotalDistanceMetric({super.key});

  @override
  ConsumerState<_TotalDistanceMetric> createState() =>
      _TotalDistanceMetricState();
}

class _TotalDistanceMetricState extends ConsumerState<_TotalDistanceMetric> {
  Timer? _timer;
  String _value = '0.0 км';

  @override
  void initState() {
    super.initState();
    _updateValue();
    _timer =
        Timer.periodic(const Duration(seconds: 1), (timer) => _updateValue());
  }

  void _updateValue() {
    final stats = ref.read(dailyStatsProvider);
    final newValue = '${stats.totalDistance.toStringAsFixed(1)} км';
    if (_value != newValue) {
      setState(() => _value = newValue);
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: _MetricCard(
        value: _value,
        label: 'Пробег',
        icon: Icons.route,
        color: Colors.blue,
        fontSize: 13,
      ),
    );
  }
}

// ============================================================
// ХОЛОСТОЙ ПРОБЕГ
// ============================================================
class _IdleDistanceMetric extends ConsumerStatefulWidget {
  const _IdleDistanceMetric({super.key});

  @override
  ConsumerState<_IdleDistanceMetric> createState() =>
      _IdleDistanceMetricState();
}

class _IdleDistanceMetricState extends ConsumerState<_IdleDistanceMetric> {
  Timer? _timer;
  String _value = '0.0 км';

  @override
  void initState() {
    super.initState();
    _updateValue();
    _timer =
        Timer.periodic(const Duration(seconds: 1), (timer) => _updateValue());
  }

  void _updateValue() {
    final stats = ref.read(dailyStatsProvider);
    final newValue = '${stats.totalIdleDistance.toStringAsFixed(1)} км';
    if (_value != newValue) {
      setState(() => _value = newValue);
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: _MetricCard(
        value: _value,
        label: 'Холостой',
        icon: Icons.ev_station,
        color: Colors.orange,
        fontSize: 13,
      ),
    );
  }
}

// ============================================================
// ПРИБЫЛЬ НА КМ
// ============================================================
class _ProfitPerKmMetric extends ConsumerStatefulWidget {
  const _ProfitPerKmMetric({super.key});

  @override
  ConsumerState<_ProfitPerKmMetric> createState() => _ProfitPerKmMetricState();
}

class _ProfitPerKmMetricState extends ConsumerState<_ProfitPerKmMetric> {
  Timer? _timer;
  String _value = '0.00 ₽/км';

  @override
  void initState() {
    super.initState();
    _updateValue();
    _timer =
        Timer.periodic(const Duration(seconds: 1), (timer) => _updateValue());
  }

  void _updateValue() {
    final stats = ref.read(dailyStatsProvider);
    String newValue;
    if (stats.totalDistance <= 0) {
      newValue = '0.00 ₽/км';
    } else {
      newValue =
          '${(stats.netProfit / stats.totalDistance).toStringAsFixed(2)} ₽/км';
    }
    if (_value != newValue) {
      setState(() => _value = newValue);
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: _MetricCard(
        value: _value,
        label: 'Прибыль на км',
        icon: Icons.speed,
        color: Colors.cyan,
        fontSize: 12,
      ),
    );
  }
}

// ============================================================
// ПРИБЫЛЬ ЗА ЧАС (СТАРАЯ ВЕРСИЯ, НО ОСТАВЛЯЕМ ДЛЯ СОВМЕСТИМОСТИ)
// ============================================================
class _ProfitPerHourMetric extends ConsumerStatefulWidget {
  const _ProfitPerHourMetric({super.key});

  @override
  ConsumerState<_ProfitPerHourMetric> createState() =>
      _ProfitPerHourMetricState();
}

class _ProfitPerHourMetricState extends ConsumerState<_ProfitPerHourMetric> {
  Timer? _timer;
  String _value = '—';

  @override
  void initState() {
    super.initState();
    _updateValue();
    _timer =
        Timer.periodic(const Duration(seconds: 1), (timer) => _updateValue());
  }

  void _updateValue() {
    final stats = ref.read(dailyStatsProvider);
    String newValue;
    if (stats.totalWorkTime.inSeconds < 3600) {
      newValue = '—';
    } else {
      final hours = stats.totalWorkTime.inSeconds / 3600.0;
      if (hours <= 0) {
        newValue = '—';
      } else {
        newValue = '${(stats.netProfit / hours).toStringAsFixed(2)} ₽/ч';
      }
    }
    if (_value != newValue) {
      setState(() => _value = newValue);
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: _MetricCard(
        value: _value,
        label: 'Прибыль за час',
        icon: Icons.access_time,
        color: Colors.purpleAccent,
        fontSize: 12,
      ),
    );
  }
}

// ============================================================
// РАСХОД
// ============================================================
class _ExpensesMetric extends ConsumerStatefulWidget {
  const _ExpensesMetric({super.key});

  @override
  ConsumerState<_ExpensesMetric> createState() => _ExpensesMetricState();
}

class _ExpensesMetricState extends ConsumerState<_ExpensesMetric> {
  Timer? _timer;
  String _value = '0 ₽';

  @override
  void initState() {
    super.initState();
    _updateValue();
    _timer =
        Timer.periodic(const Duration(seconds: 1), (timer) => _updateValue());
  }

  void _updateValue() {
    final stats = ref.read(dailyStatsProvider);
    final newValue = '${stats.totalExpenses.toStringAsFixed(0)} ₽';
    if (_value != newValue) {
      setState(() => _value = newValue);
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
      decoration: BoxDecoration(
        color: const Color(0xFF1E1E1E),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: const Color(0xFF2C2C2C), width: 0.5),
      ),
      child: Row(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          const Icon(Icons.money_off, size: 18, color: Colors.red),
          const SizedBox(width: 6),
          Text(
            _value,
            style: const TextStyle(
              fontSize: 20,
              fontWeight: FontWeight.bold,
              color: Colors.red,
            ),
          ),
          const SizedBox(width: 6),
          const Text(
            'Расход',
            style: TextStyle(
              fontSize: 13,
              color: Color(0xFF888888),
            ),
          ),
        ],
      ),
    );
  }
}

// ============================================================
// ВРЕМЯ РАБОТЫ
// ============================================================
class _TimeDisplay extends ConsumerStatefulWidget {
  const _TimeDisplay({super.key});

  @override
  ConsumerState<_TimeDisplay> createState() => _TimeDisplayState();
}

class _TimeDisplayState extends ConsumerState<_TimeDisplay> {
  Timer? _timer;
  String _formattedTime = '00:00:00';

  @override
  void initState() {
    super.initState();
    _updateTime();
    _timer =
        Timer.periodic(const Duration(seconds: 1), (timer) => _updateTime());
  }

  void _updateTime() {
    final shiftState = ref.read(shiftProvider);
    final newTime = shiftState.formattedWorkTime;
    if (_formattedTime != newTime) {
      setState(() => _formattedTime = newTime);
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        const Icon(Icons.access_time, size: 14, color: Color(0xFF888888)),
        const SizedBox(width: 4),
        Text(
          _formattedTime,
          style: const TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.bold,
            color: Colors.white,
          ),
        ),
      ],
    );
  }
}

// ============================================================
// ВРЕМЯ ПРОСТОЯ
// ============================================================
class _IdleTimeDisplay extends ConsumerStatefulWidget {
  const _IdleTimeDisplay({super.key});

  @override
  ConsumerState<_IdleTimeDisplay> createState() => _IdleTimeDisplayState();
}

class _IdleTimeDisplayState extends ConsumerState<_IdleTimeDisplay> {
  Timer? _timer;
  String _formattedTime = '00:00:00';

  @override
  void initState() {
    super.initState();
    _updateTime();
    _timer =
        Timer.periodic(const Duration(seconds: 1), (timer) => _updateTime());
  }

  void _updateTime() {
    final shiftState = ref.read(shiftProvider);
    final newTime = shiftState.formattedIdleTime;
    if (_formattedTime != newTime) {
      setState(() => _formattedTime = newTime);
    }
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        const Icon(Icons.timer_off, size: 14, color: Color(0xFF888888)),
        const SizedBox(width: 4),
        Text(
          _formattedTime,
          style: const TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.bold,
            color: Colors.white,
          ),
        ),
      ],
    );
  }
}

/// Действие пользователя в диалоге черновика заказа.
enum _DraftDialogAction {
  /// Продолжить заказ (восстановить из черновика).
  resume,

  /// Удалить черновик.
  delete,

  /// Оставить черновик как есть (не восстанавливать).
  keep,
}
