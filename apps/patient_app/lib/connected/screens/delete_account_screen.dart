import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/api_client.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';

/// Permanently deletes the account, for patients and caregivers alike
/// (Google Play requires deletion in the app for every account type).
///
/// Shows exactly what will be removed, offers signing out instead, and pops
/// with true once the server has deleted the account.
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
        (lose, 'Your account and sign-in are deleted.'),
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
      (lose, 'Your account and sign-in are deleted.'),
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
      await widget.api.call('POST', '/me/delete', {'confirm': 'DELETE'});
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
                Text('This cannot be undone', style: text.titleLarge?.copyWith(color: AppTheme.danger)),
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
            label: const Text('Permanently delete my account'),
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
