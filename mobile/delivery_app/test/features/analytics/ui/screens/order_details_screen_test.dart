import 'package:delivery_app/features/analytics/models/analytics_models.dart';
import 'package:delivery_app/features/analytics/services/analytics_repository.dart';
import 'package:delivery_app/features/analytics/ui/screens/order_details_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class _FakeAnalyticsRepository extends AnalyticsRepository {
  final OrderDetails details;
  _FakeAnalyticsRepository(this.details);

  @override
  Future<OrderDetails> getOrderDetails(int orderId) async => details;
}

OrderDetails _details({double? paidDistanceToClient}) {
  return OrderDetails(
    id: 1,
    serviceName: 'Яндекс Еда',
    coefficient: 1.0,
    deliveryNumber: 1,
    totalPaidDistance: 7.0,
    totalIncome: 695.0,
    totalExpenses: 49.0,
    netProfit: 646.0,
    totalTimeSeconds: 300,
    shopAddress: 'ул. Складская, 5',
    status: 'completed',
    deliveries: [
      OrderDeliveryItem(
        id: 1,
        number: 1,
        clientAddress: 'ул. Клиентская, 10',
        apartment: '42',
        weight: 2.0,
        distanceToShop: 2.0,
        distanceToClient: 5.0,
        paidDistanceToClient: paidDistanceToClient,
      ),
    ],
  );
}

Widget _buildScreen(OrderDetails details) {
  return MaterialApp(
    home: OrderDetailsScreen(
      orderId: details.id,
      repository: _FakeAnalyticsRepository(details),
    ),
  );
}

void main() {
  testWidgets('детали заказа показывают фактический и платный пробег до клиента',
      (tester) async {
    await tester.pumpWidget(
      _buildScreen(_details(paidDistanceToClient: 11.0)),
    );
    await tester.pumpAndSettle();

    expect(find.text('До клиента (факт): 5.0 км'), findsOneWidget);
    expect(
      find.text('До клиента (по системе заказчика): 11.0 км'),
      findsOneWidget,
    );
  });

  testWidgets('без платного пробега показывается только фактический',
      (tester) async {
    await tester.pumpWidget(_buildScreen(_details()));
    await tester.pumpAndSettle();

    expect(find.text('До клиента (факт): 5.0 км'), findsOneWidget);
    expect(
      find.textContaining('по системе заказчика'),
      findsNothing,
    );
  });
}
