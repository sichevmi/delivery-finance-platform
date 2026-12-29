import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:delivery_app/logger.dart';

/// Индекс вкладки «Заказы» в нижней навигации (см. `_tabLabels` в home_screen).
///
/// Используется, чтобы с экрана заказа возвращаться именно в «Заказы», а не
/// на экран выбора коэффициентов.
const int kOrdersTabIndex = 1;

final selectedTabProvider = StateProvider<int>((ref) => 0);
