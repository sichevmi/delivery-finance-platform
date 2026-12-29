import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:delivery_app/core/services/api_service.dart';
import 'package:delivery_app/logger.dart';

class MagnitDirectory extends ConsumerStatefulWidget {
  const MagnitDirectory({super.key});

  @override
  ConsumerState<MagnitDirectory> createState() => _MagnitDirectoryState();
}

class _MagnitDirectoryState extends ConsumerState<MagnitDirectory> {
  final ApiService _apiService = ApiService();

  late TextEditingController _pickupPriceController;
  late TextEditingController _deliveryPriceController;
  late TextEditingController _perKmPriceController;
  late TextEditingController _perKgPriceController;

  bool _isSaving = false;
  bool _isInitialized = false;

  @override
  void initState() {
    super.initState();
    _pickupPriceController = TextEditingController();
    _deliveryPriceController = TextEditingController();
    _perKmPriceController = TextEditingController();
    _perKgPriceController = TextEditingController();
  }

  @override
  void dispose() {
    _pickupPriceController.dispose();
    _deliveryPriceController.dispose();
    _perKmPriceController.dispose();
    _perKgPriceController.dispose();
    super.dispose();
  }

  void _updateControllersFromCache() {
    final magnit = _apiService.cache.magnitSettings;

    final pickupText = magnit.pickupPrice.toStringAsFixed(2);
    if (_pickupPriceController.text != pickupText) {
      _pickupPriceController.text = pickupText;
    }

    final deliveryText = magnit.deliveryPrice.toStringAsFixed(2);
    if (_deliveryPriceController.text != deliveryText) {
      _deliveryPriceController.text = deliveryText;
    }

    final perKmText = magnit.perKmPrice.toStringAsFixed(2);
    if (_perKmPriceController.text != perKmText) {
      _perKmPriceController.text = perKmText;
    }

    final perKgText = magnit.perKgPrice.toStringAsFixed(2);
    if (_perKgPriceController.text != perKgText) {
      _perKgPriceController.text = perKgText;
    }
  }

  double _parseValue(String raw) {
    return double.tryParse(raw.replaceAll(',', '.')) ?? 0;
  }

  /// Сохраняет одно поле справочника, остальные три берёт из кэша.
  Future<bool> _saveField(String fieldId, String rawValue) async {
    final parsed = _parseValue(rawValue);
    if (parsed <= 0) return false;

    final magnit = _apiService.cache.magnitSettings;
    final payload = {
      'pickupPrice': magnit.pickupPrice,
      'deliveryPrice': magnit.deliveryPrice,
      'perKmPrice': magnit.perKmPrice,
      'perKgPrice': magnit.perKgPrice,
    };
    payload[fieldId] = parsed;

    try {
      await _apiService.apiClient.updateMagnitSettings(payload);
      await _apiService.loadAllData();
      return true;
    } catch (e) {
      logMessage('Ошибка сохранения Магнит: $e', level: LogLevel.error);
      return false;
    }
  }

