import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../core/theme/app_theme.dart';
import 'privacy_policy_screen.dart';

/// First-launch privacy screen: Agree or Decline, plus a separate, visible
/// switch for helping to improve CareLink with anonymous records.
///
/// The switch starts on and can be turned off here or later in
/// Profile → Settings. Agreeing to the policy is needed to use the app;
/// the research switch is not, and never blocks anything.
class PrivacyConsentScreen extends StatefulWidget {
  const PrivacyConsentScreen({super.key, required this.onAgree, this.onDecline});

  /// Called with the research choice when the person agrees.
  final ValueChanged<bool> onAgree;

  /// Defaults to closing the app after explaining why.
  final VoidCallback? onDecline;

  @override
  State<PrivacyConsentScreen> createState() => _PrivacyConsentScreenState();
}

class _PrivacyConsentScreenState extends State<PrivacyConsentScreen> {
  bool _research = true;

  static const _points = <(IconData, String)>[
    (Icons.lock_outline_rounded, 'Your medicines, doses and readings are stored securely and are used to run the app.'),
    (Icons.group_outlined, 'Only the caregivers you approve can see them. You can remove a caregiver at any time.'),
    (Icons.block_rounded, 'We never sell your information and never show advertising.'),
    (Icons.delete_outline_rounded, 'You can delete your account in the app. You have 30 days to change your mind.'),
  ];

  Future<void> _decline() async {
    if (widget.onDecline != null) {
      widget.onDecline!();
      return;
    }
    final close = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        key: const ValueKey('privacy-decline-dialog'),
        title: const Text('CareLink needs your agreement'),
        content: const Text(
          'Without it, CareLink cannot save your medicines and readings. '
          'You can come back and agree at any time.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(c, true), child: const Text('Close app')),
          FilledButton(onPressed: () => Navigator.pop(c, false), child: const Text('Go back')),
        ],
      ),
    );
    if (close == true) await SystemNavigator.pop();
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      key: const ValueKey('privacy-consent'),
      backgroundColor: AppTheme.background,
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: Column(
              children: [
                Expanded(
                  child: ListView(
                    padding: const EdgeInsets.fromLTRB(20, 20, 20, 12),
                    children: [
                      Container(
                        width: 52,
                        height: 52,
                        decoration: BoxDecoration(color: AppTheme.tealDark, borderRadius: BorderRadius.circular(16)),
                        child: const Icon(Icons.verified_user_outlined, color: Colors.white, size: 28),
                      ),
                      const SizedBox(height: 16),
                      Semantics(
                        header: true,
                        child: Text('Your privacy', style: text.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        'Before you start, here is how CareLink looks after your information.',
                        style: text.bodyLarge?.copyWith(color: AppTheme.muted),
                      ),
                      const SizedBox(height: 18),
                      for (final (icon, line) in _points)
                        Padding(
                          padding: const EdgeInsets.only(bottom: 12),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Container(
                                width: 34,
                                height: 34,
                                decoration: BoxDecoration(
                                  color: const Color(0xFFE3F1EF),
                                  borderRadius: BorderRadius.circular(10),
                                ),
                                child: Icon(icon, size: 19, color: AppTheme.tealDark),
                              ),
                              const SizedBox(width: 12),
                              Expanded(child: Text(line, style: text.bodyMedium)),
                            ],
                          ),
                        ),
                      Align(
                        alignment: Alignment.centerLeft,
                        child: TextButton.icon(
                          key: const ValueKey('privacy-read-full'),
                          style: TextButton.styleFrom(padding: EdgeInsets.zero),
                          onPressed: () => Navigator.push(
                            context,
                            MaterialPageRoute(builder: (_) => const PrivacyPolicyScreen()),
                          ),
                          icon: const Icon(Icons.article_outlined, size: 18),
                          label: const Text('Read the full privacy policy'),
                        ),
                      ),
                      const SizedBox(height: 8),
                      Material(
                        color: Colors.white,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(18),
                          side: const BorderSide(color: AppTheme.border),
                        ),
                        child: SwitchListTile(
                          key: const ValueKey('privacy-research'),
                          value: _research,
                          onChanged: (v) => setState(() => _research = v),
                          contentPadding: const EdgeInsets.fromLTRB(16, 6, 10, 6),
                          title: Text(
                            'Help improve CareLink',
                            style: text.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                          ),
                          subtitle: const Padding(
                            padding: EdgeInsets.only(top: 4),
                            child: Text(
                              'Share anonymous records (no name, email or dates) to train our '
                              'medicine-risk predictions. You can change this anytime in Settings.',
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 4, 20, 16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      FilledButton(
                        key: const ValueKey('privacy-agree'),
                        style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
                        onPressed: () => widget.onAgree(_research),
                        child: const Text('Agree and continue'),
                      ),
                      const SizedBox(height: 6),
                      TextButton(
                        key: const ValueKey('privacy-decline'),
                        onPressed: _decline,
                        child: const Text('Decline'),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
