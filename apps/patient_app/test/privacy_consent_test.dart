import 'package:carelink_patient/connected/data/api_client.dart';
import 'package:carelink_patient/connected/data/privacy_consent.dart';
import 'package:carelink_patient/connected/screens/delete_account_screen.dart';
import 'package:carelink_patient/connected/screens/privacy_consent_screen.dart';
import 'package:carelink_patient/connected/views/profile_view.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

/// A server that remembers privacy choices like the real one.
class ConsentApi extends ApiClient {
  ConsentApi({this.researchSet = false, this.research = false}) : super('https://consent.example.test');
  bool researchSet, research, terms = false;
  final posts = <Map<String, dynamic>>[];

  @override
  Future<dynamic> call(String method, String path, [Object? body]) async {
    if (path == '/me/consents' && method == 'POST') {
      final data = Map<String, dynamic>.from(body! as Map);
      posts.add(data);
      if (data['kind'] == 'terms') terms = true;
      if (data['kind'] == 'research') {
        researchSet = true;
        research = data['granted'] == true;
      }
    }
    if (path == '/me/consents') {
      return {'needs_terms': !terms, 'research': research, 'research_set': researchSet};
    }
    if (path == '/me/delete-summary') {
      return {'role': 'patient', 'connections': 1, 'medicines': 2, 'reports': 5, 'readings': 1, 'notes_written': 0};
    }
    if (path == '/me/delete') {
      posts.add(Map<String, dynamic>.from(body! as Map));
      return {'deleted': true, 'delete_on': '2027-01-12', 'grace_days': 30};
    }
    return {};
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUp(() => FlutterSecureStorage.setMockInitialValues({}));

  testWidgets('the privacy screen agrees with the research switch the person chose', (tester) async {
    bool? agreed;
    await tester.pumpWidget(
      MaterialApp(theme: AppTheme.light, home: PrivacyConsentScreen(onAgree: (v) => agreed = v)),
    );
    await tester.pumpAndSettle();
    expect(find.text('Your privacy'), findsOneWidget);
    // The switch is visible and on by default; turning it off is respected.
    final research = find.byKey(const ValueKey('privacy-research'));
    expect(tester.widget<SwitchListTile>(research).value, isTrue);
    await tester.ensureVisible(research);
    await tester.tap(research);
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('privacy-agree')));
    expect(agreed, isFalse);
  });

  testWidgets('declining explains why CareLink needs agreement', (tester) async {
    await tester.pumpWidget(
      MaterialApp(theme: AppTheme.light, home: PrivacyConsentScreen(onAgree: (_) {})),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('privacy-decline')));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('privacy-decline-dialog')), findsOneWidget);
    await tester.tap(find.text('Go back'));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('privacy-consent')), findsOneWidget);
  });

  testWidgets('the privacy screen fits a small phone with large text', (tester) async {
    tester.view.physicalSize = const Size(320, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        builder: (context, page) => MediaQuery(
          data: MediaQuery.of(context).copyWith(textScaler: const TextScaler.linear(1.6)),
          child: page!,
        ),
        home: PrivacyConsentScreen(onAgree: (_) {}),
      ),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    expect(find.byKey(const ValueKey('privacy-agree')), findsOneWidget);
  });

  test('after sign-in the agreement is recorded on the account once', () async {
    await PrivacyConsent.save(research: true);
    final api = ConsentApi();
    await PrivacyConsent.sync(api, 'patient-1');
    expect(api.posts.map((p) => p['kind']), ['terms', 'research']);
    expect(api.posts.last['granted'], isTrue);
    await PrivacyConsent.sync(api, 'patient-1');
    expect(api.posts, hasLength(2));
  });

  test('a choice already saved on the account wins over the new phone', () async {
    await PrivacyConsent.save(research: true);
    final api = ConsentApi(researchSet: true, research: false)..terms = true;
    await PrivacyConsent.sync(api, 'patient-2');
    expect(api.posts, isEmpty);
    expect((await PrivacyConsent.read())?.research, isFalse);
  });

  testWidgets('Profile has a switch for Help improve CareLink', (tester) async {
    final changes = <bool>[];
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Scaffold(
          body: ProfileView(
            user: const {'id': 'p', 'name': 'Ayesha'},
            onEdit: () {},
            onIdentity: () {},
            onCare: () {},
            onManage: () {},
            onReports: () {},
            onReminders: () {},
            onHealthConnect: () {},
            onPrivacy: () {},
            onSignOut: () {},
            onDelete: () {},
            research: true,
            onResearch: changes.add,
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();
    final row = find.byKey(const ValueKey('settings-research'));
    await tester.ensureVisible(row);
    expect(tester.widget<Switch>(find.descendant(of: row, matching: find.byType(Switch))).value, isTrue);
    await tester.tap(row);
    expect(changes, [false]);
  });

  testWidgets('deleting explains the 30 days and sends the anonymous-copy choice', (tester) async {
    final api = ConsentApi(researchSet: true, research: true);
    bool? result;
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light,
        home: Builder(
          builder: (context) => FilledButton(
            onPressed: () async => result = await Navigator.push<bool>(
              context,
              MaterialPageRoute(builder: (_) => DeleteAccountScreen(api: api)),
            ),
            child: const Text('open'),
          ),
        ),
      ),
    );
    await tester.tap(find.text('open'));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('delete-grace')), findsOneWidget);
    expect(find.textContaining('30 days to change your mind'), findsOneWidget);
    final keep = find.byKey(const ValueKey('delete-keep-anonymous'));
    await tester.ensureVisible(keep);
    expect(tester.widget<CheckboxListTile>(keep).value, isTrue);
    await tester.tap(keep);
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.byKey(const ValueKey('delete-confirm')));
    await tester.enterText(find.byKey(const ValueKey('delete-confirm')), 'DELETE');
    await tester.pump();
    final button = find.byKey(const ValueKey('delete-account'));
    await tester.ensureVisible(button);
    await tester.tap(button);
    await tester.pumpAndSettle();
    expect(api.posts.last, {'confirm': 'DELETE', 'keep_anonymous': false});
    expect(find.byKey(const ValueKey('account-deactivated')), findsOneWidget);
    expect(find.textContaining('12 Jan 2027'), findsOneWidget);
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    expect(result, isTrue);
  });
}
