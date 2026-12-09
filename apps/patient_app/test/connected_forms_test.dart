import 'package:carelink_patient/connected/screens/reading_form.dart';
import 'package:carelink_patient/connected/screens/care_screen.dart';
import 'package:carelink_patient/connected/screens/report_form.dart';
import 'package:carelink_patient/connected/widgets/bp_monitor_guide.dart';
import 'package:carelink_patient/connected/screens/schedule_form.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_connected_store.dart';

Future<void> open(WidgetTester tester, Widget page) async {
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      home: Builder(
        builder: (context) => Scaffold(
          body: Center(
            child: FilledButton(
              onPressed: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => page),
              ),
              child: const Text('Open test page'),
            ),
          ),
        ),
      ),
    ),
  );
  await tester.tap(find.text('Open test page'));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('caregiver access changes only after patient confirmation', (
    tester,
  ) async {
    final api = UiApi()
      ..connections = [
        {
          'id': 'care-ui',
          'caregiver_name': 'Mariam Khan',
          'caregiver_clinic_name': 'City Medical Clinic',
          'state': 'pending',
        },
      ];
    await open(tester, CareScreen(api: api));
    final clinic = find.text('City Medical Clinic');
    expect(clinic, findsOneWidget);
    expect(
      tester.getTopLeft(clinic).dy,
      greaterThan(tester.getTopLeft(find.text('Mariam Khan')).dy),
    );
    await uiPress(tester, find.text('Review request'));
    expect(
      find.descendant(of: find.byType(AlertDialog), matching: clinic),
      findsOneWidget,
    );
    expect(
      find.textContaining('They cannot change your medicines or reports.'),
      findsOneWidget,
    );
    expect(api.writes, isEmpty);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(api.writes, isEmpty);
    await uiPress(tester, find.text('Review request'));
    await tester.tap(find.text('Approve connection'));
    await tester.pumpAndSettle();
    expect(api.writes.single.path, '/connections/care-ui');
    expect(api.writes.single.body['action'], 'accept');
  });

  testWidgets(
    'dose form still queues a skipped report with the correct fields',
    (tester) async {
      final store = UiStore(UiApi());
      var notificationCancelled = false;
      await open(
        tester,
        ReportForm(
          dose: uiDose(),
          store: store,
          afterSave: () async {
            notificationCancelled = true;
          },
        ),
      );
      await uiPress(tester, find.text('Skipped'));
      await tester.tap(find.text('Save record'));
      await tester.pumpAndSettle();
      final body = store.queued.single['body'] as Map;
      expect(body['outcome'], 'skipped');
      expect(body['taken_at'], isNull);
      expect(body['approximate'], isFalse);
      expect(body['expected_version'], 0);
      expect(notificationCancelled, isTrue);
      expect(find.text('Open test page'), findsOneWidget);
    },
  );

  testWidgets(
    'correcting a report still requires a reason and server version',
    (tester) async {
      final store = UiStore(UiApi());
      await open(
        tester,
        ReportForm(
          dose: uiDose(status: 'taken'),
          store: store,
          afterSave: () async {},
        ),
      );
      await uiPress(tester, find.text('Skipped'));
      await tester.tap(find.text('Save record'));
      await tester.pumpAndSettle();
      expect(store.queued, isEmpty);
      await uiPress(tester, find.byType(TextField));
      await tester.enterText(
        find.byType(TextField),
        'Correcting my earlier tap',
      );
      await tester.tap(find.text('Save record'));
      await tester.pumpAndSettle();
      expect(store.queued.single['body']['expected_version'], 1);
      expect(
        store.queued.single['body']['reason'],
        'Correcting my earlier tap',
      );
    },
  );

  testWidgets('medicine form checks required details before API writes', (
    tester,
  ) async {
    final api = UiApi();
    await open(tester, ScheduleForm(api: api));
    await tester.tap(find.text('Save medicine'));
    await tester.pumpAndSettle();
    expect(api.writes, isEmpty);
    expect(find.text('Enter the medicine name.'), findsOneWidget);
    expect(find.text('Enter how much you take, as prescribed.'), findsOneWidget);
    expect(find.text('Choose when you take it.'), findsOneWidget);
  });

  testWidgets(
    'reading form preserves blood-pressure fields and measurement time',
    (tester) async {
      final api = UiApi();
      await open(tester, ReadingForm(api: api));
      await tester.enterText(
        find.byKey(const ValueKey('reading-value')),
        '120',
      );
      await tester.enterText(
        find.byKey(const ValueKey('reading-secondary')),
        '80',
      );
      await tester.tap(find.text('Save reading'));
      await tester.pumpAndSettle();
      final body = api.writes.single.body;
      expect(body['kind'], 'blood_pressure');
      expect(body['value'], 120);
      expect(body['secondary'], 80);
      expect(body['unit'], 'mmHg');
      expect(body.containsKey('pulse'), isFalse); // Pulse is optional.
      expect(DateTime.parse(body['measured_at']).isUtc, isTrue);
    },
  );

  testWidgets('the monitor drawing lights up the number being typed', (tester) async {
    final api = UiApi();
    await open(tester, ReadingForm(api: api));
    expect(find.byType(BpMonitorGuide), findsOneWidget);
    expect(find.text('Use the numbers on your machine'), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('reading-value')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('bp-row-sys-lit')), findsOneWidget);
    expect(find.text('The TOP big number'), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('reading-value')), '135');
    await tester.pumpAndSettle();
    // The typed number appears on the drawn screen.
    expect(find.descendant(of: find.byType(BpMonitorGuide), matching: find.text('135')), findsOneWidget);

    // Focus it as the keyboard's Next key would (the Save bar covers it in this small test window).
    await tester.showKeyboard(find.byKey(const ValueKey('reading-secondary')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('bp-row-dia-lit')), findsOneWidget);
    expect(find.byKey(const ValueKey('bp-row-sys-lit')), findsNothing);
    expect(find.text('The MIDDLE big number'), findsOneWidget);

    // Swapped numbers get a friendly warning straight away.
    await tester.enterText(find.byKey(const ValueKey('reading-secondary')), '150');
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('bp-swapped')), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('reading-secondary')), '85');
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('bp-swapped')), findsNothing);

    // Focus it as the keyboard's Next key would (the Save bar covers it in this small test window).
    await tester.showKeyboard(find.byKey(const ValueKey('reading-pulse')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('bp-row-pul-lit')), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('reading-pulse')), '72');
    await tester.tap(find.text('Save reading'));
    await tester.pumpAndSettle();
    final body = api.writes.single.body;
    expect(body['value'], 135);
    expect(body['secondary'], 85);
    expect(body['pulse'], 72);
  });

  testWidgets('changing glucose units clears the old numeric value', (
    tester,
  ) async {
    await open(tester, ReadingForm(api: UiApi()));
    // Blood pressure | Sugar switch at the top.
    await tester.tap(
      find.descendant(of: find.byKey(const ValueKey('reading-kind')), matching: find.text('Sugar')),
    );
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const ValueKey('reading-value')), '100');
    await tester.tap(
      find.descendant(of: find.byKey(const ValueKey('reading-unit')), matching: find.text('mmol/L')),
    );
    await tester.pumpAndSettle();
    final field = tester.widget<TextFormField>(
      find.byKey(const ValueKey('reading-value')),
    );
    expect(field.controller!.text, isEmpty);
    expect(
      tester.widget<SegmentedButton<String>>(find.byKey(const ValueKey('reading-unit'))).selected,
      {'mmol/L'},
    );
  });
}
