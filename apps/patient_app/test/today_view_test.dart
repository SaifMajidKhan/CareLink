import 'package:carelink_patient/connected/views/today_view.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_connected_store.dart';

Future<void> showToday(
  WidgetTester tester,
  List<Map<String, dynamic>> doses, {
  VoidCallback? onAdd,
}) async {
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      home: Scaffold(
        body: TodayView(
          name: 'Amina Khan',
          doses: doses,
          doseBuilder: (dose) => Text('Focus: ${dose['name']}'),
          onDoseDetails: (_) {},
          onAdd: onAdd ?? () {},
          updated: 'just now',
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('keeps an Add medicine button once medicines exist', (
    tester,
  ) async {
    var added = 0;
    await showToday(tester, [uiDose()], onAdd: () => added++);
    expect(find.text('Add your first medicine'), findsNothing);
    await tester.tap(find.text('Add medicine'));
    expect(added, 1);
  });

  testWidgets('shows recorded doses openly when every dose is recorded', (
    tester,
  ) async {
    await showToday(tester, [uiDose(status: 'taken')]);
    expect(find.text("Today's doses are all recorded"), findsOneWidget);
    expect(find.text('1 of 1 recorded'), findsOneWidget);
    // The list starts expanded, so the recorded medicine is visible.
    expect(find.text('Medicine UI').hitTestable(), findsOneWidget);
  });

  testWidgets('does not count an unanswered dose as recorded', (tester) async {
    final second = uiDose(status: 'taken')..['key'] = 'dose-two';
    await showToday(tester, [uiDose(), second]);
    expect(find.text('Focus: Medicine UI'), findsOneWidget);
    expect(find.text("Today's doses are all recorded"), findsNothing);
    expect(find.text('1 of 2 recorded'), findsOneWidget);
  });
}
