class Delivery {
  final int id;
  final int number;
  final double weight;
  final int timeToShop;
  final double distanceToShop;
  final int timeReceiving;
  final int timeToClient;
  final double distanceToClient; // фактический (для расходов)
  final double? paidDistanceToClient; // платный (для дохода)
  final int timeDelivery;
  final double tip;
  final String status;
  final DateTime? startAt;
  final DateTime? endAt;

  Delivery({
    required this.id,
    required this.number,
    required this.weight,
    required this.timeToShop,
    required this.distanceToShop,
    required this.timeReceiving,
    required this.timeToClient,
    required this.distanceToClient,
    this.paidDistanceToClient,
    required this.timeDelivery,
    this.tip = 0.0,
    this.status = 'active',
    this.startAt,
    this.endAt,
  });

  Delivery copyWith({
    int? id,
    int? number,
    double? weight,
    int? timeToShop,
    double? distanceToShop,
    int? timeReceiving,
    int? timeToClient,
    double? distanceToClient,
    double? paidDistanceToClient,
    int? timeDelivery,
    double? tip,
    String? status,
    DateTime? startAt,
    DateTime? endAt,
  }) {
    return Delivery(
      id: id ?? this.id,
      number: number ?? this.number,
      weight: weight ?? this.weight,
      timeToShop: timeToShop ?? this.timeToShop,
      distanceToShop: distanceToShop ?? this.distanceToShop,
      timeReceiving: timeReceiving ?? this.timeReceiving,
      timeToClient: timeToClient ?? this.timeToClient,
      distanceToClient: distanceToClient ?? this.distanceToClient,
      paidDistanceToClient: paidDistanceToClient ?? this.paidDistanceToClient,
      timeDelivery: timeDelivery ?? this.timeDelivery,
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
      timeToShop: json['timeToShop'] ?? 0,
      distanceToShop: ((json['distanceToShop'] ?? 0.0) as num).toDouble(),
      timeReceiving: json['timeReceiving'] ?? 0,
      timeToClient: json['timeToClient'] ?? 0,
      distanceToClient: ((json['distanceToClient'] ?? 0.0) as num).toDouble(),
      paidDistanceToClient: json['paidDistanceToClient'] != null
          ? ((json['paidDistanceToClient']) as num).toDouble()
          : null,
      timeDelivery: json['timeDelivery'] ?? 0,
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
      'timeToShop': timeToShop,
      'distanceToShop': distanceToShop,
      'timeReceiving': timeReceiving,
      'timeToClient': timeToClient,
      'distanceToClient': distanceToClient,
      'paidDistanceToClient': paidDistanceToClient,
      'timeDelivery': timeDelivery,
      'tip': tip,
      'status': status,
      'startAt': startAt?.toIso8601String(),
      'endAt': endAt?.toIso8601String(),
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
