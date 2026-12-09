import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../auth/account_role.dart';

/// "Who is using CareLink?" — pick patient or caregiver, then create an
/// account. Shown when signed out, after the intro.
class WelcomeScreen extends StatefulWidget {
  const WelcomeScreen({
    super.key,
    required this.onContinue,
    required this.onSignIn,
    required this.onWatchIntro,
  });

  /// Create an account for the chosen role.
  final ValueChanged<AccountRole> onContinue;
  final VoidCallback onSignIn, onWatchIntro;

  @override
  State<WelcomeScreen> createState() => _WelcomeScreenState();
}

class _WelcomeScreenState extends State<WelcomeScreen> {
  AccountRole? _role;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 480),
            child: ListView(
              padding: const EdgeInsets.fromLTRB(20, 20, 20, 20),
              children: [
                Row(
                  children: [
                    Container(
                      width: 40,
                      height: 40,
                      decoration: BoxDecoration(color: AppTheme.tealDark, borderRadius: BorderRadius.circular(12)),
                      child: const Icon(Icons.favorite_rounded, color: Colors.white, size: 22),
                    ),
                    const SizedBox(width: 10),
                    Flexible(
                      child: Text(
                        'CareLink',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: text.titleLarge?.copyWith(fontWeight: FontWeight.w800),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 28),
                Semantics(
                  header: true,
                  child: Text('Who is using CareLink?', style: text.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
                ),
                const SizedBox(height: 6),
                Text('Pick one. You can add the other person later.', style: text.bodyLarge?.copyWith(color: AppTheme.muted)),
                const SizedBox(height: 20),
                _RoleCard(
                  key: const ValueKey('role-patient'),
                  icon: Icons.medication_rounded,
                  title: 'I take medicines',
                  subtitle: 'Reminders, scan prescriptions, record doses and readings.',
                  selected: _role == AccountRole.patient,
                  onTap: () => setState(() => _role = AccountRole.patient),
                ),
                const SizedBox(height: 12),
                _RoleCard(
                  key: const ValueKey('role-caregiver'),
                  icon: Icons.volunteer_activism_rounded,
                  title: 'I look after someone',
                  subtitle: 'Family, carer, nurse or doctor. See their doses and get alerts.',
                  selected: _role == AccountRole.caregiver,
                  onTap: () => setState(() => _role = AccountRole.caregiver),
                ),
                const SizedBox(height: 28),
                FilledButton(
                  key: const ValueKey('role-continue'),
                  onPressed: _role == null ? null : () => widget.onContinue(_role!),
                  style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(54), shape: const StadiumBorder()),
                  child: Text(
                    _role == AccountRole.caregiver
                        ? 'Continue as caregiver'
                        : _role == AccountRole.patient
                        ? 'Continue as patient'
                        : 'Choose one to continue',
                  ),
                ),
                const SizedBox(height: 14),
                Wrap(
                  alignment: WrapAlignment.center,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text('Already have an account?', style: text.bodyMedium?.copyWith(color: AppTheme.muted)),
                    TextButton(onPressed: widget.onSignIn, child: const Text('Sign in')),
                  ],
                ),
                Center(
                  child: TextButton(
                    onPressed: widget.onWatchIntro,
                    child: const Text('Watch the intro again', textAlign: TextAlign.center),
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

class _RoleCard extends StatelessWidget {
  const _RoleCard({
    super.key,
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.selected,
    required this.onTap,
  });
  final IconData icon;
  final String title, subtitle;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Semantics(
      button: true,
      selected: selected,
      child: Material(
        color: Colors.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
          side: BorderSide(color: selected ? AppTheme.tealDark : AppTheme.border, width: selected ? 2 : 1),
        ),
        child: InkWell(
          borderRadius: BorderRadius.circular(20),
          onTap: onTap,
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 180),
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(20),
              boxShadow: selected ? const [BoxShadow(color: Color(0xFFD5EEEA), spreadRadius: 4)] : null,
            ),
            child: Row(
              children: [
                // A circle outline around the icon.
                Container(
                  width: 58,
                  height: 58,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    color: const Color(0xFFE3F1EF),
                    border: Border.all(color: AppTheme.tealDark, width: 2),
                  ),
                  child: Icon(icon, color: AppTheme.tealDark, size: 28),
                ),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(title, style: text.titleMedium?.copyWith(fontWeight: FontWeight.w800)),
                      const SizedBox(height: 3),
                      Text(subtitle, style: text.bodyMedium?.copyWith(color: AppTheme.muted)),
                    ],
                  ),
                ),
                const SizedBox(width: 8),
                AnimatedContainer(
                  duration: const Duration(milliseconds: 180),
                  width: 22,
                  height: 22,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    color: selected ? AppTheme.tealDark : Colors.white,
                    border: Border.all(color: selected ? AppTheme.tealDark : const Color(0xFFC8D3D1), width: 2),
                  ),
                  child: selected ? const Icon(Icons.check_rounded, size: 14, color: Colors.white) : null,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// After a patient creates an account: add medicines now or later.
class SetupFirstMedScreen extends StatelessWidget {
  const SetupFirstMedScreen({super.key, required this.onScan, required this.onType});
  final VoidCallback onScan, onType;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    Widget option(Key key, IconData icon, String title, String subtitle, VoidCallback onTap, {bool primary = false}) => Material(
      key: key,
      color: primary ? AppTheme.tealDark : Colors.white,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(20),
        side: primary ? BorderSide.none : const BorderSide(color: AppTheme.border),
      ),
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Row(
            children: [
              Container(
                width: 48,
                height: 48,
                decoration: BoxDecoration(
                  color: primary ? Colors.white24 : const Color(0xFFE3F1EF),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: Icon(icon, color: primary ? Colors.white : AppTheme.tealDark),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(title, style: text.titleMedium?.copyWith(fontWeight: FontWeight.w800, color: primary ? Colors.white : null)),
                    Text(subtitle, style: text.bodyMedium?.copyWith(color: primary ? const Color(0xFFD5EEEA) : AppTheme.muted)),
                  ],
                ),
              ),
              Icon(Icons.chevron_right_rounded, color: primary ? Colors.white : AppTheme.muted),
            ],
          ),
        ),
      ),
    );
    return Scaffold(
      appBar: AppBar(title: const Text('Add your medicines'), automaticallyImplyLeading: false),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 8, 20, 20),
          children: [
            Text(
              'You’re in. Add the medicines you take now, so CareLink can remind you.',
              style: text.bodyLarge,
            ),
            const SizedBox(height: 20),
            option(const ValueKey('setup-scan'), Icons.document_scanner_rounded, 'Scan a prescription', 'Fastest. Take a photo of the doctor’s slip.', onScan, primary: true),
            const SizedBox(height: 12),
            option(const ValueKey('setup-type'), Icons.edit_note_rounded, 'Type it in', 'Name, how much and what time.', onType),
            const SizedBox(height: 18),
            Container(
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(color: const Color(0xFFE3F1EF), borderRadius: BorderRadius.circular(16)),
              child: Row(
                children: [
                  const Icon(Icons.volunteer_activism_outlined, color: AppTheme.tealDark),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Text(
                      'Want family to help? Later, share your care ID from Profile › Your care ID.',
                      style: text.bodyMedium,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 14),
            Text(
              'When you save your first medicine, your phone will ask to allow reminders.',
              style: text.bodySmall?.copyWith(color: AppTheme.muted),
            ),
            const SizedBox(height: 24),
            TextButton(
              key: const ValueKey('setup-later'),
              onPressed: () => Navigator.pop(context),
              child: const Text('I’ll do it later'),
            ),
          ],
        ),
      ),
    );
  }
}
