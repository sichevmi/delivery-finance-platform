import 'package:flutter_riverpod/flutter_riverpod.dart';

/// Реестр активных (незавершённых) заказов: `draftId → на паузе ли заказ`.
///
/// Нужен для расчёта холостого пробега: пока есть хотя бы один заказ,
/// который «едет» (не на паузе), холостой не считается. Если все заказы
/// на паузе или заказов нет — машина считается свободной и пробег холостой.
class OrderActivityNotifier extends StateNotifier<Map<String, bool>> {
  OrderActivityNotifier() : super(const {});

  /// Заказ открыт/создан — считается активным (не на паузе).
  void register(String draftId) {
    if (draftId.isEmpty) return;
    state = {...state, draftId: false};
  }

  /// Поставить/снять паузу заказа.
  void setPaused(String draftId, bool isPaused) {
    if (draftId.isEmpty) return;
    if (!state.containsKey(draftId) && !isPaused) {
      state = {...state, draftId: false};
      return;
    }
    state = {...state, draftId: isPaused};
  }

  /// Заказ завершён/отменён — убрать из реестра.
  void unregister(String draftId) {
    if (draftId.isEmpty || !state.containsKey(draftId)) return;
    final next = Map<String, bool>.from(state)..remove(draftId);
    state = next;
  }
}

final orderActivityProvider =
    StateNotifierProvider<OrderActivityNotifier, Map<String, bool>>(
  (ref) => OrderActivityNotifier(),
);

/// Есть ли заказ, который «едет» (не на паузе).
///
/// - пустой реестр → false (заказов нет, холостой считается);
/// - все на паузе → false (холостой считается);
/// - есть хотя бы один не на паузе → true (холостой не считается).
bool hasDrivingOrderFrom(Map<String, bool> activity) {
  return activity.values.any((isPaused) => !isPaused);
}

final hasDrivingOrderProvider = Provider<bool>((ref) {
  return hasDrivingOrderFrom(ref.watch(orderActivityProvider));
});
