import 'package:flutter_test/flutter_test.dart';
import 'package:delivery_app/features/delivery/providers/order_activity_provider.dart';

void main() {
  group('hasDrivingOrderFrom', () {
    test('нет заказов — холостой пробег считается', () {
      expect(hasDrivingOrderFrom(const {}), isFalse);
    });

    test('один заказ не на паузе — холостой не считается', () {
      expect(hasDrivingOrderFrom(const {'a': false}), isTrue);
    });

    test('единственный заказ на паузе — холостой считается', () {
      expect(hasDrivingOrderFrom(const {'a': true}), isFalse);
    });

    test('все заказы на паузе — холостой считается', () {
      expect(hasDrivingOrderFrom(const {'a': true, 'b': true}), isFalse);
    });

    test('один на паузе, второй активен — холостой не считается', () {
      expect(hasDrivingOrderFrom(const {'a': true, 'b': false}), isTrue);
    });
  });

  group('OrderActivityNotifier', () {
    test('register → активный заказ, unregister → снова свободен', () {
      final notifier = OrderActivityNotifier();
      expect(hasDrivingOrderFrom(notifier.state), isFalse);

      notifier.register('draft-1');
      expect(notifier.state['draft-1'], isFalse);
      expect(hasDrivingOrderFrom(notifier.state), isTrue);

      notifier.setPaused('draft-1', true);
      expect(hasDrivingOrderFrom(notifier.state), isFalse);

      notifier.setPaused('draft-1', false);
      expect(hasDrivingOrderFrom(notifier.state), isTrue);

      notifier.unregister('draft-1');
      expect(notifier.state, isEmpty);
      expect(hasDrivingOrderFrom(notifier.state), isFalse);
    });

    test('два заказа: пауза одного не освобождает машину', () {
      final notifier = OrderActivityNotifier()
        ..register('draft-1')
        ..register('draft-2');

      notifier.setPaused('draft-1', true);
      expect(hasDrivingOrderFrom(notifier.state), isTrue);

      notifier.setPaused('draft-2', true);
      expect(hasDrivingOrderFrom(notifier.state), isFalse);
    });

    test('пустой draftId игнорируется', () {
      final notifier = OrderActivityNotifier()
        ..register('')
        ..setPaused('', true)
        ..unregister('');
      expect(notifier.state, isEmpty);
    });

    test('снятие паузы с незарегистрированного заказа регистрирует его',
        () {
      final notifier = OrderActivityNotifier()..setPaused('draft-x', false);
      expect(notifier.state['draft-x'], isFalse);
      expect(hasDrivingOrderFrom(notifier.state), isTrue);
    });
  });
}
