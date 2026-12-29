import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import 'package:delivery_app/logger.dart';
import 'package:delivery_app/core/services/api_service.dart';
import 'package:delivery_app/features/delivery/models/order.dart';
import 'package:delivery_app/features/delivery/providers/shift_provider.dart';
import 'package:delivery_app/features/delivery/services/order_draft_service.dart';
import '../screens/order_creation_screen.dart';
import '../screens/order_route_screen.dart';

class OrdersTab extends ConsumerStatefulWidget {
  const OrdersTab({super.key});

  @override
  ConsumerState<OrdersTab> createState() => _OrdersTabState();
}

class _OrdersTabState extends ConsumerState<OrdersTab> {
  final GlobalKey<_DraftBannerState> _draftBannerKey =
      GlobalKey<_DraftBannerState>();

  List<Order> _unfinished = [];
  List<Order> _history = [];
  bool _loading = true;
  String? _error;

  static final DateFormat _dateFormat = DateFormat('dd.MM.yyyy HH:mm');

  @override
  void initState() {
    super.initState();
    _loadOrders();
  }

  /// Загрузка заказов с сервера: незавершённые (in_progress/paused) и история.
  Future<void> _loadOrders() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final api = ApiService();
      final results = await Future.wait([
        api.getOrders(status: 'in_progress,paused'),
        api.getOrders(status: 'completed,cancelled'),
      ]);
      if (!mounted) return;
      setState(() {
        _unfinished = results[0];
        _history = results[1];
        _loading = false;
      });
    } catch (e) {
      logMessage('⚠️ [ORDERS] Ошибка загрузки заказов: $e',
          category: 'ORDER', level: LogLevel.error);
      if (!mounted) return;
      setState(() {
        _error = 'Не удалось загрузить заказы';
        _loading = false;
      });
    }
  }

  String _formatDateTime(DateTime? dt) =>
      dt == null ? '—' : _dateFormat.format(dt.toLocal());

  int _completedDeliveriesCount(Order order) =>
      order.deliveries.where((d) => d.status != 'cancelled').length;

  String _statusLabel(String status) {
    switch (status) {
      case 'in_progress':
        return 'В работе';
      case 'paused':
        return 'На паузе';
      case 'completed':
        return 'Завершён';
      case 'cancelled':
        return 'Отменён';
      default:
        return status;
    }
  }

  Color _statusColor(String status) {
    switch (status) {
      case 'in_progress':
        return Colors.orange;
      case 'paused':
        return Colors.grey;
      case 'completed':
        return Colors.green;
      case 'cancelled':
        return Colors.red;
      default:
        return Colors.grey;
    }
  }

  /// «Продолжить» серверный заказ: локальный черновик того же clientUuid
  /// (мульти-черновики: у каждого заказа свой слот) или черновик,
  /// восстановленный из серверного заказа.
  Future<void> _resumeOrder(Order order) async {
    final draftService = ref.read(orderDraftServiceProvider);
    final clientUuid = order.clientUuid;
    final OrderDraft? localDraft = clientUuid != null && clientUuid.isNotEmpty
        ? await draftService.loadById(clientUuid)
        : await draftService.load();
    final OrderDraft draft;
    if (localDraft != null) {
      draft = localDraft;
    } else {
      draft = OrderDraft.fromServerOrder(order);
      await draftService.save(draft);
    }
    if (!mounted) return;
    await Navigator.push(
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
    if (!mounted) return;
    _draftBannerKey.currentState?.reload();
    await _loadOrders();
  }

  /// «Отменить» серверный заказ (PATCH /orders/{id} → cancelled).
  Future<void> _cancelOrder(Order order) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: const Color(0xFF1E1E1E),
        title:
            const Text('Отмена заказа', style: TextStyle(color: Colors.white)),
        content: Text(
          'Отменить незавершённый заказ '
          '«${order.serviceName.isEmpty ? 'Заказ' : order.serviceName}»?',
          style: const TextStyle(color: Color(0xFFB0B0B0)),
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
    if (confirmed != true || !mounted) return;
    try {
      await ApiService().updateOrderStatus(order.id, 'cancelled');
      // Локальный черновик этого заказа больше не актуален.
      final draftService = ref.read(orderDraftServiceProvider);
      final localDraft = await draftService.load();
      if (localDraft != null &&
          order.clientUuid != null &&
          localDraft.draftId == order.clientUuid) {
        await draftService.clear();
      }
      if (!mounted) return;
      _draftBannerKey.currentState?.reload();
      await _loadOrders();
    } catch (e) {
      logMessage('⚠️ [ORDERS] Ошибка отмены заказа: $e',
          category: 'ORDER', level: LogLevel.error);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Не удалось отменить заказ'),
          backgroundColor: Colors.red,
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: _loadOrders,
      child: SingleChildScrollView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            _DraftBanner(key: _draftBannerKey),
            if (_unfinished.isNotEmpty) ...[
              const Text(
                'Незавершённые заказы',
                style: TextStyle(
                  fontSize: 18,
                  fontWeight: FontWeight.w600,
                ),
              ),
              const SizedBox(height: 12),
              ..._unfinished.map(_buildUnfinishedCard),
              const SizedBox(height: 24),
            ],
            const Text(
              'Создать заказ',
              style: TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w600,
              ),
            ),
            const SizedBox(height: 12),
            GridView.count(
              shrinkWrap: true,
              physics: const NeverScrollableScrollPhysics(),
              crossAxisCount: 2,
              crossAxisSpacing: 12,
              mainAxisSpacing: 12,
              childAspectRatio: 2.8,
              children: [
                _buildServiceButton(
                  context: context,
                  icon: Icons.storefront,
                  label: 'Группа Х5',
                  color: Colors.orange,
                  gradient: const LinearGradient(
                    colors: [Colors.orange, Colors.deepOrange],
                  ),
                ),
                _buildServiceButton(
                  context: context,
                  icon: Icons.shopping_bag,
                  label: 'Вайлдберриз',
                  color: Colors.deepPurple,
                  gradient: const LinearGradient(
                    colors: [Colors.deepPurple, Colors.purple],
                  ),
                ),
                _buildServiceButton(
                  context: context,
                  icon: Icons.local_taxi,
                  label: 'Яндекс',
                  color: Colors.blue.shade700,
                  gradient: const LinearGradient(
                    colors: [Colors.blue, Colors.lightBlue],
                  ),
                ),
                _buildServiceButton(
                  context: context,
                  icon: Icons.local_grocery_store,
                  label: 'Магнит',
                  color: Colors.red.shade700,
                  gradient: LinearGradient(
                    colors: [Colors.red.shade700, Colors.orange.shade800],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 24),
            const Text(
              'История заказов',
              style: TextStyle(
                fontSize: 18,
                fontWeight: FontWeight.w600,
              ),
            ),
            const SizedBox(height: 12),
            if (_loading)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 24),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (_error != null)
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 16),
                child: Column(
                  children: [
                    Text(
                      _error!,
                      style: const TextStyle(color: Color(0xFF888888)),
                    ),
                    const SizedBox(height: 8),
                    TextButton(
                      onPressed: _loadOrders,
                      child: const Text('Повторить'),
                    ),
                  ],
                ),
              )
            else if (_history.isEmpty)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 16),
                child: Text(
                  'Заказов пока нет',
                  style: TextStyle(color: Color(0xFF888888)),
                ),
              )
            else
              ListView.separated(
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                itemCount: _history.length,
                separatorBuilder: (_, __) => const SizedBox(height: 8),
                itemBuilder: (context, index) =>
                    _buildHistoryCard(_history[index]),
              ),
          ],
        ),
      ),
    );
  }

  Widget _buildServiceButton({
    required BuildContext context,
    required IconData icon,
    required String label,
    required Color color,
    required Gradient gradient,
  }) {
    return Container(
      decoration: BoxDecoration(
        gradient: gradient,
        borderRadius: BorderRadius.circular(16),
        boxShadow: [
          BoxShadow(
            color: color.withOpacity(0.4),
            blurRadius: 8,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: ElevatedButton.icon(
        onPressed: () async {
          await Navigator.push(
            context,
            MaterialPageRoute(
              builder: (context) => OrderCreationScreen(
                serviceName: label,
              ),
            ),
          );
          if (!mounted) return;
          _draftBannerKey.currentState?.reload();
          await _loadOrders();
        },
        icon: Icon(
          icon,
          size: 22,
          color: Colors.white,
        ),
        label: Text(
          label,
          style: const TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.bold,
            color: Colors.white,
          ),
        ),
        style: ElevatedButton.styleFrom(
          backgroundColor: Colors.transparent,
          foregroundColor: Colors.white,
          shadowColor: Colors.transparent,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
          ),
          padding: const EdgeInsets.symmetric(vertical: 14),
        ),
      ),
    );
  }

  /// Карточка незавершённого заказа (сервер: in_progress/paused).
  Widget _buildUnfinishedCard(Order order) {
    final serviceName = order.serviceName.isEmpty ? 'Заказ' : order.serviceName;
    final color = _statusColor(order.status);
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: const Color(0xFF1E1E1E),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFF2C2C2C), width: 1),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.pending_actions, size: 20, color: color),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  serviceName,
                  style: const TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w600,
                    color: Colors.white,
                  ),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                decoration: BoxDecoration(
                  color: color.withOpacity(0.15),
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Text(
                  _statusLabel(order.status),
                  style: TextStyle(
                    fontSize: 11,
                    color: color,
                    fontWeight: FontWeight.w500,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            'Начат: ${_formatDateTime(order.startAt)}',
            style: const TextStyle(fontSize: 13, color: Color(0xFFB0B0B0)),
          ),
          const SizedBox(height: 2),
          Text(
            'Доставок: ${_completedDeliveriesCount(order)}',
            style: const TextStyle(fontSize: 13, color: Color(0xFF888888)),
          ),
          const SizedBox(height: 10),
          Row(
            mainAxisAlignment: MainAxisAlignment.end,
            children: [
              TextButton(
                onPressed: () => _cancelOrder(order),
                child: const Text(
                  'Отменить',
                  style: TextStyle(color: Color(0xFFE57373)),
                ),
              ),
              const SizedBox(width: 8),
              ElevatedButton(
                onPressed: () => _resumeOrder(order),
                child: const Text(
                  'Продолжить',
                  style: TextStyle(color: Colors.white),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  /// Карточка истории (сервер: completed/cancelled).
  Widget _buildHistoryCard(Order order) {
    final serviceName = order.serviceName.isEmpty ? 'Заказ' : order.serviceName;
    final color = _statusColor(order.status);
    final deliveries = _completedDeliveriesCount(order);
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: const Color(0xFF1E1E1E),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFF2C2C2C), width: 1),
      ),
      child: Row(
        children: [
          Container(
            width: 44,
            height: 44,
            decoration: BoxDecoration(
              color: color.withOpacity(0.15),
              borderRadius: BorderRadius.circular(10),
            ),
            child: Center(
              child: Icon(Icons.receipt_long, size: 20, color: color),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        serviceName,
                        style: const TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w600,
                          color: Colors.white,
                        ),
                      ),
                    ),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 8,
                        vertical: 2,
                      ),
                      decoration: BoxDecoration(
                        color: color.withOpacity(0.15),
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: Text(
                        _statusLabel(order.status),
                        style: TextStyle(
                          fontSize: 11,
                          color: color,
                          fontWeight: FontWeight.w500,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  '${_formatDateTime(order.startAt)} • доставок: $deliveries',
                  style: const TextStyle(
                    fontSize: 12,
                    color: Color(0xFF888888),
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  'Доход: ${order.totalIncome.toStringAsFixed(2)} • '
                  'Расход: ${order.totalExpenses.toStringAsFixed(2)} • '
                  'Прибыль: ${order.netProfit.toStringAsFixed(2)}',
                  style: const TextStyle(
                    fontSize: 12,
                    color: Color(0xFF6C63FF),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Баннер «Незавершённый заказ» вверху вкладки «Заказы».
///
/// Показывает карточку, только если в [OrderDraftService] есть черновик.
/// Логика кнопок та же, что в диалоге на главном экране
/// ([evaluateOrderDraft]): та же активная смена → «Продолжить»/«Удалить»,
/// осиротевший черновик → «Оставить»/«Удалить» (не восстанавливаем).
class _DraftBanner extends ConsumerStatefulWidget {
  const _DraftBanner({super.key});

  @override
  ConsumerState<_DraftBanner> createState() => _DraftBannerState();
}

class _DraftBannerState extends ConsumerState<_DraftBanner> {
  OrderDraft? _draft;
  bool _loaded = false;
  bool _hidden = false;

  @override
  void initState() {
    super.initState();
    _loadDraft();
  }

  /// Публичное обновление баннера (например, после отмены заказа в списке).
  Future<void> reload() => _loadDraft();

  Future<void> _loadDraft() async {
    try {
      final draft = await ref.read(orderDraftServiceProvider).load();
      if (!mounted) return;
      setState(() {
        _draft = draft;
        _loaded = true;
        if (draft == null) _hidden = false;
      });
    } catch (e) {
      logMessage('⚠️ [ORDERS] Ошибка загрузки черновика: $e',
          category: 'ORDER', level: LogLevel.error);
      if (!mounted) return;
      setState(() => _loaded = true);
    }
  }

  Future<void> _resume(OrderDraft draft) async {
    await Navigator.push(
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
    if (!mounted) return;
    _hidden = false;
    await _loadDraft();
  }

  Future<void> _deleteDraft() async {
    try {
      await ref.read(orderDraftServiceProvider).clear();
      logMessage('🗑️ [ORDERS] Черновик заказа удалён', category: 'ORDER');
    } catch (e) {
      logMessage('⚠️ [ORDERS] Ошибка удаления черновика: $e',
          category: 'ORDER', level: LogLevel.error);
    }
    if (!mounted) return;
    setState(() {
      _draft = null;
      _hidden = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    // Перечитываем черновик при смене состояния смены (старт/завершение).
    ref.listen<ShiftState>(shiftProvider, (_, __) {
      if (!_hidden) _loadDraft();
    });

    final draft = _draft;
    if (!_loaded || draft == null || _hidden) {
      return const SizedBox.shrink();
    }

    final shiftState = ref.watch(shiftProvider);
    final decision = evaluateOrderDraft(
      draft: draft,
      activeShiftId: shiftState.shiftId,
      isShiftActive: shiftState.isActive,
      isShiftPaused: shiftState.isPaused,
      isShiftCompleted: shiftState.isCompleted,
    );
    final isResumable = decision == OrderDraftDecision.resumable;
    final startedAtText = formatDraftStartTime(draft.orderStartAt);
    final serviceName = draft.serviceName.isEmpty ? 'Заказ' : draft.serviceName;
    final accent =
        isResumable ? const Color(0xFFE67E22) : const Color(0xFF888888);

    return Container(
      margin: const EdgeInsets.only(bottom: 16),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: const Color(0xFF1E1E1E),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(
          color: isResumable ? accent : const Color(0xFF555555),
          width: 1,
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.pending_actions, size: 20, color: accent),
              const SizedBox(width: 8),
              const Expanded(
                child: Text(
                  'Незавершённый заказ',
                  style: TextStyle(
                    fontSize: 15,
                    fontWeight: FontWeight.w600,
                    color: Colors.white,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            '$serviceName, $startedAtText',
            style: const TextStyle(fontSize: 13, color: Color(0xFFB0B0B0)),
          ),
          const SizedBox(height: 2),
          Text(
            'Доставок: ${draft.completedDeliveries.length}',
            style: const TextStyle(fontSize: 13, color: Color(0xFF888888)),
          ),
          if (!isResumable) ...[
            const SizedBox(height: 8),
            const Text(
              'Смена, в которой был начат заказ, уже завершена или изменилась. '
              'Продолжить заказ в текущей смене нельзя.',
              style: TextStyle(fontSize: 12, color: Color(0xFFFFB74D)),
            ),
          ],
          const SizedBox(height: 10),
          _buildActions(draft, isResumable),
        ],
      ),
    );
  }

  Widget _buildActions(OrderDraft draft, bool isResumable) {
    return Row(
      mainAxisAlignment: MainAxisAlignment.end,
      children: isResumable
          ? [
              TextButton(
                onPressed: _deleteDraft,
                child: const Text(
                  'Удалить',
                  style: TextStyle(color: Color(0xFF888888)),
                ),
              ),
              const SizedBox(width: 8),
              ElevatedButton(
                onPressed: () => _resume(draft),
                child: const Text(
                  'Продолжить',
                  style: TextStyle(color: Colors.white),
                ),
              ),
            ]
          : [
              TextButton(
                // Скрываем баннер до конца сессии, черновик не удаляем.
                onPressed: () => setState(() => _hidden = true),
                child: const Text(
                  'Оставить',
                  style: TextStyle(color: Color(0xFF888888)),
                ),
              ),
              const SizedBox(width: 8),
              ElevatedButton(
                onPressed: _deleteDraft,
                style: ElevatedButton.styleFrom(backgroundColor: Colors.red),
                child: const Text(
                  'Удалить',
                  style: TextStyle(color: Colors.white),
                ),
              ),
            ],
    );
  }
}
