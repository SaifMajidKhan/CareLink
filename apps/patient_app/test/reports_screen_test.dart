import 'package:carelink_patient/connected/screens/reports_screen.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_connected_store.dart';

final today = DateTime(2026, 12, 8, 21);

Map<String, dynamic> dose(String day, String status, {String name = 'Amlodipine'}) => {
  'key': '$name|$day|$status',
  'day': day,
  'name': name,
  'status': status,
  'report': null,
};

final doses = [
  for (final day in ['2026-12-05', '2026-12-06', '2026-12-07']) dose(day, 'taken'),
  dose('2026-12-08', 'skipped', name: 'Metformin'),
];

final readings = [
  {'kind': 'blood_pressure', 'value': 130, 'secondary': 80, 'unit': 'mmHg', 'measured_at': '2026-12-07T08:00:00'},
  {'kind': 'blood_pressure', 'value': 140, 'secondary': 90, 'unit': 'mmHg', 'measured_at': '2026-12-08T08:00:00'},
];

Future<void> open(
  WidgetTester tester, {
  double scale = 1,
  List<Map<String, dynamic>>? rows,
  PdfSharer? share,
}) async {
  final api = UiApi()..readings = readings;
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(scale)),
        child: child!,
      ),
      home: ReportsScreen(
        store: UiStore(api),
        doses: rows ?? doses,
        today: today,
        patientName: 'Amina Khan',
        condition: 'both',
        share: share ?? (_, _) async {},
      ),
    ),
  );
  await tester.pumpAndSettle();
}

Future<void> pickPeriod(WidgetTester tester, String label) async {
  await tester.tap(find.byKey(const ValueKey('report-period')));
  await tester.pumpAndSettle();
  await tester.ensureVisible(find.text(label).last);
  await tester.pumpAndSettle();
  await tester.tap(find.text(label).last);
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('shows the taken rate, medicines and readings for the period', (tester) async {
    await open(tester);
    expect(find.text('75%'), findsOneWidget);
    expect(find.text('3 of 4 due doses reported taken'), findsOneWidget);
    // The medicine list is below the chart; scroll to it first.
    await tester.scrollUntilVisible(find.text('Metformin'), 200);
    expect(find.text('Amlodipine'), findsOneWidget);
    expect(find.text('Metformin'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Average 135/85 mmHg'), 200);
    expect(find.text('Average 135/85 mmHg'), findsOneWidget);
  });

  testWidgets('switching to 30 days keeps the same figures when nothing older exists', (tester) async {
    await open(tester);
    expect(find.text('Last 7 days'), findsOneWidget);
    await pickPeriod(tester, 'Last 30 days');
    expect(find.text('Last 30 days'), findsOneWidget);
    expect(find.text('75%'), findsOneWidget);
    expect(find.textContaining('9 Nov'), findsOneWidget);
  });

  testWidgets('with no past doses the screen explains instead of showing 0%', (tester) async {
    await open(tester, rows: []);
    expect(find.textContaining('No doses were due'), findsOneWidget);
    expect(find.text('0%'), findsNothing);
  });

  testWidgets('the report can be copied for a doctor', (tester) async {
    String? copied;
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (call) async {
      if (call.method == 'Clipboard.setData') {
        copied = (call.arguments as Map)['text'] as String?;
      }
      return null;
    });
    addTearDown(() => tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, null));
    await open(tester);
    await tester.scrollUntilVisible(find.text('Copy as text'), 300, scrollable: find.byType(Scrollable).first);
    await tester.tap(find.text('Copy as text'));
    await tester.pumpAndSettle();
    expect(copied, contains('Doses reported taken: 3 of 4 (75%)'));
    expect(find.textContaining('Report copied'), findsOneWidget);
  });

  testWidgets('fits a small phone with larger text', (tester) async {
    tester.view.physicalSize = const Size(320, 740);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await open(tester, scale: 1.8);
    for (var i = 0; i < 6; i++) {
      await tester.drag(find.byType(Scrollable).first, const Offset(0, -400));
      await tester.pumpAndSettle();
    }
    expect(tester.takeException(), isNull);
    await tester.drag(find.byType(Scrollable).first, const Offset(0, 4000));
    await tester.pumpAndSettle();
    await pickPeriod(tester, 'Last 30 days');
    expect(tester.takeException(), isNull);
  });

  testWidgets('the report is shared as a PDF to other apps', (tester) async {
    Uint8List? sent;
    String? name;
    await open(
      tester,
      share: (bytes, filename) async {
        sent = bytes;
        name = filename;
      },
    );
    await tester.tap(find.byTooltip('Share PDF'));
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 500)));
    await tester.pumpAndSettle();
    expect(name, 'CareLink-report-2026-12-08.pdf');
    expect(String.fromCharCodes(sent!.take(4)), '%PDF');
  });

  testWidgets('the last 24 hours counts only doses scheduled in that time', (tester) async {
    final rows = [
      {
        'key': 'a',
        'day': '2026-12-07',
        'name': 'Amlodipine',
        'status': 'taken',
        'scheduled_at': '2026-12-07T08:00:00',
        'report': null,
      },
      {
        'key': 'b',
        'day': '2026-12-08',
        'name': 'Amlodipine',
        'status': 'taken',
        'scheduled_at': '2026-12-08T08:00:00',
        'report': null,
      },
      {
        'key': 'c',
        'day': '2026-12-07',
        'name': 'Metformin',
        'status': 'skipped',
        'scheduled_at': '2026-12-07T22:00:00',
        'report': null,
      },
    ];
    await open(tester, rows: rows);
    await pickPeriod(tester, 'Last 24 hours');
    // 7 Dec 22:00 and 8 Dec 08:00 are within 24 hours of 8 Dec 21:00.
    expect(find.text('1 of 2 due doses reported taken'), findsOneWidget);
  });
}
