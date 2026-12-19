import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

class GpsControl extends StatelessWidget {
  final bool useGps;
  final double distance;
  final double gpsDistance;
  final bool isPaused;

  // Объезд
  final bool useBypass;
  final double paidDistanceInput;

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
    required this.onToggleGpsMode,
    required this.onManualDistanceChanged,
    required this.onTogglePause,
    required this.onToggleBypass,
    required this.onPaidDistanceChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: const Color(0xFF1E1E1E),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFF2C2C2C)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // ===== Переключатели режимов =====
          Row(
            children: [
              _chip(
                label: 'GPS',
                icon: Icons.gps_fixed,
                selected: useGps && !useBypass,
                onTap: () {
                  if (useBypass) onToggleBypass();
                  if (!useGps) onToggleGpsMode();
                },
              ),
              const SizedBox(width: 8),
              _chip(
                label: 'Вручную',
                icon: Icons.edit,
                selected: !useGps && !useBypass,
                onTap: () {
                  if (useBypass) onToggleBypass();
                  if (useGps) onToggleGpsMode();
                },
              ),
              const SizedBox(width: 8),
              _chip(
                label: 'Объезд',
                icon: Icons.alt_route,
                selected: useBypass,
                onTap: onToggleBypass,
                color: Colors.orange,
              ),
              const Spacer(),
              IconButton(
                icon: Icon(
                  isPaused ? Icons.play_circle : Icons.pause_circle,
                  color: isPaused ? Colors.green : Colors.orange,
                  size: 28,
                ),
                onPressed: onTogglePause,
                tooltip: isPaused ? 'Возобновить' : 'Пауза',
              ),
            ],
          ),
          const SizedBox(height: 12),

          // ===== Счётчик GPS =====
          if (useGps || useBypass)
            Row(
              children: [
                const Icon(Icons.route, size: 18, color: Color(0xFF6C63FF)),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    'Фактический пробег: ${gpsDistance.toStringAsFixed(2)} км',
                    style: const TextStyle(
                      fontSize: 14,
                      color: Colors.white,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ],
            ),

          // ===== Ручной ввод (режим "Вручную") =====
          if (!useGps && !useBypass) ...[
            const SizedBox(height: 8),
            Row(
              children: [
                const Icon(Icons.edit, size: 18, color: Color(0xFF6C63FF)),
                const SizedBox(width: 8),
                Expanded(
                  child: TextFormField(
                    key: const ValueKey('manual_distance'),
                    initialValue:
                        distance == 0 ? '' : distance.toStringAsFixed(2),
                    keyboardType:
                        const TextInputType.numberWithOptions(decimal: true),
                    inputFormatters: [
                      FilteringTextInputFormatter.allow(RegExp(r'[0-9.,]')),
                    ],
                    style: const TextStyle(color: Colors.white),
                    decoration: const InputDecoration(
                      hintText: 'Введите пробег, км',
                      hintStyle: TextStyle(color: Color(0xFF666666)),
                      isDense: true,
                    ),
                    onChanged: (v) {
                      final parsed = double.tryParse(v.replaceAll(',', '.'));
                      onManualDistanceChanged(parsed ?? 0.0);
                    },
                  ),
                ),
                const Text(' км',
                    style: TextStyle(color: Color(0xFF888888), fontSize: 13)),
              ],
            ),
          ],

          // ===== Объезд: фактический + платный =====
          if (useBypass) ...[
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: Colors.orange.withOpacity(0.08),
                borderRadius: BorderRadius.circular(8),
                border: Border.all(color: Colors.orange.withOpacity(0.3)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Платный пробег по тарифу (учтётся в доходе):',
                    style: TextStyle(
                      fontSize: 12,
                      color: Color(0xFFB0B0B0),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Row(
                    children: [
                      const Icon(Icons.attach_money,
                          size: 18, color: Colors.orange),
                      const SizedBox(width: 8),
                      Expanded(
                        child: TextFormField(
                          key: const ValueKey('paid_distance'),
                          initialValue: paidDistanceInput == 0
                              ? ''
                              : paidDistanceInput.toStringAsFixed(2),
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
                            onPaidDistanceChanged(parsed ?? 0.0);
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

  Widget _chip({
    required String label,
    required IconData icon,
    required bool selected,
    required VoidCallback onTap,
    Color color = const Color(0xFF6C63FF),
  }) {
    return GestureDetector(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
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
                size: 14,
                color: selected ? Colors.white : const Color(0xFF888888)),
            const SizedBox(width: 4),
            Text(
              label,
              style: TextStyle(
                fontSize: 12,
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
