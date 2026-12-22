import 'package:delivery_app/features/delivery/models/delivery.dart';

class Order {
  final int id;
  final int? shiftId;
  final String serviceName;
  final double coefficient;
  final int deliveryNumber;
  final double totalPaidDistance;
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
    this.shiftId,
    required this.serviceName,
    this.coefficient = 1.0,
    this.deliveryNumber = 1,
    this.totalPaidDistance = 0.0,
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
      shiftId: json['shiftId'],
      serviceName: json['serviceName'] ?? '',
      coefficient: _roundToTwo((json['coefficient'] ?? 1.0).toDouble()),
      deliveryNumber: json['deliveryNumber'] ?? 1,
      totalPaidDistance:
          _roundToTwo((json['totalPaidDistance'] ?? 0).toDouble()),
      totalIncome: _roundToTwo((json['totalIncome'] ?? 0).toDouble()),
      totalExpenses: _roundToTwo((json['totalExpenses'] ?? 0).toDouble()),
      netProfit: _roundToTwo((json['netProfit'] ?? 0).toDouble()),
      totalTime: json['totalTimeSeconds'] != null
          ? Duration(seconds: json['totalTimeSeconds'])
          : Duration.zero,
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
      'shiftId': shiftId,
      'serviceName': serviceName,
      'coefficient': _roundToTwo(coefficient),
      'deliveryNumber': deliveryNumber,
      'totalPaidDistance': _roundToTwo(totalPaidDistance),
      'totalIncome': _roundToTwo(totalIncome),
      'totalExpenses': _roundToTwo(totalExpenses),
      'netProfit': _roundToTwo(netProfit),
      'totalTimeSeconds': totalTime.inSeconds,
      'shopAddress': shopAddress,
      'status': status,
      'startAt': startAt?.toIso8601String(),
      'endAt': endAt?.toIso8601String(),
      'deliveries': deliveries.map((d) => d.toJson()).toList(),
    };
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
