import 'package:carelink_patient/connected/data/api_client.dart';
import 'package:carelink_patient/connected/screens/delete_account_screen.dart';
import 'package:carelink_patient/connected/screens/manage_schedules_screen.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class RecordingApi extends ApiClient {
  RecordingApi() : super('https://account.example.test');
  final calls = <({String method, String path, Object? body})>[];
  ApiFailure? failDelete;

  @override
  Future<dynamic> call(String method, String path, [Object? body]) async {
    calls.add((method: method, path: path, body: body));
    if (method == 'DELETE' && failDelete != null) throw failDelete!;
    if (method == 'GET' && path.endsWith('/schedules')) {
      return [
        {
          'id': 'amlodipine',
          'name': 'Amlodipine 5 mg',
          'instructions': '1 tablet after breakfast',
          'times': ['08:00'],
          'start': '2026-12-01',
          'end': null,
          'timezone': 'Asia/Karachi',
          'important': false,
        },
      ];
    }
    return {};
  }
}

Future<RecordingApi> openMedicines(WidgetTester tester, {RecordingApi? api}) async {
  final client = api ?? RecordingApi();
  await tester.pumpWidget(
    MaterialApp(
      theme: AppTheme.light,
      home: ManageSchedulesScreen(api: client, patientId: 'patient-1'),
    ),
  );
  await tester.pumpAndSettle();
  return client;
}

void main() {
  testWidgets('account deletion needs DELETE typed before it can run', (tester) async {
    final api = RecordingApi();
    bool? result;
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Builder(
          builder: (context) => FilledButton(
            onPressed: () async {
              result = await Navigator.push<bool>(
                context,
                MaterialPageRoute(builder: (_) => DeleteAccountScreen(api: api, pendingReports: 2)),
              );
            },
            child: const Text('open'),
          ),
        ),
      ),
    );
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();
    expect(find.textContaining('2 reports have not been uploaded'), findsOneWidget);
    final button = find.byKey(const ValueKey('delete-account'));
    expect(tester.widget<ButtonStyleButton>(button).onPressed, isNull);
    await tester.enterText(find.byKey(const ValueKey('delete-confirm')), 'DELETE');
    await tester.pump();
    await tester.ensureVisible(button);
    await tester.tap(button);
    await tester.pumpAndSettle();
    expect(api.calls.last.path, '/me/delete');
    expect((api.calls.last.body! as Map)['confirm'], 'DELETE');
    expect(result, isTrue);
  });

  testWidgets('the medicine menu stops a medicine from today', (tester) async {
    final api = await openMedicines(tester);
    expect(find.text('Set an end date'), findsNothing); // Now inside the menu.
    expect(find.text('Pakistan time'), findsNothing);
    await tester.tap(find.byKey(const ValueKey('more-amlodipine')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('medicine-stop')));
    await tester.tap(find.byKey(const ValueKey('medicine-stop')));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Stop taking'));
    await tester.pumpAndSettle();
    expect(api.calls.any((c) => c.path == '/schedules/amlodipine/stop'), isTrue);
  });

  testWidgets('deleting a medicine with history offers to stop it instead', (tester) async {
    final api = RecordingApi()
      ..failDelete = ApiFailure(
        'This medicine has dose records. Use Stop taking instead, so your history is kept.',
        409,
      );
    await openMedicines(tester, api: api);
    await tester.tap(find.byKey(const ValueKey('more-amlodipine')));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('medicine-delete')));
    await tester.tap(find.byKey(const ValueKey('medicine-delete')));
    await tester.pumpAndSettle();
    await tester.tap(find.widgetWithText(FilledButton, 'Delete'));
    await tester.pumpAndSettle();
    expect(api.calls.any((c) => c.method == 'DELETE'), isTrue);
    expect(find.text('Amlodipine 5 mg has dose records'), findsOneWidget);
    await tester.tap(find.text('Stop taking'));
    await tester.pumpAndSettle();
    expect(api.calls.any((c) => c.path == '/schedules/amlodipine/stop'), isTrue);
    expect(find.textContaining('stops after today'), findsOneWidget);
  });
}
