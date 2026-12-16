import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/profile_photo.dart';
import 'today_view.dart' show ProfilePicture;

/// The Profile tab: who you are, your care, settings, help and account.
class ProfileView extends StatelessWidget {
  const ProfileView({
    super.key,
    required this.user,
    required this.onEdit,
    required this.onIdentity,
    required this.onCare,
    required this.onManage,
    required this.onReports,
    required this.onReminders,
    required this.onHealthConnect,
    required this.onPrivacy,
    required this.onSignOut,
    required this.onDelete,
    this.remindersOn = false,
    this.caregivers = const [],
    this.research = false,
    this.onResearch,
    this.photo,
  });

  /// The patient's profile photo, if they added one.
  final PhotoRef? photo;

  /// "Help improve CareLink": anonymous records for model training.
  final bool research;
  final ValueChanged<bool>? onResearch;

  final Map<String, dynamic> user;
  final bool remindersOn;
  final List<String> caregivers;
  final VoidCallback onEdit,
      onIdentity,
      onCare,
      onManage,
      onReports,
      onReminders,
      onHealthConnect,
      onPrivacy,
      onSignOut,
      onDelete;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final name = '${user['name'] ?? 'CareLink member'}';
    final condition = (user['condition'] as String?) ?? '';
    return ListView(
      key: const PageStorageKey('patient-profile'),
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
      children: [
        Semantics(
          header: true,
          child: Text('Profile', style: text.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
        ),
        const SizedBox(height: 12),
        CareCard(
          key: const ValueKey('profile-card'),
          padding: const EdgeInsets.all(14),
          child: Row(
            children: [
              Stack(
                clipBehavior: Clip.none,
                children: [
                  ProfilePicture(size: 60, onTap: onEdit, photo: photo),
                  Positioned(
                    right: -2,
                    bottom: -2,
                    child: IgnorePointer(
                      child: Container(
                        width: 22,
                        height: 22,
                        decoration: BoxDecoration(
                          color: AppTheme.tealDark,
                          shape: BoxShape.circle,
                          border: Border.all(color: Colors.white, width: 2),
                        ),
                        child: const Icon(Icons.edit_rounded, size: 11, color: Colors.white),
                      ),
                    ),
                  ),
                ],
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(name, style: text.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
                    Text(
                      condition.isEmpty ? 'Add your conditions' : CareFormat.condition(condition),
                      style: text.bodySmall?.copyWith(color: AppTheme.muted),
                    ),
                    const SizedBox(height: 2),
                    InkWell(
                      onTap: onEdit,
                      child: Padding(
                        padding: const EdgeInsets.symmetric(vertical: 4),
                        child: Text(
                          'Edit profile',
                          style: text.labelLarge?.copyWith(color: AppTheme.tealDark, fontWeight: FontWeight.w700),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              IconButton.filledTonal(
                tooltip: 'Your care ID and QR code',
                style: IconButton.styleFrom(
                  backgroundColor: const Color(0xFFE3F1EF),
                  foregroundColor: AppTheme.tealDark,
                  minimumSize: const Size(48, 48),
                ),
                onPressed: onIdentity,
                icon: const Icon(Icons.qr_code_2_rounded),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        _Group('MY CARE', [
          _Item(Icons.medication_outlined, 'My medicines', 'Times, end dates, stop or delete', onManage),
          _Item(
            Icons.volunteer_activism_outlined,
            'My care team',
            caregivers.isEmpty ? 'Add a caregiver' : caregivers.join(', '),
            onCare,
          ),
          _Item(Icons.qr_code_2_rounded, 'Your care ID', 'QR code and Patient ID to share', onIdentity),
          _Item(Icons.insights_rounded, 'Reports', '7 and 30 days · share with your doctor', onReports),
        ]),
        const SizedBox(height: 16),
        _Group('SETTINGS', [
          _Item(
            remindersOn ? Icons.notifications_active_outlined : Icons.notifications_off_outlined,
            'Reminders',
            remindersOn ? 'On' : 'Off · tap to turn on',
            onReminders,
          ),
          _Item(Icons.favorite_border_rounded, 'Health Connect', 'Steps and heart rate from your phone', onHealthConnect),
          if (onResearch != null)
            _Item(
              Icons.science_outlined,
              'Help improve CareLink',
              null,
              () => onResearch!(!research),
              switchValue: research,
              key: const ValueKey('settings-research'),
            ),
        ]),
        const SizedBox(height: 16),
        _Group('HELP AND ACCOUNT', [
          _Item(Icons.privacy_tip_outlined, 'Privacy policy', null, onPrivacy),
          _Item(Icons.logout_rounded, 'Sign out', null, onSignOut),
          _Item(Icons.delete_outline_rounded, 'Delete my account', null, onDelete, danger: true),
        ]),
      ],
    );
  }
}

class _Item {
  const _Item(this.icon, this.title, this.subtitle, this.onTap, {this.danger = false, this.switchValue, this.key});
  final IconData icon;
  final String title;
  final String? subtitle;
  final VoidCallback onTap;
  final bool danger;

  /// Shows a switch instead of the arrow.
  final bool? switchValue;
  final Key? key;
}

class _Group extends StatelessWidget {
  const _Group(this.label, this.items);
  final String label;
  final List<_Item> items;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(4, 0, 4, 6),
          child: Text(
            label,
            style: text.labelSmall?.copyWith(color: AppTheme.muted, fontWeight: FontWeight.w700, letterSpacing: .6),
          ),
        ),
        CareCard(
          padding: EdgeInsets.zero,
          child: Column(
            children: [
              for (var i = 0; i < items.length; i++) ...[
                if (i > 0) const Divider(height: 1, indent: 50),
                InkWell(
                  key: items[i].key,
                  onTap: items[i].onTap,
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(14, 12, 10, 12),
                    child: Row(
                      children: [
                        Icon(
                          items[i].icon,
                          size: 22,
                          color: items[i].danger ? AppTheme.danger : AppTheme.muted,
                        ),
                        const SizedBox(width: 14),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                items[i].title,
                                style: text.bodyLarge?.copyWith(
                                  fontWeight: FontWeight.w600,
                                  color: items[i].danger ? AppTheme.danger : null,
                                ),
                              ),
                              if (items[i].subtitle != null)
                                Text(
                                  items[i].subtitle!,
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                  style: text.bodySmall?.copyWith(color: AppTheme.muted),
                                ),
                            ],
                          ),
                        ),
                        if (items[i].switchValue != null)
                          Switch(
                            value: items[i].switchValue!,
                            onChanged: (_) => items[i].onTap(),
                          )
                        else
                          const Icon(Icons.chevron_right_rounded, color: Color(0xFF94A3B8)),
                      ],
                    ),
                  ),
                ),
              ],
            ],
          ),
        ),
      ],
    );
  }
}
