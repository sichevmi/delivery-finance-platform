class Delivery {
  final int id;
  final int number;
  final double weight;
  final double distanceToShop;
  final double distanceToClient; // фактический (для расходов)
  // «Пробег по системе заказчика» (режим «Объезд») — база дохода.
  // null — объезда не было, используется фактический distanceToClient.
  final double? paidDistanceNoBypass;
  final double tip;
  final String status;
  final DateTime? startAt;
  final DateTime? endAt;

  Delivery({
    required this.id,
    required this.number,
    required this.weight,
    required this.distanceToShop,
    required this.distanceToClient,
    this.paidDistanceNoBypass,
    this.tip = 0.0,
    this.status = 'active',
    this.startAt,
    this.endAt,
  });

  Delivery copyWith({
    int? id,
    int? number,
    double? weight,
    double? distanceToShop,
    double? distanceToClient,
    double? paidDistanceNoBypass,
    double? tip,
    String? status,
    DateTime? startAt,
    DateTime? endAt,
  }) {
    return Delivery(
      id: id ?? this.id,
      number: number ?? this.number,
      weight: weight ?? this.weight,
      distanceToShop: distanceToShop ?? this.distanceToShop,
      distanceToClient: distanceToClient ?? this.distanceToClient,
      paidDistanceNoBypass: paidDistanceNoBypass ?? this.paidDistanceNoBypass,
      tip: tip ?? this.tip,
      status: status ?? this.status,
      startAt: startAt ?? this.startAt,
      endAt: endAt ?? this.endAt,
    );
  }

  factory Delivery.fromJson(Map<String, dynamic> json) {
    return Delivery(
      id: json['id'] ?? 0,
      number: json['number'] ?? 0,
      weight: ((json['weight'] ?? 0.0) as num).toDouble(),
      distanceToShop: ((json['distanceToShop'] ?? 0.0) as num).toDouble(),
      distanceToClient: ((json['distanceToClient'] ?? 0.0) as num).toDouble(),
      paidDistanceNoBypass: json['paidDistanceNoBypass'] != null
          ? ((json['paidDistanceNoBypass']) as num).toDouble()
          : null,
      tip: ((json['tip'] ?? 0.0) as num).toDouble(),
      status: json['status'] ?? 'active',
      startAt: _parseLocalOrNull(json['startAt']),
      endAt: _parseLocalOrNull(json['endAt']),
    );
  }
  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'number': number,
      'weight': weight,
      'distanceToShop': distanceToShop,
      'distanceToClient': distanceToClient,
      'paidDistanceNoBypass': paidDistanceNoBypass,
      'tip': tip,
      'status': status,
      'startAt': startAt?.toUtc().toIso8601String(),
      'endAt': endAt?.toUtc().toIso8601String(),
    };
  }

  /// Парсит дату из строки и приводит к локальному времени (как в Shift).
  static DateTime? _parseLocalOrNull(dynamic value) {
    if (value == null) return null;
    if (value is DateTime) return value.toLocal();
    final s = value.toString();
    final parsed = DateTime.tryParse(s);
    if (parsed == null) return null;
    var hasTz = false;
    if (s.contains('Z')) hasTz = true;
    if (s.contains('+')) hasTz = true;
    if (RegExp(r'-\d{2}:\d{2}$').hasMatch(s)) hasTz = true;
    if (hasTz) return parsed.toLocal();
    return DateTime.utc(
      parsed.year,
      parsed.month,
      parsed.day,
      parsed.hour,
      parsed.minute,
      parsed.second,
      parsed.millisecond,
      parsed.microsecond,
    ).toLocal();
  }
}
