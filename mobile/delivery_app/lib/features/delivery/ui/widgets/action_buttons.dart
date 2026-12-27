import 'package:flutter/material.dart';
import 'package:delivery_app/features/delivery/ui/widgets/hold_to_confirm.dart';

class ActionButtons extends StatelessWidget {
  final int currentSegment;
  final int deliveryNumber;
  final bool isWeightValid;
  final VoidCallback onMainAction;

  /// Возврат в магазин (сегмент 3) — на одной строке с «Завершить доставку».
  final VoidCallback? onReturnToShop;

  const ActionButtons({
    super.key,
    required this.currentSegment,
    required this.deliveryNumber,
    required this.isWeightValid,
    required this.onMainAction,
    this.onReturnToShop,
  });

  @override
  Widget build(BuildContext context) {
    final deliveryLabel = deliveryNumber > 1 ? ' #$deliveryNumber' : '';

    // Все сегменты — подтверждение удержанием (защита от случайного нажатия).
    switch (currentSegment) {
      case 0:
        return HoldToConfirm(
          label: 'Получить бандероль',
          icon: Icons.inventory_2_outlined,
          onConfirmed: onMainAction,
        );
      case 1:
        return HoldToConfirm(
          label: 'Выехал к получателю$deliveryLabel',
          icon: Icons.directions_car,
          enabled: isWeightValid,
          onConfirmed: onMainAction,
        );
      case 2:
        return HoldToConfirm(
          label: 'Выдать бандероль$deliveryLabel',
          icon: Icons.inventory_2_outlined,
          onConfirmed: onMainAction,
        );
      case 3:
        // «Возврат в магазин» и «Завершить доставку» — на одной строке.
        return Row(
          children: [
            if (onReturnToShop != null) ...[
              Expanded(
                child: HoldToConfirm(
                  label: 'Возврат в магазин',
                  icon: Icons.assignment_return,
                  accentColor: Colors.orange,
                  textColor: Colors.orange,
                  borderColor: Colors.orange,
                  fontSize: 13,
                  maxLines: 2,
                  onConfirmed: onReturnToShop!,
                ),
              ),
              const SizedBox(width: 10),
            ],
            Expanded(
              child: HoldToConfirm(
                label: 'Завершить доставку$deliveryLabel',
                icon: Icons.check_circle_outline,
                fontSize: 13,
                maxLines: 2,
                onConfirmed: onMainAction,
              ),
            ),
          ],
        );
      default:
        return const SizedBox.shrink();
    }
  }
}
