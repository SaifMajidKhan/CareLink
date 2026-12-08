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

Future<void> open(WidgetTester tester, {double scale = 1, List<Map<String, dynamic>>? rows}) async {
  final api = UiApi()..readings = readings;
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(scale)),
        child: child!,
      ),
      home: ReportsScreen(store: UiStore(api), doses: rows ?? doses, today: today),
    ),
  );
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
    await tester.tap(find.text('30 days'));
    await tester.pumpAndSettle();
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
    await tester.tap(find.byTooltip('Copy report'));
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
    await tester.tap(find.text('30 days'));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
  });
}
