import 'package:carelink_patient/connected/screens/dashboard.dart';
import 'package:carelink_patient/connected/screens/care_identity_screen.dart';
import 'package:carelink_patient/connected/screens/reading_form.dart';
import 'package:carelink_patient/connected/widgets/bp_monitor_guide.dart';
import 'package:carelink_patient/connected/widgets/connected_dose_card.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:qr_flutter/qr_flutter.dart';

import 'fake_connected_store.dart';

Future<void> launch(
  WidgetTester tester,
  UiStore store, {
  double scale = 1,
  Future<void> Function(Map<String, dynamic>)? onProfileChanged,
}) async {
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      builder: (context, child) => MediaQuery(
        data: MediaQuery.of(context)
            .copyWith(textScaler: TextScaler.linear(scale)),
        child: child!,
      ),
      home: Dashboard(
        store: store,
        user: const {'name': 'Amina Khan', 'condition': 'both'},
        onLogout: () async {},
        onRenew: (_) async {},
        onProfileChanged: onProfileChanged,
      ),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(installNotificationFake);

  testWidgets('empty Today has a working medicine entry action', (
    tester,
  ) async {
    await launch(tester, UiStore(UiApi()));
    await uiPress(tester, find.text('Add your first medicine'));
    expect(find.byKey(const ValueKey('schedule-name')), findsOneWidget);
    expect(find.text('How much'), findsOneWidget);
    expect(find.text('When do you take it?'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('Profile keeps QR behind the care-ID page', (tester) async {
    await launch(tester, UiStore(UiApi()));
    await tester.tap(find.text('Profile'));
    await tester.pumpAndSettle();
    expect(find.byType(QrImageView), findsNothing);
    await uiPress(tester, find.text('Your care ID'));
    expect(find.byType(CareIdentityScreen), findsOneWidget);
    expect(find.byType(QrImageView), findsOneWidget);
    expect(find.text('Copy patient ID'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('Today puts the due dose first and keeps correction reachable', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(360, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    final now = DateTime.now();
    final midnight = DateTime(now.year, now.month, now.day);
    final api = UiApi()
      ..doses = [
        uiDose(status: 'taken')
          ..['name'] = 'Morning medicine'
          ..['key'] = 'morning'
          ..['scheduled_at'] = midnight.toIso8601String(),
        uiDose()
          ..['name'] = 'Due medicine'
          ..['key'] = 'due'
          ..['scheduled_at'] = midnight.toIso8601String(),
        uiDose(status: 'upcoming')
          ..['name'] = 'Later medicine'
          ..['key'] = 'later'
          ..['scheduled_at'] = DateTime(
            now.year,
            now.month,
            now.day,
            23,
            59,
            59,
            999,
          ).toIso8601String(),
      ];
    await launch(tester, UiStore(api));
    final card = find.byKey(const ValueKey('next-dose-card'));
    expect(card.hitTestable(), findsOneWidget);
    expect(
      find.descendant(of: card, matching: find.text('Due medicine')),
      findsOneWidget,
    );
    expect(find.text('I took it').hitTestable(), findsOneWidget);
    expect(
      find.byKey(const ValueKey('scan-prescription')).hitTestable(),
      findsOneWidget,
    );
    // Recorded doses stay in the list, and tapping one opens its details.
    await uiPress(tester, find.text('Morning medicine'));
    expect(find.text('Dose details'), findsOneWidget);
    expect(find.text('Correct report').hitTestable(), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('I took it records the due dose in one tap', (tester) async {
    final now = DateTime.now();
    final midnight = DateTime(now.year, now.month, now.day);
    final api = UiApi()
      ..doses = [
        uiDose()
          ..['name'] = 'Due medicine'
          ..['key'] = 'due'
          ..['scheduled_at'] = midnight.toIso8601String(),
      ];
    final store = UiStore(api);
    await launch(tester, store);
    await tester.tap(find.byKey(const ValueKey('take-next')));
    await tester.pumpAndSettle();
    expect(store.queued.single['key'], 'due');
    expect(store.queued.single['body']['outcome'], 'taken');
    expect(store.queued.single['body']['expected_version'], 0);
    expect(find.text('Due medicine recorded as taken'), findsOneWidget);
    expect(find.text('All done for today'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('Health tab opens the sugar form directly', (tester) async {
    await launch(tester, UiStore(UiApi()));
    await tester.tap(find.text('Health'));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('health-bp')), findsOneWidget);
    await tester.tap(
      find.ancestor(
        of: find.text('Sugar'),
        matching: find.byWidgetPredicate((w) => w is ButtonStyleButton),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byType(ReadingForm), findsOneWidget);
    // The dropdown builds every item for sizing, so check the BP-only drawing
    // is gone instead of counting the "Blood glucose" text.
    expect(find.text('Blood glucose'), findsWidgets);
    expect(find.byType(BpMonitorGuide), findsNothing);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets(
    'profile edits return to the patient view and notify secure-session owner',
    (tester) async {
      final api = UiApi();
      Map<String, dynamic>? saved;
      await launch(
        tester,
        UiStore(api),
        onProfileChanged: (value) async {
          saved = value;
        },
      );
      await tester.tap(find.text('Profile'));
      await tester.pumpAndSettle();
      await uiPress(tester, find.text('Edit profile'));
      await tester.enterText(find.byType(TextFormField).first, 'Amina Updated');
      await tester.tap(find.text('Save changes'));
      await tester.pumpAndSettle();
      expect(api.writes.single.path, '/me');
      expect(saved?['name'], 'Amina Updated');
      expect(find.text('Amina Updated'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
    },
  );

  for (final tab in ['Today', 'History', 'Health', 'Profile']) {
    testWidgets('$tab fits a small phone with larger text', (tester) async {
      tester.view.physicalSize = const Size(320, 740);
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
      await launch(tester, UiStore(UiApi()), scale: 1.8);
      if (tab != 'Today') {
        await tester.tap(find.text(tab));
        await tester.pumpAndSettle();
      }
      await tester.drag(find.byType(Scrollable).first, const Offset(0, -450));
      await tester.pumpAndSettle();
      expect(
        tester.takeException(),
        isNull,
        reason: errors.map((e) => e.toString()).join('\n'),
      );
      await tester.pumpWidget(const SizedBox());
    });
  }

  testWidgets(
    'pending dose cards keep the upload notice and block duplicate editing',
    (tester) async {
      await tester.pumpWidget(
        MaterialApp(
          theme: AppTheme.light,
          home: Scaffold(
            body: ListView(
              padding: const EdgeInsets.all(20),
              children: [
                ConnectedDoseCard(
                  dose: uiDose(status: 'taken', pending: true),
                  onRecord: () {},
                  onConflict: () {},
                ),
              ],
            ),
          ),
        ),
      );
      expect(find.text('Reported taken'), findsOneWidget);
      expect(
        find.text('Saved on this phone—waiting to upload'),
        findsOneWidget,
      );
      expect(find.text('Record dose'), findsNothing);
      expect(find.text('Correct report'), findsNothing);
    },
  );

  testWidgets('future dose cards do not invite an early report', (
    tester,
  ) async {
    final dose = uiDose(status: 'upcoming')
      ..['scheduled_at'] = DateTime.now()
          .add(const Duration(hours: 1))
          .toIso8601String();
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(
          body: ListView(
            children: [
              ConnectedDoseCard(dose: dose, onRecord: () {}, onConflict: () {}),
            ],
          ),
        ),
      ),
    );
    expect(find.text('Upcoming'), findsOneWidget);
    expect(find.text('Record dose'), findsNothing);
  });
}
