import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../core/theme/app_theme.dart';
import '../config/app_config.dart';
import '../data/links.dart';
import '../models/privacy_policy.dart';
import '../widgets/care_card.dart';

/// The privacy policy inside the app.
///
/// Also opened directly by Health Connect ("Why does CareLink need this?"),
/// in which case [standalone] is true and closing returns to Health Connect.
class PrivacyPolicyScreen extends StatelessWidget {
  const PrivacyPolicyScreen({super.key, this.standalone = false});
  final bool standalone;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Privacy policy'),
        leading: standalone
            ? IconButton(
                tooltip: 'Close',
                onPressed: SystemNavigator.pop,
                icon: const Icon(Icons.close_rounded),
              )
            : null,
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
        children: [
          Text('CareLink Privacy Policy', style: text.headlineSmall),
          Text('Effective $privacyEffectiveDate', style: text.bodySmall),
          const SizedBox(height: 12),
          for (final (heading, paragraphs) in privacySections)
            Padding(
              padding: const EdgeInsets.only(bottom: 10),
              child: CareCard(
                key: ValueKey('privacy-$heading'),
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(heading, style: text.titleMedium?.copyWith(color: AppTheme.tealDark)),
                    for (final paragraph in paragraphs) ...[
                      const SizedBox(height: 8),
                      Text(paragraph, style: text.bodyMedium),
                    ],
                  ],
                ),
              ),
            ),
          Center(
            child: TextButton.icon(
              key: const ValueKey('privacy-online'),
              onPressed: () => _openOnline(context),
              icon: const Icon(Icons.open_in_new_rounded, size: 18),
              label: const Text('View online version'),
            ),
          ),
        ],
      ),
    );
  }
}

/// Opens the public copy in the browser; if that fails, copies the link.
Future<void> _openOnline(BuildContext context) async {
  final messenger = ScaffoldMessenger.of(context);
  if (await openLink(AppConfig.privacyPolicyUrl)) return;
  await Clipboard.setData(const ClipboardData(text: AppConfig.privacyPolicyUrl));
  messenger.showSnackBar(
    const SnackBar(content: Text('Could not open the browser. Link copied.')),
  );
}

/// A minimal app that shows only the policy, used when Health Connect opens
/// CareLink to explain its health-data permissions.
class PrivacyPolicyApp extends StatelessWidget {
  const PrivacyPolicyApp({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'CareLink privacy policy',
    debugShowCheckedModeBanner: false,
    theme: AppTheme.light,
    home: const PrivacyPolicyScreen(standalone: true),
  );
}
