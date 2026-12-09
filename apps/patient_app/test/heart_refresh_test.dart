import 'package:carelink_patient/connected/views/health_view.dart';
import 'package:carelink_patient/connected/views/today_view.dart';
import 'package:carelink_patient/connected/widgets/heart_refresh.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  testWidgets('pulling down shows the heart and refreshes once', (tester) async {
    var refreshed = 0;
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(
          body: HeartRefresh(
            onRefresh: () async => refreshed++,
            child: ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              children: [for (var i = 0; i < 5; i++) ListTile(title: Text('Row $i'))],
            ),
          ),
        ),
      ),
    );
    // A small pull does nothing.
    await tester.drag(find.text('Row 0'), const Offset(0, 60));
    await tester.pumpAndSettle();
    expect(refreshed, 0);
    expect(find.byKey(const ValueKey('heart-refresh')), findsNothing);

    // A full pull shows the heart while refreshing, then it goes away.
    final gesture = await tester.startGesture(tester.getCenter(find.text('Row 0')));
    await gesture.moveBy(const Offset(0, 100));
    await gesture.moveBy(const Offset(0, 100));
    await gesture.moveBy(const Offset(0, 100));
    await tester.pump();
    expect(find.byKey(const ValueKey('heart-refresh')), findsOneWidget);
    await gesture.up();
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.byKey(const ValueKey('heart-refresh')), findsOneWidget);
    await tester.pumpAndSettle();
    expect(refreshed, 1);
    expect(find.byKey(const ValueKey('heart-refresh')), findsNothing);
  });

  testWidgets('first load shows grey shapes on Today and Health', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(
          body: TodayView(
            name: 'Amina Khan',
            doses: const [],
            allDoses: const [],
            readings: const [],
            onDoseDetails: (_) {},
            onTake: (_) {},
            onSkip: (_) {},
            onAdd: () {},
            busy: true,
          ),
        ),
      ),
    );
    await tester.pump();
    expect(find.byKey(const ValueKey('today-skeleton')), findsOneWidget);
    expect(find.text('No medicines scheduled today'), findsNothing);
    await tester.pumpAndSettle();

    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(
          body: HealthView(
            readings: const [],
            loading: true,
            onBloodPressure: () {},
            onSugar: () {},
            onActivity: () {},
            onReadings: () {},
            onReports: () {},
          ),
        ),
      ),
    );
    await tester.pump();
    expect(find.byKey(const ValueKey('health-skeleton')), findsOneWidget);
    expect(find.textContaining('No readings yet'), findsNothing);
    await tester.pumpAndSettle();
  });
}
