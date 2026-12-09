import 'package:carelink_patient/connected/data/account_store.dart';
import 'package:carelink_patient/connected/models/prescription_draft.dart';
import 'package:carelink_patient/connected/screens/prescription_review_screen.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_connected_store.dart';

Map<String, dynamic> draftJson({
  String id = 'draft-1',
  String name = 'Amlodipine',
  String match = 'matched',
  List<String> times = const ['08:00'],
  int? days,
  List<String> notes = const [],
}) => {
  'id': id,
  'read_name': name,
  'name': name,
  'match': match,
  'suggestions': match == 'matched' ? <String>[] : ['Amlodipine', 'Atenolol'],
  'strength': '5 mg',
  'frequency_text': '1+0+0',
  'times': times,
  'as_needed': false,
  'duration_text': days == null ? '' : 'x $days days',
  'duration_days': days,
  'instructions': 'after breakfast',
  'line_text': 'Tab. $name 5mg 1+0+0',
  'confidence': 0.9,
  'notes': notes,
};

Future<int?> openReview(WidgetTester tester, UiApi api, List<Map<String, dynamic>> items) async {
  int? popped;
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      home: Builder(
        builder: (context) => Scaffold(
          body: Center(
            child: FilledButton(
              onPressed: () async {
                popped = await Navigator.push<int>(
                  context,
                  MaterialPageRoute(
                    builder: (_) => PrescriptionReviewScreen(
                      api: api,
                      result: {'items': items, 'warnings': <String>[], 'notice': 'Check every medicine.'},
                    ),
                  ),
                );
              },
              child: const Text('open'),
            ),
          ),
        ),
      ),
    ),
  );
  await tester.tap(find.text('open'));
  await tester.pumpAndSettle();
  return popped;
}

void main() {
  test('a confirmed draft becomes a schedule with an end date from the duration', () {
    final draft = PrescriptionDraft.fromJson(draftJson(days: 5));
    final body = draft.toSchedule(
      start: DateTime(2026, 12, 8),
      timezone: 'Asia/Karachi',
      dayKey: dayKey,
    );
    expect(body['name'], 'Amlodipine');
    expect(body['instructions'], '5 mg · after breakfast · (1+0+0)');
    expect(body['times'], ['08:00']);
    expect(body['start'], '2026-12-08');
    expect(body['end'], '2026-12-12');
  });

  test('drafts without a name or time cannot be confirmed', () {
    final noTime = PrescriptionDraft.fromJson(draftJson(times: const []));
    expect(noTime.problem, 'Add at least one daily time.');
    final noName = PrescriptionDraft.fromJson(draftJson(name: ''));
    expect(noName.problem, 'Enter the medicine name.');
  });

  testWidgets('nothing is added until each medicine is confirmed', (tester) async {
    final api = UiApi();
    await openReview(tester, api, [
      draftJson(),
      draftJson(id: 'draft-2', name: 'Metfomin', match: 'check', notes: ['The handwriting was not clear.']),
    ]);

    expect(find.text('2 medicines found'), findsOneWidget);
    expect(find.text('1 needs a closer look.'), findsOneWidget);
    final save = tester.widget<ButtonStyleButton>(
      find.ancestor(
        of: find.text('Confirm medicines to add them'),
        matching: find.byWidgetPredicate((w) => w is ButtonStyleButton),
      ),
    );
    expect(save.onPressed, isNull);

    await tester.ensureVisible(find.byKey(const ValueKey('draft-1-confirm')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('draft-1-confirm')));
    await tester.pumpAndSettle();
    expect(find.text('Add 1 medicine'), findsOneWidget);
    expect(api.writes, isEmpty);
  });

  testWidgets('confirmed medicines are added and the screen reports how many', (tester) async {
    final api = UiApi();
    int? result;
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Builder(
          builder: (context) => Scaffold(
            body: FilledButton(
              onPressed: () async {
                result = await Navigator.push<int>(
                  context,
                  MaterialPageRoute(
                    builder: (_) => PrescriptionReviewScreen(
                      api: api,
                      result: {'items': [draftJson(), draftJson(id: 'draft-2', name: 'Losartan')]},
                    ),
                  ),
                );
              },
              child: const Text('open'),
            ),
          ),
        ),
      ),
    );
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.byKey(const ValueKey('draft-1-confirm')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('draft-1-confirm')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Add 1 medicine'));
    await tester.pumpAndSettle();

    expect(api.writes, hasLength(1));
    expect(api.writes.single.path, '/schedules');
    expect(api.writes.single.body['name'], 'Amlodipine');
    expect(result, 1);
  });

  testWidgets('choosing a suggestion fills the name', (tester) async {
    final api = UiApi();
    await openReview(tester, api, [draftJson(name: 'Amlodipin', match: 'check')]);
    await tester.ensureVisible(find.widgetWithText(ActionChip, 'Amlodipine'));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(ActionChip, 'Amlodipine'));
    await tester.pumpAndSettle();
    final field = tester.widget<TextField>(find.byKey(const ValueKey('draft-1-name')));
    expect(field.controller!.text, 'Amlodipine');
  });

  testWidgets('a medicine outside the drug list gets an amber check badge', (tester) async {
    final api = UiApi();
    await openReview(tester, api, [
      draftJson(name: 'Anacardium 200 with a long handwritten name', match: 'unknown'),
    ]);
    // A long name and the longer badge must share the row without overflowing.
    expect(find.text('Not in drug list – please check'), findsOneWidget);
    expect(find.text('Not recognised'), findsNothing);
    expect(tester.takeException(), isNull);
  });

  testWidgets('nine medicines stay short: only one is open at a time', (tester) async {
    final api = UiApi();
    await openReview(tester, api, [
      for (var i = 1; i <= 9; i++)
        draftJson(id: 'draft-$i', name: 'Medicine $i', match: 'matched'),
    ]);
    // Only the first medicine shows its edit fields.
    expect(find.byType(TextField), findsNWidgets(3));
    expect(find.byKey(const ValueKey('draft-1-name')), findsOneWidget);
    expect(find.byKey(const ValueKey('draft-2-name')), findsNothing);
    // Ticking it closes it and opens the next one.
    await tester.tap(find.byKey(const ValueKey('draft-1-confirm')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('draft-1-name')), findsNothing);
    expect(find.byKey(const ValueKey('draft-2-name')), findsOneWidget);
    expect(find.text('Add 1 medicine'), findsOneWidget);
  });

  testWidgets('clinic injections are listed apart and not added unless ticked', (tester) async {
    final api = UiApi();
    await openReview(tester, api, [
      {
        ...draftJson(id: 'draft-1', name: 'Bestrix', match: 'unknown', times: const []),
        'injection': true,
        'clinic': true,
        'notes': ['Injection: usually given at a hospital or clinic.'],
      },
      draftJson(id: 'draft-2', name: 'Amlodipine'),
    ]);
    // The regular medicine comes first and is the one opened.
    expect(find.byKey(const ValueKey('draft-2-name')), findsOneWidget);
    // Scroll to the injection card itself; the heading sits just above it.
    await tester.scrollUntilVisible(
      find.textContaining('2. Bestrix'),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.text('Injections and one-time doses'), findsOneWidget);
    expect(find.textContaining('2. Bestrix'), findsOneWidget);
    expect(find.text('Confirm medicines to add them'), findsOneWidget);
  });
}
