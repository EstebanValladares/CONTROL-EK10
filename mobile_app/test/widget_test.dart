import 'package:flutter_test/flutter_test.dart';
import 'package:ek10_monitor/main.dart';

void main() {
  testWidgets('App renders login screen', (WidgetTester tester) async {
    await tester.pumpWidget(const Ek10MonitorApp());
    expect(find.text('EK10 Monitor'), findsOneWidget);
  });
}
