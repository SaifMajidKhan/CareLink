import 'package:carelink_patient/connected/data/api_client.dart';
import 'package:carelink_patient/connected/screens/caregiver_home_screen.dart';
import 'package:carelink_patient/connected/screens/manage_schedules_screen.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class AlertsApi extends ApiClient {
  AlertsApi() : super('https://alerts.example.test');
  final writes = <({String path, Object? body})>[];
  bool important = false;
  List<Map<String, dynamic>> alerts = [];

  @override
  Future<dynamic> call(String method, String path, [Object? body]) async {
    if (method == 'POST') {
      writes.add((path: path, body: body));
      if (path.endsWith('/important')) important = (body! as Map)['important'] == true;
      return {};
    }
    if (path == '/connections') return <Map<String, dynamic>>[];
    if (path == '/caregiver/alerts') return alerts;
    if (path.endsWith('/schedules')) {
      return [
        {
          'id': 'insulin',
          'name': 'Insulin',
          'instructions': '10 units',
          'times': ['22:00'],
          'start': '2026-12-01',
          'end': null,
          'timezone': 'Asia/Karachi',
          'important': important,
        },
      ];
    }
    return <Map<String, dynamic>>[];
  }
}

void main() {
  testWidgets('the patient marks a medicine important with the star', (tester) async {
    final api = AlertsApi();
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: ManageSchedulesScreen(api: api, patientId: 'patient-1'),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('important-insulin')));
    await tester.pumpAndSettle();
    expect(api.writes.single.path, '/schedules/insulin/important');
    expect((api.writes.single.body! as Map)['important'], true);
    expect(find.textContaining('caregivers are alerted'), findsWidgets);
  });

  testWidgets('the caregiver sees important doses that need attention', (tester) async {
    final api = AlertsApi()
      ..alerts = [
        {
          'key': 'insulin|2026-12-09|08:00',
          'patient_id': 'CL-ABCDEF0123456789',
          'patient_name': 'Amina',
          'medicine': 'Insulin',
          'scheduled_at': DateTime.now().subtract(const Duration(hours: 2)).toIso8601String(),
          'reason': 'not_confirmed',
          'patient_last_update': DateTime.now().toUtc().subtract(const Duration(hours: 3)).toIso8601String(),
        },
      ];
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: CaregiverHomeScreen(
          api: api,
          user: const {'id': 'carer-1', 'name': 'Bilal', 'role': 'caregiver'},
          onLogout: () async {},
          onRenew: (_) async {},
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Needs attention (1)'), findsOneWidget);
    expect(find.textContaining("Amina's Insulin is not confirmed yet"), findsOneWidget);
    expect(find.textContaining('Last update from their phone'), findsOneWidget);
  });

  testWidgets('no alerts, no attention card', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: CaregiverHomeScreen(
          api: AlertsApi(),
          user: const {'id': 'carer-1', 'name': 'Bilal', 'role': 'caregiver'},
          onLogout: () async {},
          onRenew: (_) async {},
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('caregiver-alerts')), findsNothing);
  });
}
