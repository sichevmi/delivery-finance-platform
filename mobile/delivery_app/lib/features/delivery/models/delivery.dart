class Delivery {
  final int id;
  final int number;
  final String clientAddress;
  final String apartment;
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

  Delivery({
    required this.id,
    required this.number,
    required this.clientAddress,
    required this.apartment,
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
  });

  Delivery copyWith({
    int? id,
    int? number,
    String? clientAddress,
    String? apartment,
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
  }) {
    return Delivery(
      id: id ?? this.id,
      number: number ?? this.number,
      clientAddress: clientAddress ?? this.clientAddress,
      apartment: apartment ?? this.apartment,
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
    );
  }

  factory Delivery.fromJson(Map<String, dynamic> json) {
    return Delivery(
      id: json['id'] ?? 0,
      number: json['number'] ?? 0,
      clientAddress: json['clientAddress'] ?? '',
      apartment: json['apartment'] ?? '',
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
    );
  }
  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'number': number,
      'clientAddress': clientAddress,
      'apartment': apartment,
      'weight': weight,
      'timeToShop': timeToShop,
      'distanceToShop': distanceToShop,
      'timeReceiving': timeReceiving,
      'timeToClient': timeToClient,
      'distanceToClient': distanceToClient,
      // paidDistanceToClient НЕ отправляем на сервер — считаем на фронте
      'timeDelivery': timeDelivery,
      'tip': tip,
      'status': status,
    };
  }
}
