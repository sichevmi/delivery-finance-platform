import 'package:delivery_app/features/delivery/models/delivery.dart';

class Order {
  final int id;

  /// Идемпотентный ключ заказа на сервере (совпадает с draftId черновика).
  final String? clientUuid;
  final int? shiftId;
  final String serviceName;
  final double coefficient;
  final int deliveryNumber;
  final double totalDistance;
  final double totalIncome;
  final double totalExpenses;
  final double netProfit;
  final Duration totalTime;
  final String? shopAddress;
  final String status;
  final DateTime? startAt;
  final DateTime? endAt;
  final List<Delivery> deliveries;

  Order({
    required this.id,
    this.clientUuid,
    this.shiftId,
    required this.serviceName,
    this.coefficient = 1.0,
    this.deliveryNumber = 1,
    this.totalDistance = 0.0,
    this.totalIncome = 0.0,
    this.totalExpenses = 0.0,
    this.netProfit = 0.0,
    this.totalTime = Duration.zero,
    this.shopAddress,
    this.status = 'active',
    this.deliveries = const [],
    this.startAt,
    this.endAt,
  });

  factory Order.fromJson(Map<String, dynamic> json) {
    return Order(
      id: json['id'],
      clientUuid: json['clientUuid']?.toString(),
      shiftId: json['shiftId'],
      serviceName: json['serviceName'] ?? '',
      coefficient: _roundToTwo((json['coefficient'] ?? 1.0).toDouble()),
      deliveryNumber: json['deliveryNumber'] ?? 1,
      totalDistance: _roundToTwo((json['totalDistance'] ?? 0).toDouble()),
      totalIncome: _roundToTwo((json['totalIncome'] ?? 0).toDouble()),
      totalExpenses: _roundToTwo((json['totalExpenses'] ?? 0).toDouble()),
      netProfit: _roundToTwo((json['netProfit'] ?? 0).toDouble()),
      totalTime: _parseTotalTime(json),
      shopAddress: json['shopAddress'],
      status: json['status'] ?? 'active',
      startAt: _parseLocalOrNull(json['startAt']),
      endAt: _parseLocalOrNull(json['endAt']),
      deliveries: (json['deliveries'] as List?)
              ?.map((d) => Delivery.fromJson(d))
              .toList() ??
          [],
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'clientUuid': clientUuid,
      'shiftId': shiftId,
      'serviceName': serviceName,
      'coefficient': _roundToTwo(coefficient),
      'deliveryNumber': deliveryNumber,
      'totalDistance': _roundToTwo(totalDistance),
      'totalIncome': _roundToTwo(totalIncome),
      'totalExpenses': _roundToTwo(totalExpenses),
      'netProfit': _roundToTwo(netProfit),
      'shopAddress': shopAddress,
      'status': status,
      'startAt': startAt?.toUtc().toIso8601String(),
      'endAt': endAt?.toUtc().toIso8601String(),
      'deliveries': deliveries.map((d) => d.toJson()).toList(),
    };
  }

  /// Длительность заказа: endAt - startAt (fallback на totalTimeSeconds из API).
  static Duration _parseTotalTime(Map<String, dynamic> json) {
    final start = _parseLocalOrNull(json['startAt']);
    final end = _parseLocalOrNull(json['endAt']);
    if (start != null && end != null) {
      final diff = end.difference(start);
      return diff.isNegative ? Duration.zero : diff;
    }
    if (json['totalTimeSeconds'] != null) {
      return Duration(seconds: json['totalTimeSeconds']);
    }
    return Duration.zero;
  }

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

  static double _roundToTwo(double value) {
    return double.parse(value.toStringAsFixed(2));
  }
}
