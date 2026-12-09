import 'package:carelink_patient/connected/auth/social_sign_in.dart';
import 'package:carelink_patient/connected/data/api_client.dart';
import 'package:carelink_patient/connected/screens/sign_in_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

class GoogleReadyApi extends ApiClient {
  GoogleReadyApi() : super('https://auth.example.test');
  @override
  Future<dynamic> call(String method, String path, [Object? body]) async {
    if (path == '/auth/providers') {
      return {
        'google': {'available': true},
        'facebook': {'available': true},
      };
    }
    throw ApiFailure('Not used', 404);
  }
}

class ReadySocial extends SocialSignIn {
  ReadySocial(super.api);
  @override
  Future<Map<String, bool>> providers() async => {'google': true, 'facebook': true};
}

void main() {
  testWidgets('patient sign-up folds the email form away until asked', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: SignInScreen(initialRegister: true, api: GoogleReadyApi(), social: ReadySocial(GoogleReadyApi()), onSignedIn: (_, _) async {}),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('Continue with Google'), findsOneWidget);
    expect(find.byKey(const ValueKey('auth-name')), findsNothing);
    expect(find.widgetWithText(FilledButton, 'Create account'), findsNothing);

    await tester.tap(find.byKey(const ValueKey('auth-use-email')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('auth-name')), findsOneWidget);
    expect(find.text('Continue with Google'), findsNothing);
    expect(find.byKey(const ValueKey('auth-use-social')), findsOneWidget);
  });

  testWidgets('password rules turn green as they are met', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: SignInScreen(initialRegister: true, api: GoogleReadyApi(), social: ReadySocial(GoogleReadyApi()), onSignedIn: (_, _) async {}),
      ),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('auth-use-email')));
    await tester.pumpAndSettle();
    expect(find.bySemanticsLabel(RegExp('capital letter.*not yet')), findsOneWidget);
    await tester.enterText(find.byKey(const ValueKey('auth-password')), 'A-valid-password-123');
    await tester.pumpAndSettle();
    expect(find.bySemanticsLabel(RegExp('not yet')), findsNothing);
    expect(find.bySemanticsLabel(RegExp('capital letter.*done')), findsOneWidget);
  });
}
