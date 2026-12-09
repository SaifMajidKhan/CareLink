import 'package:carelink_patient/connected/views/today_view.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

/// A fixed "now" keeps the greeting and the Morning/Evening groups stable.
final now = DateTime(2026, 11, 4, 10, 30);

Map<String, dynamic> dose(
  String name,
  DateTime at, {
  String status = 'not_confirmed',
  bool pending = false,
}) => {
  'key': '$name-${at.toIso8601String()}',
  'schedule_id': 'schedule-$name',
  'day': '${at.year}-${at.month}-${at.day}',
  'time': '${at.hour}:${at.minute}',
  'name': name,
  'instructions': 'After food',
  'scheduled_at': at.toIso8601String(),
  'status': status,
  'pending': pending,
  'report': status == 'taken' || status == 'skipped'
      ? {
          'outcome': status,
          'version': 1,
          'recorded_at': at.toUtc().toIso8601String(),
          if (status == 'taken') 'taken_at': at.toUtc().toIso8601String(),
        }
      : null,
};

class Calls {
  final taken = <String>[], skipped = <String>[], details = <String>[];
  final recorded = <String>[];
  var added = 0, scanned = 0, history = 0;
}

Future<Calls> showToday(
  WidgetTester tester,
  List<Map<String, dynamic>> doses, {
  List<Map<String, dynamic>>? allDoses,
  List<Map<String, dynamic>> readings = const [],
  double scale = 1,
  bool withHistory = false,
}) async {
  final calls = Calls();
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(
          context,
        ).copyWith(textScaler: TextScaler.linear(scale)),
        child: child!,
      ),
      home: Scaffold(
        body: TodayView(
          name: 'amina khan',
          now: now,
          doses: doses,
          allDoses: allDoses ?? doses,
          readings: readings,
          onDoseDetails: (d) => calls.details.add('${d['name']}'),
          onTake: (d) => calls.taken.add('${d['name']}'),
          onSkip: (d) => calls.skipped.add('${d['name']}'),
          onRecord: (d) => calls.recorded.add('${d['name']}'),
          onSnooze: (_) {},
          onAdd: () => calls.added++,
          onScan: () => calls.scanned++,
          onHistory: withHistory ? () => calls.history++ : null,
          onCare: () {},
          onIdentity: () {},
          onBloodPressure: () {},
          onSugar: () {},
          onSteps: () {},
          updated: now.toIso8601String(),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
  return calls;
}

void main() {
  testWidgets('greets by first name and puts the due dose first', (
    tester,
  ) async {
    final calls = await showToday(tester, [
      dose('Metformin', DateTime(2026, 11, 4, 8), status: 'taken'),
      dose('Amlodipine', DateTime(2026, 11, 4, 9)),
      dose('Insulin', DateTime(2026, 11, 4, 20)),
    ]);
    expect(find.text('Good morning, Amina'), findsOneWidget);
    final card = find.byKey(const ValueKey('next-dose-card'));
    expect(
      find.descendant(of: card, matching: find.text('Amlodipine')),
      findsOneWidget,
    );
    expect(
      find.descendant(of: card, matching: find.textContaining('Due now')),
      findsOneWidget,
    );
    await tester.tap(find.byKey(const ValueKey('take-next')));
    expect(calls.taken, ['Amlodipine']);
    await tester.tap(find.byKey(const ValueKey('skip-next')));
    expect(calls.skipped, ['Amlodipine']);
    expect(find.text('1 of 3 taken'), findsOneWidget);
  });

  testWidgets('Scan a prescription is a big button near the top', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(360, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final calls = await showToday(tester, [
      for (var i = 0; i < 8; i++)
        dose('Medicine $i', DateTime(2026, 11, 4, 12 + i)),
    ]);
    final scan = find.byKey(const ValueKey('scan-prescription'));
    expect(scan.hitTestable(), findsOneWidget);
    await tester.tap(scan);
    expect(calls.scanned, 1);
    await tester.tap(find.text('Add medicine'));
    expect(calls.added, 1);
  });

  testWidgets('shows All done when every dose is recorded', (tester) async {
    await showToday(tester, [
      dose('Metformin', DateTime(2026, 11, 4, 8), status: 'taken'),
    ]);
    expect(find.text('All done for today'), findsOneWidget);
    expect(find.byKey(const ValueKey('take-next')), findsNothing);
    // The recorded medicine is still listed.
    expect(find.text('Metformin'), findsOneWidget);
    expect(find.text('1 of 1 taken'), findsOneWidget);
  });

  testWidgets('a dose saved offline is not offered again', (tester) async {
    await showToday(tester, [
      dose('Metformin', DateTime(2026, 11, 4, 8), pending: true)
        ..['report'] = {'outcome': 'taken'},
    ]);
    expect(find.text('All done for today'), findsOneWidget);
    expect(find.text('Saved on this phone—waiting to upload'), findsOneWidget);
  });

  testWidgets('groups the list by time of day with a one-tap tick', (
    tester,
  ) async {
    final calls = await showToday(tester, [
      dose('Metformin', DateTime(2026, 11, 4, 8)),
      dose('Insulin', DateTime(2026, 11, 4, 20)),
    ]);
    expect(find.text('MORNING'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.text('EVENING'),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.text('EVENING'), findsOneWidget);
    await tester.ensureVisible(find.byTooltip('Mark Insulin as taken'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Mark Insulin as taken'));
    expect(calls.taken, ['Insulin']);
    await tester.tap(find.text('Insulin').last);
    expect(calls.details, ['Insulin']);
  });

  testWidgets('a dose missed yesterday asks for attention', (tester) async {
    final yesterday = dose('Amlodipine', DateTime(2026, 11, 3, 21));
    final calls = await showToday(
      tester,
      [dose('Metformin', DateTime(2026, 11, 4, 12))],
      allDoses: [yesterday, dose('Metformin', DateTime(2026, 11, 4, 12))],
    );
    expect(find.text('Needs your attention (1)'), findsOneWidget);
    expect(find.text('Amlodipine not recorded'), findsOneWidget);
    await tester.ensureVisible(find.text('Record'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Record'));
    expect(calls.recorded, ['Amlodipine']);
  });

  testWidgets('empty Today offers to add or scan the first medicine', (
    tester,
  ) async {
    final calls = await showToday(tester, []);
    expect(find.text('No medicines scheduled today'), findsOneWidget);
    await tester.tap(find.text('Add your first medicine'));
    expect(calls.added, 1);
    await tester.tap(find.text('Scan a prescription'));
    expect(calls.scanned, 1);
  });

  testWidgets('health cards show the latest reading', (tester) async {
    await showToday(
      tester,
      [],
      readings: [
        {
          'kind': 'blood_pressure',
          'value': 128,
          'secondary': 82,
          'measured_at': DateTime(2026, 11, 3, 9).toIso8601String(),
        },
        {
          'kind': 'blood_pressure',
          'value': 140,
          'secondary': 90,
          'measured_at': DateTime(2026, 11, 1, 9).toIso8601String(),
        },
      ],
    );
    expect(find.text('128/82'), findsOneWidget);
    expect(find.text('140/90'), findsNothing);
  });

  testWidgets('the full home fits a small phone with large text', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 700);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final errors = <FlutterErrorDetails>[];
    final handler = FlutterError.onError;
    FlutterError.onError = (error) {
      errors.add(error);
      handler?.call(error);
    };
    addTearDown(() => FlutterError.onError = handler);
    final today = [
      dose('Amlodipine with a long name', DateTime(2026, 11, 4, 9)),
      dose('Metformin', DateTime(2026, 11, 4, 13), status: 'taken'),
      dose('Insulin', DateTime(2026, 11, 4, 22)),
    ];
    await showToday(
      tester,
      today,
      allDoses: [dose('Aspirin', DateTime(2026, 11, 3, 20)), ...today],
      readings: [
        {
          'kind': 'glucose',
          'value': 142,
          'unit': 'mg/dL',
          'measured_at': DateTime(2026, 11, 4, 7).toIso8601String(),
        },
      ],
      scale: 1.8,
    );
    for (var i = 0; i < 6; i++) {
      await tester.drag(find.byType(Scrollable).first, const Offset(0, -400));
      await tester.pumpAndSettle();
    }
    expect(
      tester.takeException(),
      isNull,
      reason: errors.map((e) => e.toString()).join('\n'),
    );
    expect(errors, isEmpty, reason: errors.join('\n'));
  });

  testWidgets('a skipped dose shows in the summary and the card opens History', (
    tester,
  ) async {
    final calls = await showToday(tester, [
      dose('Metformin', DateTime(2026, 11, 4, 8), status: 'taken'),
      dose('Amlodipine', DateTime(2026, 11, 4, 9), status: 'skipped'),
    ], withHistory: true);
    expect(find.text('All done for today'), findsOneWidget);
    expect(find.text('1 taken · 1 skipped'), findsOneWidget);
    await tester.tap(find.text('See today in History'));
    expect(calls.history, 1);
  });
}
