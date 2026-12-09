import 'package:carelink_patient/connected/data/health_source.dart';
import 'package:carelink_patient/connected/models/health_guide.dart';
import 'package:carelink_patient/connected/models/health_summary.dart';
import 'package:carelink_patient/connected/screens/activity_screen.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

final now = DateTime(2026, 12, 8, 21);

class FakeHealthSource implements HealthSource {
  FakeHealthSource({
    this.state = HealthAvailability.available,
    this.connected = true,
    this.allow = true,
  });
  HealthAvailability state;
  bool connected, allow;
  int connectCalls = 0;
  Map<int, int> stepsByDay = {8: 4200, 7: 8000, 6: 0, 5: 6000};
  List<HealthSample> vitals = [
    HealthSample('heart_rate', 70, DateTime(2026, 12, 7, 9), 'com.sec.android.app.shealth'),
    HealthSample('heart_rate', 80, DateTime(2026, 12, 8, 9), 'com.sec.android.app.shealth'),
    HealthSample('systolic', 128, DateTime(2026, 12, 8, 8), 'com.mi.health'),
    HealthSample('diastolic', 82, DateTime(2026, 12, 8, 8), 'com.mi.health'),
  ];

  String maker = 'samsung samsung';
  @override
  Future<String> deviceMaker() async => maker;
  @override
  Future<HealthAvailability> availability() async => state;
  @override
  Future<void> install() async {}
  @override
  Future<bool> connect() async {
    connectCalls++;
    connected = allow;
    return allow;
  }

  @override
  Future<bool> isConnected() async => connected;
  Object? stepsError;
  @override
  Future<int> steps(DateTime from, DateTime to) async {
    if (stepsError != null) throw stepsError!;
    return stepsByDay[from.day] ?? 0;
  }
  @override
  Future<List<HealthSample>> samples(DateTime from, DateTime to) async => vitals;
}

