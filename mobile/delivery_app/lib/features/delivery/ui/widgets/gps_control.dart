import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

/// Контрол пробега:
/// - табы «Обычный» / «Объезд» (таб «Объезд» — только на сегменте «путь до клиента»);
/// - в каждом табе подрежим фактического пробега: GPS или Вручную;
/// - в табе «Объезд» дополнительно поле платного пробега (км по системе заказчика),
///   которое используется для расчёта дохода и не сбрасывается при смене подрежима.
class GpsControl extends StatefulWidget {
  final bool useGps;
  final double distance;
  final double gpsDistance;
  final bool isPaused;

  final bool useBypass;
  final double paidDistanceInput;
  final bool showBypassTab;

  final VoidCallback onToggleGpsMode;
  final ValueChanged<double> onManualDistanceChanged;
  final VoidCallback onTogglePause;
  final VoidCallback onToggleBypass;
  final ValueChanged<double> onPaidDistanceChanged;

  const GpsControl({
    super.key,
    required this.useGps,
    required this.distance,
    required this.gpsDistance,
    required this.isPaused,
    required this.useBypass,
    required this.paidDistanceInput,
    this.showBypassTab = false,
    required this.onToggleGpsMode,
    required this.onManualDistanceChanged,
    required this.onTogglePause,
    required this.onToggleBypass,
    required this.onPaidDistanceChanged,
  });

  @override
  State<GpsControl> createState() => _GpsControlState();
}

class _GpsControlState extends State<GpsControl> {
  late final TextEditingController _manualController;
  late final TextEditingController _paidController;

  @override
  void initState() {
    super.initState();
    _manualController =
        TextEditingController(text: _formatDistance(widget.distance));
    _paidController =
        TextEditingController(text: _formatDistance(widget.paidDistanceInput));
  }

  @override
  void didUpdateWidget(covariant GpsControl oldWidget) {
    super.didUpdateWidget(oldWidget);
    _syncController(_manualController, widget.distance, oldWidget.distance);
    _syncController(
      _paidController,
      widget.paidDistanceInput,
      oldWidget.paidDistanceInput,
    );
  }

  @override
  void dispose() {
    _manualController.dispose();
    _paidController.dispose();
    super.dispose();
  }

  /// Значение изменилось извне (сброс сегмента/доставки) — обновляем поле,
  /// не трогая текст, если он уже соответствует новому значению.
  void _syncController(
    TextEditingController controller,
    double newValue,
    double oldValue,
  ) {
    if (newValue == oldValue) return;
    final parsed = double.tryParse(controller.text.replaceAll(',', '.'));
    if (parsed != newValue) {
      controller.text = _formatDistance(newValue);
    }
  }

  static String _formatDistance(double value) {
    return value == 0 ? '' : value.toStringAsFixed(2);
  }

