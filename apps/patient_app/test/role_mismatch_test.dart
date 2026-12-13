import 'package:carelink_patient/connected/auth/account_role.dart';
import 'package:carelink_patient/connected/config/app_config.dart';
import 'package:carelink_patient/connected/data/api_client.dart';
import 'package:carelink_patient/connected/screens/sign_in_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

/// Signs in to a caregiver account whatever role was chosen.
class CaregiverAccountApi extends ApiClient {
  CaregiverAccountApi() : super(AppConfig.apiBase);
  var logouts = 0;

  @override
  Future<dynamic> call(String method, String path, [Object? body]) async {
    if (path == '/auth/providers') {
      return {
        'google': {'available': false},
        'facebook': {'available': false},
      };
    }
    if (path == '/auth/logout') {
      logouts++;
      return {'signed_out': true};
    }
    return {
      'token': 'caregiver-token',
      'user': {'id': 'CL-CARE', 'name': 'Saifullah', 'role': 'caregiver'},
    };
  }
}

Future<void> signIn(WidgetTester tester) async {
  await tester.enterText(find.byKey(const ValueKey('auth-email')), 'carer@example.test');
  await tester.enterText(find.byKey(const ValueKey('auth-password')), 'A-valid-password-123');
  final button = find.widgetWithText(FilledButton, 'Sign in');
  await tester.ensureVisible(button);
  await tester.pumpAndSettle();
  await tester.tap(button);
  await tester.pumpAndSettle();
}

void main() {
  Widget screen(CaregiverAccountApi api, void Function() signedIn) => MaterialApp(
    home: SignInScreen(
      registrationRole: AccountRole.patient,
      roleChosen: true,
      api: api,
      onSignedIn: (_, _) async => signedIn(),
    ),
  );

  testWidgets('signing in to a caregiver account after choosing patient asks first', (tester) async {
    final api = CaregiverAccountApi();
    var signedIn = 0;
    await tester.pumpWidget(screen(api, () => signedIn++));
    await tester.pumpAndSettle();
    await signIn(tester);
    expect(find.text('This is a caregiver account'), findsOneWidget);
    expect(signedIn, 0);
    await tester.tap(find.byKey(const ValueKey('role-mismatch-continue')));
    await tester.pumpAndSettle();
    expect(signedIn, 1);
    expect(api.logouts, 0);
  });

  testWidgets('choosing another account signs that session out again', (tester) async {
    final api = CaregiverAccountApi();
    var signedIn = 0;
    await tester.pumpWidget(screen(api, () => signedIn++));
    await tester.pumpAndSettle();
    await signIn(tester);
    await tester.tap(find.byKey(const ValueKey('role-mismatch-back')));
    await tester.pumpAndSettle();
    expect(signedIn, 0);
    expect(api.logouts, 1);
    expect(find.textContaining('belongs to a caregiver account'), findsOneWidget);
  });
}
