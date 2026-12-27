import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

/// Кнопка подтверждения удержанием (press-and-hold).
///
/// Пользователь нажимает и удерживает кнопку [holdDuration]; по мере удержания
/// дорожка заливается слева направо. Действие [onConfirmed] срабатывает только
/// при достижении прогресса 100%. Если отпустить раньше — прогресс сбрасывается,
/// действие не выполняется.
class HoldToConfirm extends StatefulWidget {
  final String label;
  final IconData icon;
  final VoidCallback onConfirmed;
  final bool enabled;
  final double height;
  final Duration holdDuration;
  final double fontSize;
  final int maxLines;

  final Color trackColor;
  final Color accentColor;
  final Color textColor;
  final Color borderColor;

  const HoldToConfirm({
    super.key,
    required this.label,
    required this.onConfirmed,
    this.icon = Icons.check,
    this.enabled = true,
    this.height = 52,
    this.holdDuration = const Duration(milliseconds: 1500),
    this.fontSize = 15,
    this.maxLines = 1,
    this.trackColor = const Color(0xFF2C2C2C),
    this.accentColor = const Color(0xFF6C63FF),
    this.textColor = Colors.white,
    this.borderColor = Colors.transparent,
  });

  @override
  State<HoldToConfirm> createState() => _HoldToConfirmState();
}

class _HoldToConfirmState extends State<HoldToConfirm>
    with SingleTickerProviderStateMixin {
  static const Duration _returnDuration = Duration(milliseconds: 180);
  static const Duration _resetDelay = Duration(milliseconds: 250);

  late final AnimationController _controller;
  bool _confirmed = false;
  Timer? _resetTimer;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: widget.holdDuration,
      reverseDuration: _returnDuration,
    )..addStatusListener(_onStatusChanged);
  }

  @override
  void didUpdateWidget(covariant HoldToConfirm oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.holdDuration != widget.holdDuration) {
      _controller.duration = widget.holdDuration;
    }
    final enabledChanged = oldWidget.enabled != widget.enabled;
    final labelChanged = oldWidget.label != widget.label;
    if (!widget.enabled || enabledChanged || labelChanged) {
      _reset();
    }
  }

  @override
  void dispose() {
    _resetTimer?.cancel();
    _controller.dispose();
    super.dispose();
  }

  void _onStatusChanged(AnimationStatus status) {
    if (status == AnimationStatus.completed) {
      _confirm();
    }
  }

  void _reset() {
    _resetTimer?.cancel();
    _controller.stop();
    _confirmed = false;
    if (_controller.value != 0) {
      _controller.value = 0;
    }
  }

  void _startHold() {
    if (!widget.enabled || _confirmed) {
      return;
    }
    _resetTimer?.cancel();
    _controller.forward();
    HapticFeedback.lightImpact();
  }

  void _cancelHold() {
    if (!widget.enabled || _confirmed) {
      return;
    }
    _resetTimer?.cancel();
    _controller.reverse();
  }

  void _confirm() {
    if (_confirmed) {
      return;
    }
    _confirmed = true;
    HapticFeedback.mediumImpact();
    widget.onConfirmed();
    _resetTimer?.cancel();
    _resetTimer = Timer(_resetDelay, () {
      if (!mounted) {
        return;
      }
      _confirmed = false;
      _controller.reverse();
    });
  }

  @override
  Widget build(BuildContext context) {
    final enabled = widget.enabled;

    final trackColor = enabled ? widget.trackColor : const Color(0xFF2C2C2C);
    final accentColor = enabled ? widget.accentColor : const Color(0xFF3A3A3A);
    final textColor = enabled ? widget.textColor : const Color(0xFF666666);
    final borderColor = enabled ? widget.borderColor : const Color(0xFF2C2C2C);

    return Semantics(
      label: widget.label,
      button: true,
      enabled: enabled,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTapDown: (_) => _startHold(),
        onTapUp: (_) => _cancelHold(),
        onTapCancel: _cancelHold,
        child: AnimatedBuilder(
          animation: _controller,
          builder: (context, _) {
            final progress = _controller.value.clamp(0.0, 1.0);
            return Container(
              height: widget.height,
              width: double.infinity,
              decoration: BoxDecoration(
                color: trackColor,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: borderColor),
              ),
              child: Stack(
                children: [
                  // Заливка прогресса удержания (слева направо).
                  Positioned.fill(
                    child: FractionallySizedBox(
                      key: const ValueKey('hold_progress'),
                      alignment: Alignment.centerLeft,
                      widthFactor: progress,
                      child: DecoratedBox(
                        decoration: BoxDecoration(
                          color: accentColor.withValues(alpha: 0.35),
                          borderRadius: BorderRadius.circular(10),
                        ),
                      ),
                    ),
                  ),
                  // Подпись по центру дорожки.
                  Positioned.fill(
                    child: Padding(
                      padding: const EdgeInsets.symmetric(horizontal: 12),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Flexible(
                            child: Text(
                              widget.label,
                              maxLines: widget.maxLines,
                              overflow: TextOverflow.ellipsis,
                              textAlign: TextAlign.center,
                              style: TextStyle(
                                fontSize: widget.fontSize,
                                fontWeight: FontWeight.w600,
                                color: textColor,
                              ),
                            ),
                          ),
                          const SizedBox(width: 6),
                          Icon(
                            widget.icon,
                            size: 18,
                            color: textColor,
                          ),
                        ],
                      ),
                    ),
                  ),
                ],
              ),
            );
          },
        ),
      ),
    );
  }
}
