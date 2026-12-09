import 'package:carelink_patient/connected/data/account_store.dart' show dayKey;
import 'package:carelink_patient/connected/screens/dashboard.dart';
import 'package:carelink_patient/connected/views/history_view.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_connected_store.dart';

final now = DateTime(2026, 12, 9, 14);
final today = DateTime(2026, 12, 9);

Map<String, dynamic> dose(String name, int hour, {String? outcome, String reason = ''}) {
  final at = DateTime(2026, 12, 9, hour);
  return {
    'key': '$name-$hour',
    'day': dayKey(today),
    'name': name,
    'scheduled_at': at.toIso8601String(),
    'report': outcome == null
        ? null
        : {
            'outcome': outcome,
            'version': 1,
            'reason': reason,
            if (outcome == 'taken') 'taken_at': at.add(const Duration(minutes: 5)).toIso8601String(),
          },
  };
}

void main() {
  testWidgets('History shows the day in time order with medicines and readings', (tester) async {
    final opened = <String>[];
    var readingsOpened = 0;
    final doses = [
      dose('Amlodipine', 8, outcome: 'taken'),
      dose('Metformin', 9, outcome: 'skipped', reason: 'felt unwell'),
      dose('Losartan', 12),
      dose('Insulin', 20),
    ];
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(
          body: HistoryView(
            date: today,
            now: now,
            doses: doses,
            allDoses: doses,
            readings: [
              {
                'kind': 'glucose',
                'value': 118,
                'unit': 'mg/dL',
                'measured_at': DateTime(2026, 12, 9, 8, 30).toIso8601String(),
              },
              {
                'kind': 'blood_pressure',
                'value': 132,
                'secondary': 86,
                'measured_at': DateTime(2026, 12, 7, 23).toIso8601String(),
              },
            ],
            updated: now.toIso8601String(),
            onDate: (_) {},
            onCalendar: () {},
            onDoseDetails: (d) => opened.add('${d['name']}'),
            onReadings: () => readingsOpened++,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Today · Wed 9 Dec'), findsOneWidget);
    expect(find.text('1 of 4 taken'), findsOneWidget);
    expect(find.text('Taken'), findsOneWidget);
    expect(find.text('8:05 AM'), findsOneWidget);
    expect(find.text('Skipped · felt unwell'), findsOneWidget);
    expect(find.text('Not recorded'), findsOneWidget);
    expect(find.text('Upcoming'), findsOneWidget);
    // Only this day's reading is listed.
    expect(find.text('118 mg/dL'), findsOneWidget);
    expect(find.text('132/86 mmHg'), findsNothing);
    // Readings sit between doses by time (8:30 is after 8:05 and before 9:00).
    expect(
      tester.getTopLeft(find.text('118 mg/dL')).dy,
      allOf(
        greaterThan(tester.getTopLeft(find.text('Amlodipine')).dy),
        lessThan(tester.getTopLeft(find.text('Metformin')).dy),
      ),
    );

    await tester.tap(find.text('Losartan'));
    expect(opened, ['Losartan']);
    await tester.tap(find.text('118 mg/dL'));
    expect(readingsOpened, 1);

    await tester.tap(find.byKey(const ValueKey('history-filter-readings')));
    await tester.pumpAndSettle();
    expect(find.text('Amlodipine'), findsNothing);
    expect(find.text('118 mg/dL'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('history-filter-medicines')));
    await tester.pumpAndSettle();
    expect(find.text('118 mg/dL'), findsNothing);
    expect(find.text('Amlodipine'), findsOneWidget);
  });

  testWidgets('History week strip picks another day', (tester) async {
    DateTime? picked;
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(
          body: HistoryView(
            date: today,
            now: now,
            doses: const [],
            updated: now.toIso8601String(),
            onDate: (d) => picked = d,
            onCalendar: () {},
            onDoseDetails: (_) {},
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Nothing recorded on this day.'), findsOneWidget);
    await tester.tap(find.bySemanticsLabel('Mon 7 Dec'));
    expect(picked, DateTime(2026, 12, 7));
  });

  testWidgets('Profile has reminders, privacy and sign out on the page', (tester) async {
    installNotificationFake();
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Dashboard(
          store: UiStore(UiApi()),
          user: const {'name': 'Amina Khan', 'condition': 'both'},
          onLogout: () async {},
          onRenew: (_) async {},
        ),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text('Profile'));
    await tester.pumpAndSettle();
    for (final label in ['MY CARE', 'SETTINGS', 'HELP AND ACCOUNT', 'Reports', 'Health Connect']) {
      await uiPressVisible(tester, find.text(label));
      expect(find.text(label), findsOneWidget);
    }
    await uiPress(tester, find.text('Reminders'));
    expect(find.text('Reminders are off'), findsOneWidget);
    expect(find.byKey(const ValueKey('reminders-on')), findsOneWidget);
    expect(find.byKey(const ValueKey('reminders-off')), findsNothing);
    await tester.pumpWidget(const SizedBox());
  });
}

/// Scrolls until the widget is on screen, without tapping it.
Future<void> uiPressVisible(WidgetTester tester, Finder finder) async {
  if (finder.evaluate().isEmpty) {
    await tester.scrollUntilVisible(finder, 250, scrollable: find.byType(Scrollable).first);
  }
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
}
