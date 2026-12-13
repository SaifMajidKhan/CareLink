import 'package:carelink_patient/connected/auth/account_role.dart';
import 'package:carelink_patient/connected/connected_app.dart';
import 'package:carelink_patient/connected/config/app_config.dart';
import 'package:carelink_patient/connected/data/api_client.dart';
import 'package:carelink_patient/connected/screens/caregiver_home_screen.dart';
import 'package:carelink_patient/connected/data/privacy_consent.dart';
import 'package:carelink_patient/connected/screens/intro_screen.dart';
import 'package:carelink_patient/connected/screens/privacy_consent_screen.dart';
import 'package:carelink_patient/connected/screens/welcome_screen.dart';
import 'package:carelink_patient/connected/screens/sign_in_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

/// Secure-storage entry for someone who already agreed to the current policy.
const agreed = {'carelink_privacy_choice': '{"version":"$privacyPolicyVersion","research":true}'};

class AuthApi extends ApiClient {
  AuthApi() : super(AppConfig.apiBase);
  final registrations = <Map<String, dynamic>>[];
  ApiFailure? registrationFailure;
  var role = 'patient';
  var providerChecks = 0;

  @override
  Future<dynamic> call(String method, String path, [Object? body]) async {
    if (path == '/auth/providers') {
      providerChecks++;
      return {
        'google': {'available': false},
        'facebook': {'available': false},
      };
    }
    if (path == '/auth/register') {
      registrations.add(Map<String, dynamic>.from(body! as Map));
      if (registrationFailure != null) throw registrationFailure!;
      role = registrations.last['role'] as String;
    }
    return {
      'token': 'test-token',
      'user': {'id': 'test-user', 'name': 'Member', 'role': role},
    };
  }
}

Future<void> press(WidgetTester tester, Finder finder) async {
  await tester.scrollUntilVisible(
    finder,
    250,
    scrollable: find.byType(Scrollable).first,
  );
  await Scrollable.ensureVisible(tester.element(finder), alignment: 0.5);
  await tester.pumpAndSettle();
  await tester.tap(finder);
  await tester.pumpAndSettle();
}

Future<void> fillRegistration(WidgetTester tester) async {
  await tester.enterText(find.byKey(const ValueKey('auth-name')), '  Member  ');
  await tester.enterText(
    find.byKey(const ValueKey('auth-email')),
    'MEMBER@EXAMPLE.TEST',
  );
  await tester.enterText(
    find.byKey(const ValueKey('auth-password')),
    'A-valid-password-123',
  );
  await tester.scrollUntilVisible(
    find.byKey(const ValueKey('auth-confirmation')),
    250,
    scrollable: find.byType(Scrollable).first,
  );
  await tester.enterText(
    find.byKey(const ValueKey('auth-confirmation')),
    'A-valid-password-123',
  );
}

