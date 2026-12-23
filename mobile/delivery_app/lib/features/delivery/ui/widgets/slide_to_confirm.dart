import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

/// Кнопка подтверждения свайпом слева направо.
///
/// Ползунок тянется от левого края дорожки к правому; действие срабатывает
/// только если отпустить ползунок у правого края (пройден порог [threshold]).
/// Если отпустить раньше — ползунок возвращается в начало, действие не
/// выполняется. Поддерживает touch (Android) и мышь (Chrome) — используется
/// один и тот же жест [GestureDetector.onHorizontalDrag*].
class SlideToConfirm extends StatefulWidget {
  final String label;
  final IconData icon;
  final VoidCallback onConfirmed;
  final bool enabled;
  final double height;
  final double threshold;

  final Color trackColor;
  final Color accentColor;
  final Color thumbColor;
  final Color textColor;
  final Color borderColor;

  const SlideToConfirm({
    super.key,
    required this.label,
    required this.onConfirmed,
    this.icon = Icons.arrow_forward,
    this.enabled = true,
    this.height = 52,
    this.threshold = 0.95,
    this.trackColor = const Color(0xFF2C2C2C),
    this.accentColor = const Color(0xFF6C63FF),
    this.thumbColor = const Color(0xFF6C63FF),
    this.textColor = Colors.white,
    this.borderColor = Colors.transparent,
  });

  @override
  State<SlideToConfirm> createState() => _SlideToConfirmState();
}

class _SlideToConfirmState extends State<SlideToConfirm>
    with SingleTickerProviderStateMixin {
  static const double _inset = 4;
  static const Duration _returnDuration = Duration(milliseconds: 180);
  static const Duration _resetDelay = Duration(milliseconds: 250);

  late final AnimationController _controller;
  Animation<double>? _animation;

  double _offset = 0;
  double _maxOffset = 0;
  bool _confirmed = false;
  bool _thresholdHapticFired = false;
  Timer? _resetTimer;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(vsync: this, duration: _returnDuration)
      ..addListener(() {
        final animation = _animation;
        if (animation != null && mounted) {
          setState(() => _offset = animation.value);
        }
      });
  }

  @override
  void didUpdateWidget(covariant SlideToConfirm oldWidget) {
    super.didUpdateWidget(oldWidget);
    final enabledChanged = oldWidget.enabled != widget.enabled;
    final labelChanged = oldWidget.label != widget.label;
    if (!widget.enabled || enabledChanged || labelChanged) {
      _resetPosition();
    }
  }

  @override
  void dispose() {
    _resetTimer?.cancel();
    _controller.dispose();
    super.dispose();
  }

  void _resetPosition() {
    _resetTimer?.cancel();
    _controller.stop();
    _confirmed = false;
    _thresholdHapticFired = false;
    if (_offset != 0 && mounted) {
      setState(() => _offset = 0);
    } else {
      _offset = 0;
    }
  }

  void _animateTo(double target) {
    _controller.stop();
    final tween = Tween<double>(begin: _offset, end: target);
    _animation = tween.animate(
      CurvedAnimation(parent: _controller, curve: Curves.easeOut),
    );
    _controller
      ..value = 0
      ..forward();
  }

  bool get _isThresholdReached =>
      _maxOffset > 0 && _offset >= _maxOffset * widget.threshold;

  void _onDragStart(DragStartDetails details) {
    if (!widget.enabled || _confirmed) {
      return;
    }
    _controller.stop();
    _resetTimer?.cancel();
  }

  void _onDragUpdate(DragUpdateDetails details) {
    if (!widget.enabled || _confirmed) {
      return;
    }
    final next = (_offset + details.delta.dx).clamp(0.0, _maxOffset);
    if (next != _offset) {
      setState(() => _offset = next);
    }
    if (!_thresholdHapticFired && _isThresholdReached) {
      _thresholdHapticFired = true;
      HapticFeedback.lightImpact();
    } else if (_thresholdHapticFired && next < _maxOffset * widget.threshold) {
      _thresholdHapticFired = false;
    }
  }

  void _onDragEnd(DragEndDetails details) {
    if (!widget.enabled || _confirmed) {
      return;
    }
    if (_isThresholdReached) {
      _confirm();
    } else {
      _animateTo(0);
    }
  }

  void _confirm() {
    _thresholdHapticFired = false;
    setState(() {
      _confirmed = true;
      _offset = _maxOffset;
    });
    HapticFeedback.mediumImpact();
    widget.onConfirmed();
    _resetTimer?.cancel();
    _resetTimer = Timer(_resetDelay, () {
      if (!mounted) {
        return;
      }
      _confirmed = false;
      _animateTo(0);
    });
  }

  @override
  Widget build(BuildContext context) {
    final thumbSize = widget.height - _inset * 2;
    final enabled = widget.enabled;

    final trackColor = enabled ? widget.trackColor : const Color(0xFF2C2C2C);
    final thumbColor = enabled ? widget.thumbColor : const Color(0xFF3A3A3A);
    final textColor = enabled ? widget.textColor : const Color(0xFF666666);
    final accentColor = enabled ? widget.accentColor : const Color(0xFF3A3A3A);
    final borderColor = enabled ? widget.borderColor : const Color(0xFF2C2C2C);

    return Semantics(
      label: widget.label,
      button: true,
      enabled: enabled,
      child: LayoutBuilder(
        builder: (context, constraints) {
          final width =
              constraints.maxWidth.isFinite ? constraints.maxWidth : 0.0;
          _maxOffset =
              (width - thumbSize - _inset * 2).clamp(0.0, double.infinity);
          final offset = _offset.clamp(0.0, _maxOffset);
          final progress =
              _maxOffset > 0 ? (offset / _maxOffset).clamp(0.0, 1.0) : 0.0;

          return GestureDetector(
            behavior: HitTestBehavior.opaque,
            onHorizontalDragStart: _onDragStart,
            onHorizontalDragUpdate: _onDragUpdate,
            onHorizontalDragEnd: _onDragEnd,
            onHorizontalDragCancel: () {
              if (!widget.enabled || _confirmed) {
                return;
              }
              if (_isThresholdReached) {
                _confirm();
              } else {
                _animateTo(0);
              }
            },
            child: Container(
              height: widget.height,
              width: double.infinity,
              decoration: BoxDecoration(
                color: trackColor,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: borderColor),
              ),
              child: Stack(
                children: [
                  // Заливка пройденной части дорожки.
                  if (progress > 0)
                    Positioned(
                      left: 0,
                      top: 0,
                      bottom: 0,
                      width: offset + thumbSize + _inset,
                      child: Container(
                        decoration: BoxDecoration(
                          color: accentColor.withAlpha(64),
                          borderRadius: BorderRadius.circular(10),
                        ),
                      ),
                    ),
                  // Подпись по центру дорожки.
                  Positioned.fill(
                    child: Padding(
                      padding: EdgeInsets.symmetric(horizontal: thumbSize + 12),
                      child: Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Flexible(
                            child: Text(
                              widget.label,
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              textAlign: TextAlign.center,
                              style: TextStyle(
                                fontSize: 15,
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
                  // Ползунок.
                  Positioned(
                    left: _inset + offset,
                    top: _inset,
                    child: Container(
                      width: thumbSize,
                      height: thumbSize,
                      decoration: BoxDecoration(
                        color: thumbColor,
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: Icon(
                        Icons.arrow_forward,
                        size: 22,
                        color: enabled ? Colors.white : const Color(0xFF666666),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }
}
