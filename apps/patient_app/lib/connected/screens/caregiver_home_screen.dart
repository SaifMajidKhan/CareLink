import 'dart:async';

import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/api_client.dart';
import '../models/patient_code.dart';
import '../utils/care_format.dart';
import '../widgets/care_action_row.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import 'caregiver_patient_screen.dart';
import 'caregiver_profile_screen.dart';
import 'delete_account_screen.dart';
import 'patient_request_screen.dart';
import 'privacy_policy_screen.dart';

enum _CaregiverMenu { profile, privacy, signOut, deleteAccount }

class CaregiverHomeScreen extends StatefulWidget {
  const CaregiverHomeScreen({
    super.key,
    required this.api,
    required this.user,
    required this.onLogout,
    required this.onRenew,
  });

  final ApiClient api;
  final Map<String, dynamic> user;
  final Future<void> Function() onLogout;
  final Future<void> Function(BuildContext) onRenew;

  @override
  State<CaregiverHomeScreen> createState() => _CaregiverHomeScreenState();
}

class _CaregiverHomeScreenState extends State<CaregiverHomeScreen> {
  List<Map<String, dynamic>> _connections = [];
  List<Map<String, dynamic>> _alerts = [];
  final _seenAlerts = <String>{};
  Timer? _alertTimer;
  bool _loading = false, _signingOut = false;
  ApiFailure? _error;
  String get _name => '${widget.user['name'] ?? 'CareLink caregiver'}';

  @override
  void initState() {
    super.initState();
    _load();
    // Important-medicine alerts are checked every minute while open.
    _alertTimer = Timer.periodic(const Duration(minutes: 1), (_) => _loadAlerts());
  }

  @override
  void dispose() {
    _alertTimer?.cancel();
    super.dispose();
  }

