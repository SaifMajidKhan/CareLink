import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../utils/care_format.dart';
import '../widgets/care_action_row.dart';
import '../widgets/care_card.dart';
import 'today_view.dart' show ProfilePicture;

/// The Profile tab: who you are, your medicines and care team, and settings.
/// Health readings, steps and reports live on the Health tab.
class ProfileView extends StatelessWidget {
  const ProfileView({
    super.key,
    required this.user,
    required this.onEdit,
    required this.onIdentity,
    required this.onCare,
    required this.onManage,
    required this.onSettings,
  });

  final Map<String, dynamic> user;
  final VoidCallback onEdit, onIdentity, onCare, onManage, onSettings;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final name = '${user['name'] ?? 'CareLink member'}';
    final condition = (user['condition'] as String?) ?? '';
    return ListView(
      key: const PageStorageKey('patient-profile'),
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 20),
      children: [
        Semantics(
          header: true,
          child: Text('Profile', style: text.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
        ),
        const SizedBox(height: 12),
        CareCard(
          padding: const EdgeInsets.fromLTRB(14, 14, 14, 6),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  const ProfilePicture(size: 60),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(name, style: text.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
                        Text(
                          condition.isEmpty ? 'Add your conditions in Edit profile' : CareFormat.condition(condition),
                          style: text.bodySmall?.copyWith(color: AppTheme.muted),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
              TextButton.icon(
                onPressed: onEdit,
                icon: const Icon(Icons.edit_outlined, size: 19),
                label: const Text('Edit profile'),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        const _Group('MY CARE'),
        CareCard(
          padding: EdgeInsets.zero,
          child: Column(
            children: [
              CareActionRow(
                compact: true,
                icon: Icons.medication_outlined,
                title: 'My medicines',
                subtitle: 'Times, end dates, stop or delete',
                onTap: onManage,
              ),
              const Divider(),
              CareActionRow(
                compact: true,
                icon: Icons.volunteer_activism_outlined,
                title: 'My care team',
                subtitle: 'Caregivers who can see your updates',
                onTap: onCare,
              ),
              const Divider(),
              CareActionRow(
                compact: true,
                icon: Icons.qr_code_2_rounded,
                title: 'Your care ID',
                subtitle: 'QR code and Patient ID to share',
                onTap: onIdentity,
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        const _Group('APP'),
        CareCard(
          padding: EdgeInsets.zero,
          child: CareActionRow(
            compact: true,
            icon: Icons.settings_outlined,
            title: 'Settings',
            subtitle: 'Reminders, privacy, sign out',
            onTap: onSettings,
          ),
        ),
      ],
    );
  }
}

class _Group extends StatelessWidget {
  const _Group(this.label);
  final String label;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(4, 0, 4, 6),
    child: Text(
      label,
      style: Theme.of(context).textTheme.labelSmall?.copyWith(
        color: AppTheme.muted,
        fontWeight: FontWeight.w700,
        letterSpacing: .6,
      ),
    ),
  );
}