Future<void> open(WidgetTester tester, FakeHealthSource source, {double scale = 1}) async {
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(scale)),
        child: child!,
      ),
      home: ActivityScreen(key: UniqueKey(), source: source, today: now),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  test('summary pairs blood pressure, averages heart rate and ignores empty step days', () {
    final summary = HealthSummary(
      steps: [
        DailySteps(DateTime(2026, 12, 6), 0),
        DailySteps(DateTime(2026, 12, 7), 8000),
        DailySteps(DateTime(2026, 12, 8), 4000),
      ],
      samples: FakeHealthSource().vitals,
    );
    expect(summary.todaySteps, 4000);
    expect(summary.averageSteps, 6000);
    expect(summary.totalSteps, 12000);
    expect(summary.averageHeartRate, 75);
    expect(summary.pressure.single.systolic, 128);
    expect(summary.pressure.single.diastolic, 82);
    expect(summary.sources, {'Samsung Health', 'Mi Fitness'});
    expect(formatCount(12345), '12,345');
    expect(formatCount(800), '800');
    expect(healthSourceName('some.other.app'), 'some.other.app');
  });

  testWidgets('asks before reading anything, then shows steps and vitals', (tester) async {
    final source = FakeHealthSource(connected: false);
    await open(tester, source);
    expect(find.text('Connect Health Connect'), findsOneWidget);
    expect(find.textContaining('Stays on this phone'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('connect-health')));
    await tester.pumpAndSettle();
    expect(source.connectCalls, 1);
    expect(find.text('4,200'), findsOneWidget);
    expect(find.textContaining('Samsung Health'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('80 bpm'), 200);
    expect(find.text('80 bpm'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('128/82 mmHg'), 200);
    expect(find.text('128/82 mmHg'), findsOneWidget);
  });

  testWidgets('a blocked steps read is explained, not shown as 0', (tester) async {
    final source = FakeHealthSource()..stepsError = Exception('SecurityException: READ_STEPS not granted');
    await open(tester, source);
    expect(find.textContaining('not allowed to read steps'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Choose what to share'), 200, scrollable: find.byType(Scrollable).first);
    await tester.ensureVisible(find.text('Choose what to share'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Choose what to share'));
    await tester.pumpAndSettle();
    expect(source.connectCalls, 1);
  });

  test('picks setup steps from the phone maker', () {
    expect(guideFor('samsung samsung').key, 'samsung');
    expect(guideFor('Xiaomi Redmi').key, 'xiaomi');
    expect(guideFor('Xiaomi POCO').key, 'xiaomi');
    expect(guideFor('INFINIX Infinix').key, 'transsion');
    expect(guideFor('TECNO TECNO').key, 'transsion');
    expect(guideFor('Google google').key, 'other');
    expect(guideFor('').key, 'other');
  });

  testWidgets('shows the guide for the detected phone, and lets the patient switch', (tester) async {
    final source = FakeHealthSource(connected: false)..maker = 'Xiaomi Redmi';
    await open(tester, source);
    await tester.scrollUntilVisible(find.text('Set up on your Xiaomi, Redmi or POCO phone'), 200, scrollable: find.byType(Scrollable).first);
    expect(find.textContaining('Third-party data'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Using a different phone?'), 200, scrollable: find.byType(Scrollable).first);
    await tester.ensureVisible(find.text('Using a different phone?'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Using a different phone?'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.widgetWithText(ChoiceChip, 'Samsung'), 200, scrollable: find.byType(Scrollable).first);
    await tester.ensureVisible(find.widgetWithText(ChoiceChip, 'Samsung'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(ChoiceChip, 'Samsung'));
    await tester.pumpAndSettle();
    expect(find.text('Set up on your Samsung phone'), findsOneWidget);
  });

  testWidgets('connected with no data shows the setup steps', (tester) async {
    final source = FakeHealthSource()
      ..stepsByDay = {}
      ..vitals = [];
    await open(tester, source);
    expect(find.text('Set up on your Samsung phone'), findsOneWidget);
    expect(find.text('Open Samsung Health'), findsOneWidget);
  });

  testWidgets('before asking, the screen explains the data use and links the privacy policy', (tester) async {
    await open(tester, FakeHealthSource(connected: false));
    expect(find.textContaining('Never sold or used for advertising'), findsOneWidget);
    expect(find.textContaining('not uploaded'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('health-privacy-policy')));
    await tester.pumpAndSettle();
    expect(find.text('CareLink Privacy Policy'), findsOneWidget);
  });

  testWidgets('tapping an earlier day shows that day\'s steps', (tester) async {
    await open(tester, FakeHealthSource());
    expect(find.text('4,200'), findsOneWidget);
    expect(find.text('today'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('steps-day-5')));
    await tester.pumpAndSettle();
    expect(find.text('8,000'), findsOneWidget);
    expect(find.text('Mon, 7 Dec'), findsOneWidget);
  });

  testWidgets('declining permission keeps the connect button', (tester) async {
    final source = FakeHealthSource(connected: false, allow: false);
    await open(tester, source);
    await tester.tap(find.byKey(const ValueKey('connect-health')));
    await tester.pumpAndSettle();
    expect(find.textContaining('Nothing was allowed'), findsOneWidget);
    expect(find.text('Connect Health Connect'), findsOneWidget);
  });

  testWidgets('explains when Health Connect is missing or needs installing', (tester) async {
    await open(tester, FakeHealthSource(state: HealthAvailability.unavailable));
    expect(find.textContaining('not available on this phone'), findsOneWidget);
    await open(tester, FakeHealthSource(state: HealthAvailability.needsUpdate));
    expect(find.text('Install Health Connect'), findsOneWidget);
  });

  testWidgets('fits a small phone with larger text', (tester) async {
    tester.view.physicalSize = const Size(320, 740);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await open(tester, FakeHealthSource(), scale: 1.8);
    for (var i = 0; i < 6; i++) {
      await tester.drag(find.byType(Scrollable).first, const Offset(0, -400));
      await tester.pumpAndSettle();
    }
    expect(tester.takeException(), isNull);
    await open(tester, FakeHealthSource(connected: false), scale: 1.8);
    expect(tester.takeException(), isNull);
  });
}