  Future<void> _loadAlerts() async {
    try {
      final result = await widget.api.call('GET', '/caregiver/alerts');
      if (!mounted || result is! List) return;
      final alerts = result.whereType<Map<String, dynamic>>().toList();
      final fresh = alerts.where((a) => !_seenAlerts.contains('${a['key']}')).toList();
      final firstLoad = _seenAlerts.isEmpty && _alerts.isEmpty;
      _seenAlerts.addAll(alerts.map((a) => '${a['key']}'));
      setState(() => _alerts = alerts);
      if (fresh.isNotEmpty && !firstLoad) {
        ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text(_alertTitle(fresh.first))));
      }
    } catch (_) {
      // Alerts are extra information; the connection list still works.
    }
  }

  String _alertTitle(Map<String, dynamic> alert) {
    if (alert['reason'] == 'high_risk') {
      return '${alert['patient_name']} has a higher chance of missing a dose today';
    }
    final when = CareFormat.stamp('${alert['scheduled_at']}');
    return alert['reason'] == 'skipped'
        ? '${alert['patient_name']} reported ${alert['medicine']} as skipped ($when)'
        : '${alert['patient_name']}\'s ${alert['medicine']} is not confirmed yet ($when)';
  }

  Widget _alertsCard() => CareCard(
    key: const ValueKey('caregiver-alerts'),
    color: const Color(0xFFFFFBEB),
    borderColor: const Color(0xFFF59E0B),
    padding: const EdgeInsets.fromLTRB(14, 12, 14, 6),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            const Icon(Icons.notifications_active_outlined, color: Color(0xFFB45309)),
            const SizedBox(width: 8),
            Expanded(
              child: Text(
                'Needs attention (${_alerts.length})',
                style: Theme.of(context).textTheme.titleMedium,
              ),
            ),
          ],
        ),
        for (final alert in _alerts)
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: Icon(
              alert['reason'] == 'high_risk' ? Icons.insights_rounded : Icons.star_rounded,
              color: const Color(0xFFD97706),
            ),
            title: Text(_alertTitle(alert)),
            subtitle: Text(
              alert['reason'] == 'high_risk'
                  ? '${(alert['factors'] as List? ?? const []).join('. ')}. Experimental estimate.'
                  : alert['patient_last_update'] == null
                  ? 'No uploads from their phone yet.'
                  : '${CareFormat.updated('${alert['patient_last_update']}').replaceFirst('Updated', 'Last update from their phone')}. They may have taken it offline.',
            ),
            onTap: () {
              final id = PatientCode.fromInput('${alert['patient_id']}');
              if (id != null) _openPatient(id, '${alert['patient_name']}');
            },
          ),
        Text(
          'Important medicines chosen by the patient, and the experimental risk estimate. Call or message them to check.',
          style: Theme.of(context).textTheme.bodySmall,
        ),
        const SizedBox(height: 6),
      ],
    ),
  );

  Future<void> _load() async {
    if (_loading) return;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final result = await widget.api.call('GET', '/connections');
      if (result is! List) {
        throw ApiFailure('Could not load patient connections.');
      }
      if (!mounted) return;
      setState(() {
        _connections = result
            .whereType<Map<String, dynamic>>()
            .where((row) => row['caregiver'] == widget.user['id'])
            .toList();
      });
    } on ApiFailure catch (error) {
      if (mounted) {
        setState(() {
          _connections = [];
          _error = error;
        });
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
    await _loadAlerts();
  }

  Future<void> _addPatient() async {
    final sent = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => PatientRequestScreen(api: widget.api)),
    );
    if (sent != true || !mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Request sent. Waiting for patient approval.'),
      ),
    );
    await _load();
  }

  Future<void> _openPatient(String id, String name) async {
    // The connection id lets the caregiver read and write care notes.
    final link = _connections.where(
      (row) => row['state'] == 'active' && PatientCode.fromInput('${row['patient'] ?? ''}') == id,
    );
    await Navigator.push<void>(
      context,
      MaterialPageRoute(
        builder: (_) => CaregiverPatientScreen(
          api: widget.api,
          patientId: id,
          name: name,
          connectionId: link.isEmpty ? null : '${link.first['id']}',
        ),
      ),
    );
    if (mounted) await _load();
  }

  void _openProfile() {
    Navigator.of(context).push<void>(
      MaterialPageRoute(
        builder: (_) => CaregiverProfileScreen(
          api: widget.api,
          name: _name,
          onRenew: widget.onRenew,
        ),
      ),
    );
  }

  Future<void> _signOut() async {
    if (_signingOut) return;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialog) => AlertDialog(
        title: const Text('Sign out?'),
        content: const Text(
          'Your patient connections will be here when you sign in again.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialog, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialog, true),
            child: const Text('Sign out'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    setState(() => _signingOut = true);
    try {
      try {
        await widget.api.call('POST', '/auth/logout');
      } on ApiFailure {
        // A network failure must not prevent local sign-out.
      }
      await widget.onLogout();
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = ApiFailure('Could not sign out. Please try again.'),
        );
      }
    } finally {
      if (mounted) setState(() => _signingOut = false);
    }
  }

  Future<void> _deleteAccount() async {
    final deleted = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => DeleteAccountScreen(
          api: widget.api,
          caregiver: true,
          onSignOutInstead: _signOut,
        ),
      ),
    );
    if (deleted != true) return;
    _alertTimer?.cancel();
    await widget.onLogout();
  }

  Future<void> _menu(_CaregiverMenu choice) async {
    switch (choice) {
      case _CaregiverMenu.profile:
        _openProfile();
      case _CaregiverMenu.signOut:
        await _signOut();
      case _CaregiverMenu.privacy:
        await Navigator.push<void>(
          context,
          MaterialPageRoute(builder: (_) => const PrivacyPolicyScreen()),
        );
      case _CaregiverMenu.deleteAccount:
        await _deleteAccount();
    }
  }

  Widget _patient(Map<String, dynamic> row) {
    final name = (row['patient_name'] as String?) ?? 'Patient';
    final status = row['state'];
    final id = PatientCode.fromInput((row['patient'] as String?) ?? '');
    final canOpen = status == 'active' && id != null && !_signingOut;
    final active = status == 'active';
    final text = Theme.of(context).textTheme;
    return InkWell(
      onTap: canOpen ? () => _openPatient(id, name) : null,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 12, 10, 12),
        child: Row(
          children: [
            Container(
              width: 44,
              height: 44,
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: const Color(0xFFE2E8F0),
                border: Border.all(color: active ? AppTheme.tealDark : const Color(0xFFD97706), width: 2),
              ),
              child: Icon(
                status == 'pending' ? Icons.hourglass_empty_rounded : Icons.person_rounded,
                color: const Color(0xFF64748B),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(name, style: text.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                  Text(
                    switch (status) {
                      'active' => canOpen ? 'Connected · see today’s doses' : 'Connected',
                      'pending' => 'Waiting for patient approval',
                      'declined' => 'Request declined',
                      _ => 'Connection ended',
                    },
                    style: text.bodySmall?.copyWith(color: AppTheme.muted),
                  ),
                ],
              ),
            ),
            if (canOpen) const Icon(Icons.chevron_right_rounded, color: Color(0xFF94A3B8)),
          ],
        ),
      ),
    );
  }

  Widget _patientGroup({
    required String title,
    required List<Map<String, dynamic>> rows,
    required IconData emptyIcon,
    required String emptyTitle,
    required String emptyMessage,
  }) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      CareSectionHeading('$title (${rows.length})'),
      CareCard(
        padding: EdgeInsets.zero,
        child: rows.isEmpty
            ? CareActionRow(
                compact: true,
                icon: emptyIcon,
                title: emptyTitle,
                subtitle: emptyMessage,
                onTap: null,
              )
            : Column(
                children: [
                  for (var i = 0; i < rows.length; i++) ...[
                    if (i > 0) const Divider(),
                    _patient(rows[i]),
                  ],
                ],
              ),
      ),
    ],
  );

  @override
  Widget build(BuildContext context) {
    final connected = _connections
        .where((row) => row['state'] == 'active')
        .toList();
    final pending = _connections
        .where((row) => row['state'] == 'pending')
        .toList();
    final past = _connections
        .where((row) => row['state'] != 'active' && row['state'] != 'pending')
        .toList();
    return Scaffold(
      appBar: AppBar(
        title: const Text('People I care for'),
        actions: [
          PopupMenuButton<_CaregiverMenu>(
            key: const ValueKey('caregiver-menu'),
            tooltip: 'More',
            enabled: !_signingOut,
            onSelected: _menu,
            itemBuilder: (_) => const [
              PopupMenuItem(
                value: _CaregiverMenu.profile,
                child: ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: Icon(Icons.badge_outlined),
                  title: Text('My profile'),
                ),
              ),
              PopupMenuItem(
                value: _CaregiverMenu.signOut,
                child: ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: Icon(Icons.logout_rounded),
                  title: Text('Sign out'),
                ),
              ),
              PopupMenuItem(
                value: _CaregiverMenu.privacy,
                child: ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: Icon(Icons.privacy_tip_outlined),
                  title: Text('Privacy policy'),
                ),
              ),
              PopupMenuItem(
                key: ValueKey('caregiver-delete-account'),
                value: _CaregiverMenu.deleteAccount,
                child: ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: Icon(Icons.delete_outline_rounded, color: AppTheme.danger),
                  title: Text('Delete my account', style: TextStyle(color: AppTheme.danger)),
                ),
              ),
            ],
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(16, 10, 16, 20),
          children: [
            Text(
              'Hello, ${_name.trim().split(' ').first}${connected.isEmpty ? '' : ' · you look after ${connected.length} ${connected.length == 1 ? 'person' : 'people'}'}',
              style: Theme.of(context).textTheme.bodyLarge?.copyWith(color: AppTheme.muted),
            ),
            const SizedBox(height: 12),
            if (_alerts.isNotEmpty) ...[
              _alertsCard(),
              const SizedBox(height: 12),
            ],
            if (_loading) const LinearProgressIndicator(),
            if (_error != null) ...[
              Semantics(
                liveRegion: true,
                child: CareNotice(_error!.message, error: true),
              ),
              const SizedBox(height: 8),
              OutlinedButton(
                onPressed: _error!.status == 401
                    ? () async {
                        await widget.onRenew(context);
                        if (mounted) await _load();
                      }
                    : _load,
                child: Text(
                  _error!.status == 401 ? 'Sign in again' : 'Try again',
                ),
              ),
            ] else if (!_loading || _connections.isNotEmpty) ...[
              _patientGroup(
                title: 'People you look after',
                rows: connected,
                emptyIcon: Icons.people_outline,
                emptyTitle: 'No connected patients yet',
                emptyMessage: 'Approved patients appear here. Tap their name to view shared updates.',
              ),
              _patientGroup(
                title: 'Pending requests',
                rows: pending,
                emptyIcon: Icons.hourglass_empty,
                emptyTitle: 'No pending requests',
                emptyMessage: 'To send a request, tap Add a patient and scan their QR code or enter their patient ID.',
              ),
              if (past.isNotEmpty)
                ExpansionTile(
                  title: const Text('Past requests'),
                  children: past.map(_patient).toList(),
                ),
            ],
            const SizedBox(height: 16),
            FilledButton.icon(
              onPressed: _signingOut || _error?.status == 401 ? null : _addPatient,
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
              icon: const Icon(Icons.qr_code_scanner_rounded),
              label: const Text('Add a patient'),
            ),
            const SizedBox(height: 6),
            Text(
              'Scan their QR code or enter their Patient ID. You only see what each person approves, and they can remove you at any time.',
              style: Theme.of(context).textTheme.bodySmall?.copyWith(color: AppTheme.muted),
            ),
            const SizedBox(height: 16),
            CareCard(
              padding: EdgeInsets.zero,
              child: CareActionRow(
                compact: true,
                icon: Icons.badge_outlined,
                title: 'Your profile',
                subtitle: _name,
                onTap: _signingOut ? null : _openProfile,
              ),
            ),
          ],
        ),
      ),
    );
  }
}