  @override
  Widget build(BuildContext context) {
    final showBypassTab = widget.showBypassTab;
    final bypassActive = showBypassTab && widget.useBypass;

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
      decoration: BoxDecoration(
        color: const Color(0xFF1E1E1E),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFF2C2C2C)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // ===== Табы режима + пауза (только на сегменте «путь до клиента») =====
          if (showBypassTab) ...[
            Row(
              children: [
                _tab(
                  key: const ValueKey('mode_tab_normal'),
                  label: 'Обычный',
                  icon: Icons.route,
                  selected: !widget.useBypass,
                  onTap: () {
                    if (widget.useBypass) widget.onToggleBypass();
                  },
                ),
                const SizedBox(width: 6),
                _tab(
                  key: const ValueKey('mode_tab_bypass'),
                  label: 'Объезд',
                  icon: Icons.alt_route,
                  selected: widget.useBypass,
                  color: Colors.orange,
                  onTap: () {
                    if (!widget.useBypass) widget.onToggleBypass();
                  },
                ),
                const Spacer(),
                _pauseButton(),
              ],
            ),
            const SizedBox(height: 6),
          ],
          // ===== Одна строка: GPS/Вручную + фактический пробег + пауза =====
          Row(
            children: [
              _chip(
                key: const ValueKey('gps_mode_chip'),
                label: 'GPS',
                icon: Icons.gps_fixed,
                selected: widget.useGps,
                onTap: () {
                  if (!widget.useGps) widget.onToggleGpsMode();
                },
              ),
              const SizedBox(width: 6),
              _chip(
                key: const ValueKey('manual_mode_chip'),
                label: 'Вручную',
                icon: Icons.edit,
                selected: !widget.useGps,
                onTap: () {
                  if (widget.useGps) widget.onToggleGpsMode();
                },
              ),
              const SizedBox(width: 8),
              Expanded(child: _actualDistance()),
              if (!showBypassTab) _pauseButton(),
            ],
          ),

          // ===== Объезд: платный пробег по системе заказчика =====
          if (bypassActive) ...[
            const SizedBox(height: 8),
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: Colors.orange.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: Colors.orange.withValues(alpha: 0.3)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Пробег по системе заказчика (учтётся в доходе):',
                    style: TextStyle(fontSize: 12, color: Color(0xFFB0B0B0)),
                  ),
                  const SizedBox(height: 6),
                  Row(
                    children: [
                      const Icon(Icons.attach_money,
                          size: 18, color: Colors.orange),
                      const SizedBox(width: 8),
                      Expanded(
                        child: TextField(
                          key: const ValueKey('paid_distance'),
                          controller: _paidController,
                          keyboardType: const TextInputType.numberWithOptions(
                              decimal: true),
                          inputFormatters: [
                            FilteringTextInputFormatter.allow(
                                RegExp(r'[0-9.,]')),
                          ],
                          style: const TextStyle(
                            color: Colors.orange,
                            fontWeight: FontWeight.w600,
                          ),
                          decoration: const InputDecoration(
                            hintText: 'Например: 11',
                            hintStyle: TextStyle(color: Color(0xFF666666)),
                            isDense: true,
                          ),
                          onChanged: (v) {
                            final parsed =
                                double.tryParse(v.replaceAll(',', '.'));
                            widget.onPaidDistanceChanged(parsed ?? 0.0);
                          },
                        ),
                      ),
                      const Text(' км',
                          style: TextStyle(
                              color: Color(0xFF888888), fontSize: 13)),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  /// Фактический пробег: значение по GPS или компактное поле ручного ввода.
  Widget _actualDistance() {
    if (widget.useGps) {
      return Tooltip(
        message: 'Фактический пробег',
        child: Row(
          children: [
            const Icon(Icons.route, size: 16, color: Color(0xFF6C63FF)),
            const SizedBox(width: 4),
            Flexible(
              child: Text(
                '${widget.gpsDistance.toStringAsFixed(2)} км',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(
                  fontSize: 13,
                  color: Colors.white,
                  fontWeight: FontWeight.w600,
                ),
              ),
            ),
          ],
        ),
      );
    }
    return TextField(
      key: const ValueKey('manual_distance'),
      controller: _manualController,
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      inputFormatters: [
        FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
      ],
      style: const TextStyle(color: Colors.white, fontSize: 13),
      decoration: const InputDecoration(
        hintText: 'Пробег, км',
        hintStyle: TextStyle(color: Color(0xFF666666), fontSize: 12),
        isDense: true,
        contentPadding: EdgeInsets.symmetric(horizontal: 8, vertical: 6),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.all(Radius.circular(8)),
          borderSide: BorderSide(color: Color(0xFF3C3C3C)),
        ),
      ),
      onChanged: (v) {
        final parsed = double.tryParse(v.replaceAll(',', '.'));
        widget.onManualDistanceChanged(parsed ?? 0.0);
      },
    );
  }

  /// Компактная кнопка паузы/возобновления GPS.
  Widget _pauseButton() {
    return Tooltip(
      message: widget.isPaused ? 'Возобновить' : 'Пауза',
      child: InkWell(
        key: const ValueKey('pause_button'),
        onTap: widget.onTogglePause,
        customBorder: const CircleBorder(),
        child: Padding(
          padding: const EdgeInsets.all(4),
          child: Icon(
            widget.isPaused ? Icons.play_circle : Icons.pause_circle,
            color: widget.isPaused ? Colors.green : Colors.orange,
            size: 24,
          ),
        ),
      ),
    );
  }

  Widget _tab({
    Key? key,
    required String label,
    required IconData icon,
    required bool selected,
    required VoidCallback onTap,
    Color color = const Color(0xFF6C63FF),
  }) {
    return GestureDetector(
      key: key,
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        decoration: BoxDecoration(
          color: selected ? color : const Color(0xFF2C2C2C),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(
            color: selected ? color : const Color(0xFF3C3C3C),
          ),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon,
                size: 13,
                color: selected ? Colors.white : const Color(0xFF888888)),
            const SizedBox(width: 3),
            Text(
              label,
              style: TextStyle(
                fontSize: 11,
                fontWeight: selected ? FontWeight.bold : FontWeight.normal,
                color: selected ? Colors.white : const Color(0xFF888888),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _chip({
    Key? key,
    required String label,
    required IconData icon,
    required bool selected,
    required VoidCallback onTap,
    Color color = const Color(0xFF6C63FF),
  }) {
    return GestureDetector(
      key: key,
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
        decoration: BoxDecoration(
          color: selected ? color : const Color(0xFF2C2C2C),
          borderRadius: BorderRadius.circular(8),
          border: Border.all(
            color: selected ? color : const Color(0xFF3C3C3C),
          ),
        ),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon,
                size: 13,
                color: selected ? Colors.white : const Color(0xFF888888)),
            const SizedBox(width: 3),
            Text(
              label,
              style: TextStyle(
                fontSize: 11,
                fontWeight: selected ? FontWeight.bold : FontWeight.normal,
                color: selected ? Colors.white : const Color(0xFF888888),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
