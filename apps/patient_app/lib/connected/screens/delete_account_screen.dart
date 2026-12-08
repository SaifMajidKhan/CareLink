import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/api_client.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';

/// Permanently deletes the account (Google Play requires this in the app).
///
/// Pops with true once the server has deleted the account.
class DeleteAccountScreen extends StatefulWidget {
  const DeleteAccountScreen({super.key, required this.api, this.pendingReports = 0});
  final ApiClient api;
  final int pendingReports;

  @override
  State<DeleteAccountScreen> createState() => _DeleteAccountScreenState();
}

class _DeleteAccountScreenState extends State<DeleteAccountScreen> {
  final _confirm = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _confirm.dispose();
    super.dispose();
  }

  bool get _typed => _confirm.text.trim() == 'DELETE';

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
                for (final line in const [
                  'Your account and sign-in are deleted.',
                  'Your medicines, dose reports, readings and notes are deleted from CareLink servers.',
                  'Your caregivers lose access, and your care connections are removed.',
                  'Data from your phone’s health apps is not affected; CareLink never stored it.',
                ])
                  Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Icon(Icons.remove_circle_outline_rounded, size: 18, color: AppTheme.danger),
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