  @override
  Widget build(BuildContext context) {
    // Обновляем контроллеры при загрузке данных
    if (!_isInitialized) {
      _isInitialized = true;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        _updateControllersFromCache();
      });
    }

    _updateControllersFromCache();

    final magnit = _apiService.cache.magnitSettings;

    final parameters = [
      _MagnitParameter(
        id: 'pickupPrice',
        icon: Icons.payment,
        label: 'Цена вывоза',
        controller: _pickupPriceController,
        unit: '₽',
        description: 'Стоимость вывоза заказа',
      ),
      _MagnitParameter(
        id: 'deliveryPrice',
        icon: Icons.shopping_bag,
        label: 'Цена выдачи',
        controller: _deliveryPriceController,
        unit: '₽',
        description: 'Стоимость выдачи заказа',
      ),
      _MagnitParameter(
        id: 'perKmPrice',
        icon: Icons.route,
        label: 'Цена за км',
        controller: _perKmPriceController,
        unit: '₽/км',
        description: 'Стоимость за 1 км пути',
      ),
      _MagnitParameter(
        id: 'perKgPrice',
        icon: Icons.fitness_center,
        label: 'Цена за кг',
        controller: _perKgPriceController,
        unit: '₽/кг',
        description: 'Стоимость за 1 кг груза',
      ),
    ];

    return SingleChildScrollView(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Text(
                'Тарификация Магнит',
                style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
              ),
              const Spacer(),
              if (_isSaving)
                const SizedBox(
                  width: 20,
                  height: 20,
                  child: CircularProgressIndicator(
                    strokeWidth: 2,
                    color: Color(0xFF6C63FF),
                  ),
                ),
              IconButton(
                icon: const Icon(Icons.save, color: Color(0xFF6C63FF)),
                onPressed: () async {
                  setState(() => _isSaving = true);

                  final pickup = _parseValue(_pickupPriceController.text);
                  final delivery = _parseValue(_deliveryPriceController.text);
                  final perKm = _parseValue(_perKmPriceController.text);
                  final perKg = _parseValue(_perKgPriceController.text);

                  try {
                    await _apiService.apiClient.updateMagnitSettings({
                      'pickupPrice': pickup,
                      'deliveryPrice': delivery,
                      'perKmPrice': perKm,
                      'perKgPrice': perKg,
                    });
                    await _apiService.loadAllData();
                    if (mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                          content:
                              Text('✅ Магнит настройки сохранены на сервере'),
                          backgroundColor: Colors.green,
                        ),
                      );
                    }
                  } catch (e) {
                    if (mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(
                          content: Text('❌ Ошибка: $e'),
                          backgroundColor: Colors.red,
                        ),
                      );
                    }
                    logMessage('Ошибка сохранения Магнит: $e',
                        level: LogLevel.error);
                  }

                  setState(() => _isSaving = false);
                },
              ),
            ],
          ),
          const SizedBox(height: 12),
          ...parameters.map((param) => _buildEditableField(param)),
          const SizedBox(height: 16),
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: const Color(0xFF1A1A1A),
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: const Color(0xFF2C2C2C)),
            ),
            child: Row(
              children: [
                const Icon(
                  Icons.cloud_done,
                  color: Colors.green,
                  size: 16,
                ),
                const SizedBox(width: 8),
                const Text(
                  'Синхронизировано',
                  style: TextStyle(
                    color: Colors.green,
                    fontSize: 11,
                  ),
                ),
                const Spacer(),
                Text(
                  'Версия: ${magnit.version}',
                  style: const TextStyle(
                    color: Color(0xFF666666),
                    fontSize: 10,
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildEditableField(_MagnitParameter param) {
    return Container(
      margin: const EdgeInsets.only(bottom: 8),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: const Color(0xFF1E1E1E),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: const Color(0xFF2C2C2C)),
      ),
      child: Row(
        children: [
          Icon(param.icon, color: Colors.redAccent, size: 24),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  param.label,
                  style: const TextStyle(
                    color: Colors.white,
                    fontSize: 14,
                    fontWeight: FontWeight.w500,
                  ),
                ),
                Text(
                  param.description,
                  style: const TextStyle(
                    color: Color(0xFF666666),
                    fontSize: 11,
                  ),
                ),
              ],
            ),
          ),
          SizedBox(
            width: 80,
            child: TextField(
              controller: param.controller,
              keyboardType: TextInputType.numberWithOptions(decimal: true),
              style: const TextStyle(
                color: Color(0xFF6C63FF),
                fontSize: 16,
                fontWeight: FontWeight.bold,
              ),
              textAlign: TextAlign.right,
              decoration: InputDecoration(
                border: InputBorder.none,
                isDense: true,
                contentPadding: EdgeInsets.zero,
                suffixText: param.unit,
                suffixStyle: const TextStyle(
                  color: Color(0xFF888888),
                  fontSize: 12,
                ),
              ),
              onSubmitted: (value) async {
                final success = await _saveField(param.id, value);
                if (success && mounted) {
                  ScaffoldMessenger.of(context).showSnackBar(
                    const SnackBar(
                      content: Text('✅ Сохранено на сервере'),
                      duration: Duration(seconds: 1),
                      backgroundColor: Colors.green,
                    ),
                  );
                  _updateControllersFromCache();
                }
              },
            ),
          ),
          IconButton(
            icon: const Icon(Icons.save, color: Color(0xFF6C63FF), size: 20),
            onPressed: () async {
              setState(() => _isSaving = true);
              final success = await _saveField(param.id, param.controller.text);
              setState(() => _isSaving = false);
              if (success && mounted) {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(
                    content: Text('✅ Сохранено на сервере'),
                    duration: Duration(seconds: 1),
                    backgroundColor: Colors.green,
                  ),
                );
                _updateControllersFromCache();
              }
            },
          ),
        ],
      ),
    );
  }
}

class _MagnitParameter {
  final String id;
  final IconData icon;
  final String label;
  final TextEditingController controller;
  final String unit;
  final String description;

  _MagnitParameter({
    required this.id,
    required this.icon,
    required this.label,
    required this.controller,
    required this.unit,
    required this.description,
  });
}
