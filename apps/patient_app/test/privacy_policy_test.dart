import 'package:carelink_patient/connected/config/app_config.dart';
import 'package:carelink_patient/connected/models/privacy_policy.dart';
import 'package:carelink_patient/connected/screens/privacy_policy_screen.dart';
import 'package:carelink_patient/core/theme/app_theme.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('the policy covers what Google Play checks for health apps', () {
    final all = privacySections
        .expand((section) => [section.$1, ...section.$2])
        .join(' ');
    for (final phrase in [
      'Health Connect',
      'steps, heart rate, blood pressure and blood glucose',
      'not uploaded to CareLink servers',
      'not sold',
      'not used for advertising',
      'Gemini',
      'not a medical device',
      'delete your account',
      '30 days',
      'Restore account',
      'anonymous',
      'never contain your name, email, account ID',
      'Help improve CareLink',
    ]) {
      expect(all, contains(phrase), reason: phrase);
    }
    expect(AppConfig.privacyPolicyUrl, startsWith('https://'));
    expect(privacyRoute, '/privacy');
  });

  testWidgets('the in-app policy shows every section and opens the online copy', (tester) async {
    final opened = <String>[];
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
      const MethodChannel('carelink/links'),
      (call) async {
        opened.add((call.arguments as Map)['url'] as String);
        return true;
      },
    );
    await tester.pumpWidget(
      MaterialApp(theme: AppTheme.light, home: const PrivacyPolicyScreen()),
    );
    await tester.pumpAndSettle();
    expect(find.text('CareLink Privacy Policy'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Health Connect data'), 300);
    expect(find.text('Health Connect data'), findsOneWidget);
    final online = find.byKey(const ValueKey('privacy-online'));
    await tester.scrollUntilVisible(online, 300);
    expect(find.text('View online version'), findsOneWidget);
    expect(find.text(AppConfig.privacyPolicyUrl), findsNothing); // No long link on screen.
    await tester.tap(online);
    await tester.pumpAndSettle();
    expect(opened, [AppConfig.privacyPolicyUrl]);
  });

  testWidgets('opened from Health Connect, the policy has a close button', (tester) async {
    await tester.pumpWidget(const PrivacyPolicyApp());
    await tester.pumpAndSettle();
    expect(find.byTooltip('Close'), findsOneWidget);
  });
}
