import 'package:flutter/material.dart';

import '../widgets/care_action_row.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import 'privacy_policy_screen.dart';

enum PatientSettingsAction { reminders, remindersOff, reconnect, signOut, deleteAccount }

class PatientSettingsScreen extends StatelessWidget {
  const PatientSettingsScreen({
    super.key,
    required this.remindersEnabled,
    required this.pending,
    this.updated,
  });

  final bool remindersEnabled;
  final int pending;
  final String? updated;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Settings')),
    body: ListView(
      padding: const EdgeInsets.fromLTRB(16, 10, 16, 20),
      children: [
        CareCard(
          padding: EdgeInsets.zero,
          child: Column(
            children: [
              CareActionRow(
                compact: true,
                icon: Icons.notifications_outlined,
                title: remindersEnabled
                    ? 'Refresh reminders'
                    : 'Enable reminders',
                subtitle: 'Reminders are scheduled up to 7 days ahead.',
                onTap: () =>
                    Navigator.pop(context, PatientSettingsAction.reminders),
              ),
              const Divider(),
              if (remindersEnabled) ...[
                CareActionRow(
                  compact: true,
                  icon: Icons.notifications_off_outlined,
                  title: 'Turn off reminders',
                  subtitle: 'Your medicine schedule stays the same.',
                  onTap: () => Navigator.pop(
                    context,
                    PatientSettingsAction.remindersOff,
                  ),
                ),
                const Divider(),
              ],
              CareActionRow(
                compact: true,
                icon: Icons.privacy_tip_outlined,
                title: 'Privacy policy',
                subtitle: 'What CareLink collects and how it is used.',
                onTap: () => Navigator.push(
                  context,
                  MaterialPageRoute(builder: (_) => const PrivacyPolicyScreen()),
                ),
              ),
              const Divider(),
              CareActionRow(
                compact: true,
                icon: Icons.logout_rounded,
                title: 'Sign out',
                danger: true,
                onTap: () =>
                    Navigator.pop(context, PatientSettingsAction.signOut),
              ),
              const Divider(),
              CareActionRow(
                compact: true,
                icon: Icons.delete_forever_outlined,
                title: 'Delete my account',
                subtitle: 'Permanently remove your account and records.',
                danger: true,
                onTap: () =>
                    Navigator.pop(context, PatientSettingsAction.deleteAccount),
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        CareSyncLine(updated: updated, pending: pending),
      ],
    ),
  );
}
