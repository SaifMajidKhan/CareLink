import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/api_client.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';

/// Deletes the account, for patients and caregivers alike (Google Play
/// requires deletion in the app for every account type).
///
/// The account is deactivated at once and permanently deleted after 30 days;
/// signing in before then offers to restore it. Shows exactly what will be
/// removed, offers signing out instead, and pops with true once the server
/// has accepted the request.
class DeleteAccountScreen extends StatefulWidget {
  const DeleteAccountScreen({
    super.key,
    required this.api,
    this.pendingReports = 0,
    this.caregiver = false,
    this.onSignOutInstead,
  });
  final ApiClient api;
  final int pendingReports;
  final bool caregiver;

  /// Shown as "Just want a break? Sign out instead" when given.
  final Future<void> Function()? onSignOutInstead;

  @override
  State<DeleteAccountScreen> createState() => _DeleteAccountScreenState();
}

class _DeleteAccountScreenState extends State<DeleteAccountScreen> {
  final _confirm = TextEditingController();
  Map<String, dynamic> _summary = const {};
  bool _busy = false;

  /// Patients: keep an anonymous copy for research (starts as their Settings choice).
  bool? _keepAnonymous;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadSummary();
  }

  @override
  void dispose() {
    _confirm.dispose();
    super.dispose();
  }

  Future<void> _loadSummary() async {
    try {
      final result = await widget.api.call('GET', '/me/delete-summary');
      if (mounted && result is Map<String, dynamic>) setState(() => _summary = result);
    } catch (_) {
      // The general wording below is shown instead of exact numbers.
    }
    if (widget.caregiver) return;
    try {
      final consent = await widget.api.call('GET', '/me/consents');
      if (mounted && consent is Map && consent.containsKey('research')) {
        setState(() => _keepAnonymous = consent['research'] == true);
      }
    } catch (_) {
      // Without the current choice, the checkbox is not shown and nothing changes.
    }
  }

  int? _count(String key) => _summary[key] is int ? _summary[key] as int : null;

  static String _plural(int n, String one, String many) => '$n ${n == 1 ? one : many}';

  bool get _typed => _confirm.text.trim() == 'DELETE';

  List<(IconData, String)> get _lines {
    final connections = _count('connections');
    final lose = Icons.remove_circle_outline_rounded;
    final keep = Icons.check_circle_outline_rounded;
    if (widget.caregiver) {
      final notes = _count('notes_written');
      return [
        (lose, 'Your account is switched off straight away and you are signed out.'),
        (
          lose,
          connections != null && connections > 0
              ? 'You stop receiving updates and alerts from ${_plural(connections, 'patient', 'patients')}, and pending requests are cancelled.'
              : 'Your patient connections and pending requests are removed.',
        ),
        if (notes != null && notes > 0)
          (lose, 'The ${_plural(notes, 'note', 'notes')} you wrote for patients will be deleted.'),
        (keep, 'Your patients keep their own medicines, reports and readings.'),
      ];
    }
    final medicines = _count('medicines'), reports = _count('reports'), readings = _count('readings');
    return [
      (lose, 'Your account is switched off straight away and you are signed out.'),
      (
        lose,
        medicines != null && reports != null
            ? 'Your ${_plural(medicines, 'medicine', 'medicines')}, ${_plural(reports, 'dose report', 'dose reports')}${readings != null && readings > 0 ? ' and ${_plural(readings, 'reading', 'readings')}' : ''} are deleted from CareLink servers.'
            : 'Your medicines, dose reports, readings and notes are deleted from CareLink servers.',
      ),
      (
        lose,
        connections != null && connections > 0
            ? '${_plural(connections, 'caregiver loses', 'caregivers lose')} access.'
            : 'Your caregivers lose access, and your care connections are removed.',
      ),
      (keep, 'Data in your phone’s health apps is not affected; CareLink never stored it.'),
    ];
  }

  Future<void> _signOutInstead() async {
    final signOut = widget.onSignOutInstead!;
    Navigator.pop(context, false);
    await signOut();
  }

  Future<void> _delete() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final result = await widget.api.call('POST', '/me/delete', {
        'confirm': 'DELETE',
        if (_keepAnonymous != null) 'keep_anonymous': _keepAnonymous,
      });
      if (!mounted) return;
      final date = result is Map ? DateTime.tryParse('${result['delete_on'] ?? ''}') : null;
      if (date != null) await _showDeactivated(date);
      if (mounted) Navigator.pop(context, true);
    } on ApiFailure catch (failure) {
      if (mounted) setState(() => _error = failure.message);
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'Your account could not be deleted. Check your connection and try again.');
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _showDeactivated(DateTime date) => showDialog<void>(
    context: context,
    builder: (c) => AlertDialog(
      key: const ValueKey('account-deactivated'),
      title: const Text('Your account is switched off'),
      content: Text(
        'It will be permanently deleted on ${_date(date)}.\n\n'
        'Changed your mind? Sign in before then and choose Restore account.',
      ),
      actions: [FilledButton(onPressed: () => Navigator.pop(c), child: const Text('OK'))],
    ),
  );

  static String _date(DateTime d) {
    const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
    return '${d.day} ${months[d.month - 1]} ${d.year}';
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Delete my account')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 10, 16, 24),
        children: [
          CareCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('What happens next', style: text.titleLarge?.copyWith(color: AppTheme.danger)),
                const SizedBox(height: 10),
                for (final (icon, line) in _lines)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Icon(
                          icon,
                          size: 18,
                          color: icon == Icons.check_circle_outline_rounded ? AppTheme.tealDark : AppTheme.danger,
                        ),
                        const SizedBox(width: 8),
                        Expanded(child: Text(line, style: text.bodyMedium)),
                      ],
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          CareCard(
            key: const ValueKey('delete-grace'),
            color: AppTheme.tealSoft,
            borderColor: const Color(0xFFCCFBF1),
            padding: const EdgeInsets.all(14),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(Icons.restore_rounded, color: AppTheme.tealDark),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    'You have 30 days to change your mind. Sign in before then to restore '
                    'everything. After 30 days, your account and records are permanently deleted.',
                    style: text.bodyMedium,
                  ),
                ),
              ],
            ),
          ),
          if (!widget.caregiver && _keepAnonymous != null) ...[
            const SizedBox(height: 12),
            CareCard(
              padding: EdgeInsets.zero,
              child: CheckboxListTile(
                key: const ValueKey('delete-keep-anonymous'),
                value: _keepAnonymous,
                onChanged: _busy ? null : (v) => setState(() => _keepAnonymous = v ?? false),
                title: const Text('Help improve CareLink'),
                subtitle: const Text(
                  'Keep an anonymous copy of your dose and reading history (no name, email or dates) '
                  'to train our predictions. Untick to delete everything.',
                ),
              ),
            ),
          ],
          if (widget.pendingReports > 0) ...[
            const SizedBox(height: 12),
            CareNotice(
              '${widget.pendingReports} ${widget.pendingReports == 1 ? 'report has' : 'reports have'} not been uploaded yet and will be lost.',
              warning: true,
            ),
          ],
          if (widget.onSignOutInstead != null) ...[
            const SizedBox(height: 12),
            CareCard(
              padding: EdgeInsets.zero,
              child: ListTile(
                key: const ValueKey('sign-out-instead'),
                leading: const Icon(Icons.logout_rounded),
                title: const Text('Just want a break?'),
                subtitle: const Text('Sign out instead. Nothing is deleted, and you can sign in again later.'),
                onTap: _busy ? null : _signOutInstead,
              ),
            ),
          ],
          const SizedBox(height: 16),
          Text('Type DELETE to confirm', style: text.titleMedium),
          const SizedBox(height: 8),
          TextField(
            key: const ValueKey('delete-confirm'),
            controller: _confirm,
            enabled: !_busy,
            textCapitalization: TextCapitalization.characters,
            onChanged: (_) => setState(() {}),
            decoration: const InputDecoration(hintText: 'DELETE'),
          ),
          if (_error != null) ...[
            const SizedBox(height: 12),
            CareNotice(_error!, error: true),
          ],
          const SizedBox(height: 20),
          FilledButton.icon(
            key: const ValueKey('delete-account'),
            style: FilledButton.styleFrom(backgroundColor: AppTheme.danger),
            onPressed: _typed && !_busy ? _delete : null,
            icon: _busy
                ? const SizedBox.square(
                    dimension: 18,
                    child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                  )
                : const Icon(Icons.delete_forever_outlined),
            label: const Text('Delete my account'),
          ),
          const SizedBox(height: 10),
          OutlinedButton(
            onPressed: _busy ? null : () => Navigator.pop(context, false),
            child: const Text('Keep my account'),
          ),
        ],
      ),
    );
  }
}