void main() {
  testWidgets('the first open plays the intro, asks about privacy, then who is using CareLink', (
    tester,
  ) async {
    FlutterSecureStorage.setMockInitialValues({});
    await tester.pumpWidget(const ConnectedCareLinkApp());
    await tester.pumpAndSettle();
    expect(find.byType(IntroScreen), findsOneWidget);
    expect(find.text('Scan your prescription'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('intro-skip')));
    await tester.pumpAndSettle();
    // The privacy screen comes before anything else, with research on by default.
    expect(find.byType(PrivacyConsentScreen), findsOneWidget);
    expect(find.byType(WelcomeScreen), findsNothing);
    await tester.tap(find.byKey(const ValueKey('privacy-agree')));
    await tester.pumpAndSettle();
    final choice = await PrivacyConsent.read();
    expect(choice?.current, isTrue);
    expect(choice?.research, isTrue);
    expect(find.byType(WelcomeScreen), findsOneWidget);
    expect(find.text('Who is using CareLink?'), findsOneWidget);
    expect(find.byType(TextFormField), findsNothing);
    expect(find.textContaining('FYP demonstration'), findsNothing);
    expect(await const FlutterSecureStorage().read(key: 'carelink_intro_seen'), '1');
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('after the intro has been seen the app opens on the role choice', (
    tester,
  ) async {
    FlutterSecureStorage.setMockInitialValues({'carelink_intro_seen': '1', ...agreed});
    await tester.pumpWidget(const ConnectedCareLinkApp());
    await tester.pumpAndSettle();
    expect(find.byType(IntroScreen), findsNothing);
    expect(find.byType(WelcomeScreen), findsOneWidget);
    // It can be watched again.
    await press(tester, find.text('Watch the intro again'));
    expect(find.byType(IntroScreen), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
    FlutterSecureStorage.setMockInitialValues({});
  });

  testWidgets('the intro walks through three slides to Get started', (tester) async {
    var done = 0;
    await tester.pumpWidget(MaterialApp(home: IntroScreen(onDone: () => done++)));
    await tester.pumpAndSettle();
    expect(find.text('1 of 3'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('intro-next')));
    await tester.pumpAndSettle();
    expect(find.text('Never miss a dose'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('intro-next')));
    await tester.pumpAndSettle();
    expect(find.text('Your family stays in the loop'), findsOneWidget);
    expect(find.text('Get started'), findsOneWidget);
    await tester.tap(find.byKey(const ValueKey('intro-next')));
    await tester.pumpAndSettle();
    expect(done, 1);
  });

  testWidgets('a saved caregiver session opens the caregiver home', (
    tester,
  ) async {
    FlutterSecureStorage.setMockInitialValues({
      ...agreed,
      'carelink_session': '{"token":"test-token","server":"http://invalid.example.test","user":{"id":"test-caregiver","name":"Member","role":"caregiver"}}',
    });
    await tester.pumpWidget(const ConnectedCareLinkApp());
    await tester.pumpAndSettle();
    expect(find.byType(CaregiverHomeScreen), findsOneWidget);
    expect(find.text('Add a patient'), findsOneWidget);
    expect(find.text('Today'), findsNothing);
    await tester.pumpWidget(const SizedBox());
    FlutterSecureStorage.setMockInitialValues({});
  });

  for (final (key, role, label) in [
    ('role-patient', AccountRole.patient, 'Continue as patient'),
    ('role-caregiver', AccountRole.caregiver, 'Continue as caregiver'),
  ]) {
    testWidgets('choosing ${role.name} continues to sign-up for that role', (tester) async {
      AccountRole? chosen;
      await tester.pumpWidget(
        MaterialApp(
          home: WelcomeScreen(
            onContinue: (value) => chosen = value,
            onSignIn: () {},
            onWatchIntro: () {},
          ),
        ),
      );
      final button = find.byKey(const ValueKey('role-continue'));
      expect(tester.widget<FilledButton>(button).onPressed, isNull);
      await tester.tap(find.byKey(ValueKey(key)));
      await tester.pumpAndSettle();
      expect(find.text(label), findsOneWidget);
      await press(tester, button);
      expect(chosen, role);
    });
  }

  testWidgets('the role choice and intro fit a small phone with large text', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(320, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    Widget scaled(Widget child) => MaterialApp(
      builder: (context, page) => MediaQuery(
        data: MediaQuery.of(context).copyWith(textScaler: const TextScaler.linear(1.6)),
        child: page!,
      ),
      home: child,
    );
    await tester.pumpWidget(scaled(WelcomeScreen(onContinue: (_) {}, onSignIn: () {}, onWatchIntro: () {})));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(scaled(IntroScreen(onDone: () {})));
    await tester.pumpAndSettle();
    for (var i = 0; i < 2; i++) {
      await tester.tap(find.byKey(const ValueKey('intro-next')));
      await tester.pumpAndSettle();
    }
    expect(tester.takeException(), isNull);
  });

  testWidgets('sign-up shows the chosen role with a way to change it', (tester) async {
    var changed = 0;
    await tester.pumpWidget(
      MaterialApp(
        home: SignInScreen(
          initialRegister: true,
          registrationRole: AccountRole.caregiver,
          api: AuthApi(),
          onChangeRole: () => changed++,
          onSignedIn: (_, _) async {},
        ),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.text('I look after someone'), findsOneWidget);
    await tester.tap(find.text('Change'));
    expect(changed, 1);
  });

  testWidgets(
    'invalid registration explains fields before contacting the API',
    (tester) async {
      final api = AuthApi();
      await tester.pumpWidget(
        MaterialApp(
          home: SignInScreen(
            initialRegister: true,
            api: api,
            onSignedIn: (_, _) async {},
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.enterText(
        find.byKey(const ValueKey('auth-email')),
        'invalid',
      );
      await tester.enterText(
        find.byKey(const ValueKey('auth-password')),
        'short',
      );
      await press(tester, find.widgetWithText(FilledButton, 'Create account'));
      expect(api.registrations, isEmpty);
      expect(find.text('Enter a valid email address.'), findsOneWidget);
      expect(find.text('Use at least 10 characters.'), findsWidgets);
      expect(find.text('Passwords do not match.'), findsOneWidget);
    },
  );

  testWidgets('valid registration uses the hosted API and normalized details', (
    tester,
  ) async {
    final api = AuthApi();
    String? signedInto;
    await tester.pumpWidget(
      MaterialApp(
        home: SignInScreen(
          initialRegister: true,
          api: api,
          onSignedIn: (server, _) async {
            signedInto = server;
          },
        ),
      ),
    );
    await tester.pumpAndSettle();
    await fillRegistration(tester);
    await press(tester, find.widgetWithText(FilledButton, 'Create account'));
    expect(api.registrations.single, {
      'name': 'Member',
      'email': 'member@example.test',
      'password': 'A-valid-password-123',
      'role': 'patient',
    });
    expect(signedInto, 'https://carelink-api-us.onrender.com');
    expect(find.text('Server connection'), findsNothing);
    expect(find.textContaining('fictional'), findsNothing);
  });

  testWidgets('backend field errors are shown beside the affected input', (
    tester,
  ) async {
    final api = AuthApi()
      ..registrationFailure = ApiFailure('Email needs checking', 422, {
        'email': 'Please check this email address.',
      });
    await tester.pumpWidget(
      MaterialApp(
        home: SignInScreen(
          initialRegister: true,
          api: api,
          onSignedIn: (_, _) async {},
        ),
      ),
    );
    await tester.pumpAndSettle();
    await fillRegistration(tester);
    await press(tester, find.widgetWithText(FilledButton, 'Create account'));
    await tester.scrollUntilVisible(
      find.byKey(const ValueKey('auth-email')),
      -250,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.text('Please check this email address.'), findsOneWidget);
    expect(find.textContaining('(422)'), findsNothing);
  });

  testWidgets('caregiver registration uses the caregiver role and email', (
    tester,
  ) async {
    final api = AuthApi();
    String? signedInRole;
    await tester.pumpWidget(
      MaterialApp(
        home: SignInScreen(
          initialRegister: true,
          registrationRole: AccountRole.caregiver,
          api: api,
          onSignedIn: (_, result) async {
            signedInRole = result['user']['role'] as String;
          },
        ),
      ),
    );
    await tester.pumpAndSettle();
    await fillRegistration(tester);
    await press(tester, find.widgetWithText(FilledButton, 'Create account'));
    expect(api.registrations.single['role'], 'caregiver');
    expect(signedInRole, 'caregiver');
    expect(api.providerChecks, 0);
  });

  testWidgets('social buttons do not claim unconfigured providers are ready', (
    tester,
  ) async {
    await tester.pumpWidget(
      MaterialApp(
        home: SignInScreen(api: AuthApi(), onSignedIn: (_, _) async {}),
      ),
    );
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.text('Continue with Facebook'),
      250,
      scrollable: find.byType(Scrollable).first,
    );
    for (final provider in ['Google', 'Facebook']) {
      expect(
        tester
            .widget<OutlinedButton>(
              find.widgetWithText(OutlinedButton, 'Continue with $provider'),
            )
            .onPressed,
        isNull,
      );
    }
  });
}
