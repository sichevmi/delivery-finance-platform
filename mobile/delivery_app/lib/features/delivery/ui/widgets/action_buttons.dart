import 'package:flutter/material.dart';
import 'package:delivery_app/features/delivery/ui/widgets/slide_to_confirm.dart';

class ActionButtons extends StatelessWidget {
  final int currentSegment;
  final int deliveryNumber;
  final bool isWeightValid;
  final VoidCallback onMainAction;

  const ActionButtons({
    super.key,
    required this.currentSegment,
    required this.deliveryNumber,
    required this.isWeightValid,
    required this.onMainAction,
  });

  @override
  Widget build(BuildContext context) {
    final deliveryLabel = deliveryNumber > 1 ? ' #$deliveryNumber' : '';

    // Сегменты 1 и 3 — защита от случайного нажатия (свайп слева направо).
    switch (currentSegment) {
      case 1:
        return SizedBox(
          width: double.infinity,
          child: SlideToConfirm(
            label: 'Выехал к получателю$deliveryLabel',
            icon: Icons.directions_car,
            enabled: isWeightValid,
            onConfirmed: onMainAction,
          ),
        );
      case 3:
        return SizedBox(
          width: double.infinity,
          child: SlideToConfirm(
            label: 'Завершить доставку$deliveryLabel',
            icon: Icons.check_circle_outline,
            enabled: true,
            onConfirmed: onMainAction,
          ),
        );
    }

    String mainButtonText = 'Получить бандероль';
    switch (currentSegment) {
      case 0:
        mainButtonText = 'Получить бандероль';
        break;
      case 2:
        mainButtonText = 'Выдать бандероль$deliveryLabel';
        break;
    }

    return SizedBox(
      width: double.infinity,
      child: ElevatedButton(
        onPressed: onMainAction,
        style: ElevatedButton.styleFrom(
          backgroundColor: const Color(0xFF6C63FF),
          foregroundColor: Colors.white,
          padding: const EdgeInsets.symmetric(vertical: 14),
          shape:
              RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
        ),
        child: Text(
          mainButtonText,
          style: const TextStyle(
            fontSize: 15,
            fontWeight: FontWeight.w600,
            color: Colors.white,
          ),
        ),
      ),
    );
  }
}
