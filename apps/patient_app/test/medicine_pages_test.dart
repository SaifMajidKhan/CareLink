import 'dart:typed_data';

import 'package:carelink_patient/connected/screens/manage_schedules_screen.dart';
import 'package:carelink_patient/connected/screens/prescription_scan_screen.dart';
import 'package:carelink_patient/connected/screens/schedule_form.dart';
import 'package:carelink_patient/connected/screens/welcome_screen.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_connected_store.dart';

Future<void> show(WidgetTester tester, Widget page) async {
  await tester.pumpWidget(MaterialApp(theme: AppTheme.light, home: page));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('Add a medicine saves name, how much, times and food', (tester) async {
    final api = UiApi();
    await show(tester, ScheduleForm(api: api));
    await tester.enterText(find.byKey(const ValueKey('schedule-name')), 'Amlodipine 5 mg');
    await tester.enterText(find.byKey(const ValueKey('schedule-instructions')), '1 tablet');
    await tester.tap(find.byKey(const ValueKey('slot-Morning')));
    await tester.tap(find.byKey(const ValueKey('slot-Night')));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.byKey(const ValueKey('food-after')),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('food-after')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Save medicine'));
    await tester.pumpAndSettle();
    final body = api.writes.single.body;
    expect(api.writes.single.path, '/schedules');
    expect(body['name'], 'Amlodipine 5 mg');
    expect(body['instructions'], '1 tablet after food');
    expect(body['times'], ['08:00', '22:00']);
    expect(body['timezone'], 'Asia/Karachi');
    expect(body['important'], isFalse);
    expect(body['end'], isNull);
  });

  testWidgets('tapping a time again removes it', (tester) async {
    await show(tester, ScheduleForm(api: UiApi()));
    final morning = find.byKey(const ValueKey('slot-Morning'));
    await tester.tap(morning);
    await tester.pumpAndSettle();
    expect(find.descendant(of: morning, matching: find.byIcon(Icons.check_circle_rounded)), findsOneWidget);
    await tester.tap(morning);
    await tester.pumpAndSettle();
    expect(find.descendant(of: morning, matching: find.byIcon(Icons.check_circle_rounded)), findsNothing);
  });

  testWidgets('My medicines has an add button and a scan shortcut', (tester) async {
    final api = UiApi()
      ..schedules = [
        {
          'id': 'a',
          'name': 'Amlodipine 5 mg',
          'instructions': '1 tablet after food',
          'times': ['08:00'],
          'start': '2026-12-01',
          'end': null,
          'timezone': 'Asia/Karachi',
          'important': true,
        },
      ];
    var scans = 0;
    await show(
      tester,
      ManageSchedulesScreen(
        api: api,
        patientId: 'patient-ui',
        onScan: () async => scans++,
      ),
    );
    expect(find.byKey(const ValueKey('add-medicine')), findsOneWidget);
    expect(find.text('Amlodipine 5 mg'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('scan-more')));
    await tester.pumpAndSettle();
    expect(scans, 1);
    await tester.tap(find.byKey(const ValueKey('add-medicine')));
    await tester.pumpAndSettle();
    expect(find.byType(ScheduleForm), findsOneWidget);
  });

  testWidgets('after sign-up, Add your medicines offers scan or type', (tester) async {
    var scan = 0, type = 0;
    await show(tester, SetupFirstMedScreen(onScan: () => scan++, onType: () => type++));
    await tester.tap(find.byKey(const ValueKey('setup-scan')));
    await tester.tap(find.byKey(const ValueKey('setup-type')));
    expect((scan, type), (1, 1));
    expect(find.text('I’ll do it later'), findsOneWidget);
  });

  testWidgets('the scan screen takes a photo, then offers Read or Retake', (tester) async {
    await show(
      tester,
      PrescriptionScanScreen(
        api: UiApi(),
        liveCamera: false,
        picker: ({required bool camera}) async => PrescriptionPhoto(_png, 'image/png'),
      ),
    );
    expect(find.text('Scan a prescription'), findsOneWidget);
    expect(find.text('Enter the medicines manually'), findsOneWidget);
    expect(find.byTooltip('Choose a photo from the gallery'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('scan-take-photo')));
    await tester.pumpAndSettle();
    expect(find.text('Check the photo'), findsOneWidget);
    expect(find.byKey(const ValueKey('scan-read')), findsOneWidget);
    await tester.tap(find.text('Retake'));
    await tester.pumpAndSettle();
    expect(find.text('Scan a prescription'), findsOneWidget);
  });

  testWidgets('Enter the medicines manually opens Add a medicine', (tester) async {
    await show(tester, PrescriptionScanScreen(api: UiApi(), liveCamera: false));
    await tester.tap(find.byKey(const ValueKey('scan-manual')));
    await tester.pumpAndSettle();
    expect(find.byType(ScheduleForm), findsOneWidget);
  });
}

/// A 1×1 transparent PNG.
final _png = Uint8List.fromList(const [
  0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0x00, 0x00, 0x0D, 0x49, 0x48, 0x44, 0x52,
  0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01, 0x08, 0x06, 0x00, 0x00, 0x00, 0x1F, 0x15, 0xC4,
  0x89, 0x00, 0x00, 0x00, 0x0A, 0x49, 0x44, 0x41, 0x54, 0x78, 0x9C, 0x63, 0x00, 0x01, 0x00, 0x00,
  0x05, 0x00, 0x01, 0x0D, 0x0A, 0x2D, 0xB4, 0x00, 0x00, 0x00, 0x00, 0x49, 0x45, 0x4E, 0x44, 0xAE,
  0x42, 0x60, 0x82,
]);
