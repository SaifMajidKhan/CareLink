import 'package:carelink_patient/connected/data/api_client.dart';
import 'package:carelink_patient/connected/screens/caregiver_patient_screen.dart';
import 'package:carelink_patient/connected/screens/dashboard.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'fake_connected_store.dart';

class NotesApi extends ApiClient {
  NotesApi() : super('https://notes.example.test');
  final notes = <Map<String, dynamic>>[];
  @override
  Future<dynamic> call(String method, String path, [Object? body]) async {
    if (path.contains('/doses?')) return <Map<String, dynamic>>[];
    if (path == '/connections/link-1/notes') {
      if (method == 'POST') {
        notes.insert(0, {'text': (body! as Map)['text'], 'received_at': '2026-12-09T10:00:00Z'});
        return notes.first;
      }
      return notes;
    }
    throw ApiFailure('Not available', 404);
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(installNotificationFake);

  testWidgets('a care request shows on Today and is remembered once', (tester) async {
    final api = UiApi()
      ..connections = [
        {'id': 'c1', 'patient': 'patient-ui', 'state': 'pending', 'caregiver_name': 'Saifullah'},
      ];
    final store = UiStore(api);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Dashboard(store: store, user: const {'name': 'Amina'}, onLogout: () async {}, onRenew: (_) async {}),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Saifullah wants to see your updates'), findsOneWidget);
    expect(store.memory['notified_requests'], ['c1']);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('a caregiver can write a note to the patient', (tester) async {
    final api = NotesApi();
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: CaregiverPatientScreen(api: api, patientId: 'CL-0123456789ABCDEF', name: 'Amina Khan', connectionId: 'link-1'),
      ),
    );
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.byKey(const ValueKey('caregiver-note-field')),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.enterText(find.byKey(const ValueKey('caregiver-note-field')), 'Please check your BP after lunch');
    await tester.tap(find.byKey(const ValueKey('caregiver-note-send')));
    await tester.pumpAndSettle();
    expect(api.notes.single['text'], 'Please check your BP after lunch');
    expect(find.text('Please check your BP after lunch'), findsOneWidget);
  });
}
