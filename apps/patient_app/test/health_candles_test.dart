import 'package:carelink_patient/connected/views/health_view.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, dynamic> bp(int sys, int dia, DateTime at) => {
  'kind': 'blood_pressure',
  'value': sys,
  'secondary': dia,
  'measured_at': at.toUtc().toIso8601String(),
};

void main() {
  testWidgets('tapping a day candle shows that day, tapping again shows the latest', (tester) async {
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day, 0, 30);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(
          body: HealthView(
            readings: [
              bp(160, 72, today),
              bp(132, 86, today.subtract(const Duration(days: 2))),
            ],
            onBloodPressure: () {},
            onSugar: () {},
            onActivity: () {},
            onReadings: () {},
            onReports: () {},
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('160/72'), findsOneWidget);
    final card = find.byKey(const ValueKey('health-bp'));
    await tester.tap(find.descendant(of: card, matching: find.byKey(const ValueKey('candle-4'))));
    await tester.pumpAndSettle();
    expect(find.textContaining('132/86'), findsOneWidget);
    expect(find.textContaining('160/72'), findsNothing);
    await tester.tap(find.descendant(of: card, matching: find.byKey(const ValueKey('candle-4'))));
    await tester.pumpAndSettle();
    expect(find.textContaining('160/72'), findsOneWidget);
  });
}
