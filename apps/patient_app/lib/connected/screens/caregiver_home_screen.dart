import 'dart:async';

import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/api_client.dart';
import '../data/patient_labels.dart';
import '../models/patient_code.dart';
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import '../widgets/patient_label.dart';
import 'caregiver_patient_screen.dart';
import 'caregiver_profile_screen.dart';
import 'delete_account_screen.dart';
import 'patient_request_screen.dart';
import 'privacy_policy_screen.dart';
import '../widgets/skeleton.dart';
import '../widgets/heart_refresh.dart';
import '../widgets/profile_photo.dart';

enum _CaregiverMenu { profile, privacy, signOut }

class CaregiverHomeScreen extends StatefulWidget {
  const CaregiverHomeScreen({
    super.key,
    required this.api,
    required this.user,
    required this.onLogout,
    required this.onRenew,
    this.labels,
  });

  final ApiClient api;
  final Map<String, dynamic> user;
  final Future<void> Function() onLogout;
  final Future<void> Function(BuildContext) onRenew;

  /// Private labels kept on this phone. Defaults to secure storage.
  final PatientLabels? labels;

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
  late final PatientLabels _labelStore = widget.labels ?? PatientLabels('${widget.user['id'] ?? 'caregiver'}');
  Map<String, PatientLabel> _labels = {};

  /// The caregiver's own photo version, from the server.
  String? _myPhoto;

  /// Search across names, private labels and Patient IDs.
  final _search = TextEditingController();
  String _query = '';
  String get _name => '${widget.user['name'] ?? 'CareLink caregiver'}';

  @override
  void initState() {
    super.initState();
    _load();
    _labelStore.load().then((labels) {
      if (mounted) setState(() => _labels = labels);
    });
    // Important-medicine alerts are checked every minute while open.
    _alertTimer = Timer.periodic(const Duration(minutes: 1), (_) => _loadAlerts());
  }

  @override
  void dispose() {
    _alertTimer?.cancel();
    _search.dispose();
    super.dispose();
  }

  Future<void> _loadMe() async {
    try {
      final me = await widget.api.call('GET', '/me');
      if (me is Map && mounted) setState(() => _myPhoto = me['photo'] as String?);
    } catch (_) {
      // The initials are shown instead.
    }
  }

  bool _matches(Map<String, dynamic> row) {
    final q = _query.trim().toLowerCase();
    if (q.isEmpty) return true;
    final id = PatientCode.fromInput('${row['patient'] ?? ''}') ?? '';
    final label = _labels[id] ?? const PatientLabel();
    return [
      '${row['patient_name'] ?? ''}',
      label.relation,
      label.note,
      id,
    ].any((value) => value.toLowerCase().contains(q));
  }

  Widget _searchField(int total) => Padding(
    padding: const EdgeInsets.only(top: 14),
    child: TextField(
      key: const ValueKey('caregiver-search'),
      controller: _search,
      onChanged: (value) => setState(() => _query = value),
      textInputAction: TextInputAction.search,
      decoration: InputDecoration(
        hintText: 'Search by name, label or Patient ID',
        prefixIcon: const Icon(Icons.search_rounded),
        suffixIcon: _query.isEmpty
            ? null
            : IconButton(
                key: const ValueKey('caregiver-search-clear'),
                tooltip: 'Clear search',
                onPressed: () => setState(() {
                  _search.clear();
                  _query = '';
                }),
                icon: const Icon(Icons.close_rounded),
              ),
        filled: true,
        fillColor: Colors.white,
        contentPadding: const EdgeInsets.symmetric(vertical: 12),
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(16), borderSide: const BorderSide(color: AppTheme.border)),
        enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(16), borderSide: const BorderSide(color: AppTheme.border)),
      ),
    ),
  );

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
    unawaited(_loadMe());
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
          labels: _labelStore,
        ),
      ),
    );
    final labels = await _labelStore.load();
    if (mounted) setState(() => _labels = labels);
    if (mounted) await _load();
  }

  void _openProfile() {
    Navigator.of(context).push<void>(
      MaterialPageRoute(
        builder: (_) => CaregiverProfileScreen(
          api: widget.api,
          name: _name,
          onRenew: widget.onRenew,
          onDelete: _deleteAccount,
          userId: '${widget.user['id'] ?? ''}',
          photo: _myPhoto,
          onPhotoChanged: (version) {
            if (mounted) setState(() => _myPhoto = version);
          },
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
    }
  }

  Future<void> _editLabel(String id, String name) async {
    final label = await showPatientLabelSheet(context, name: name, current: _labels[id] ?? const PatientLabel());
    if (label == null || !mounted) return;
    await _labelStore.save(id, label);
    final labels = await _labelStore.load();
    if (mounted) setState(() => _labels = labels);
  }

  Widget _patient(Map<String, dynamic> row) {
    final name = (row['patient_name'] as String?) ?? 'Patient';
    final status = row['state'];
    final id = PatientCode.fromInput((row['patient'] as String?) ?? '');
    final canOpen = status == 'active' && id != null && !_signingOut;
    final label = id == null ? const PatientLabel() : _labels[id] ?? const PatientLabel();
    final text = Theme.of(context).textTheme;
    // Two people with the same name: show the end of each Patient ID to tell them apart.
    final sameName = id != null &&
        _connections
                .where((r) =>
                    (r['state'] == 'active' || r['state'] == 'pending') &&
                    '${r['patient_name'] ?? ''}'.trim().toLowerCase() == name.trim().toLowerCase())
                .length >
            1;
    return InkWell(
      onTap: canOpen ? () => _openPatient(id, name) : null,
      onLongPress: id == null || _signingOut ? null : () => _editLabel(id, name),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 12, 4, 12),
        child: Row(
          children: [
            PatientAvatar(
              name: name,
              label: label,
              waiting: status == 'pending',
              photo: PhotoRef(widget.api, '${row['patient'] ?? ''}', row['patient_photo'] as String?),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: text.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                  ),
                  if (label.relation.isNotEmpty || label.note.isNotEmpty) ...[
                    const SizedBox(height: 3),
                    LabelTags(label: label),
                  ],
                  if (sameName)
                    Text(
                      'Patient ID ends ${id.substring(id.length - 4)}',
                      key: ValueKey('patient-id-end-$id'),
                      style: text.bodySmall?.copyWith(color: AppTheme.ink, fontWeight: FontWeight.w600),
                    ),
                  const SizedBox(height: 2),
                  Text(
                    switch (status) {
                      'active' => 'Connected',
                      'pending' => 'Waiting for patient approval',
                      'declined' => 'Request declined',
                      _ => 'Connection ended',
                    },
                    style: text.bodySmall?.copyWith(
                      color: status == 'pending' ? const Color(0xFFB45309) : AppTheme.muted,
                    ),
                  ),
                ],
              ),
            ),
            if (id != null && status != 'declined' && status != 'removed')
              IconButton(
                key: ValueKey('label-edit-$id'),
                tooltip: label.isEmpty ? 'Add a label' : 'Edit label',
                onPressed: _signingOut ? null : () => _editLabel(id, name),
                icon: Icon(
                  label.isEmpty ? Icons.sell_outlined : Icons.sell_rounded,
                  size: 20,
                  color: label.isEmpty ? const Color(0xFF94A3B8) : AppTheme.tealDark,
                ),
              ),
            if (canOpen) const Icon(Icons.chevron_right_rounded, color: Color(0xFF94A3B8)),
            if (canOpen) const SizedBox(width: 6),
          ],
        ),
      ),
    );
  }

  Widget _heading(String title) => Padding(
    padding: const EdgeInsets.fromLTRB(4, 20, 4, 8),
    child: Text(
      title,
      style: Theme.of(context).textTheme.titleSmall?.copyWith(
        fontWeight: FontWeight.w700,
        color: AppTheme.ink,
      ),
    ),
  );

  Widget _list(List<Map<String, dynamic>> rows) => CareCard(
    padding: EdgeInsets.zero,
    child: Column(
      children: [
        for (var i = 0; i < rows.length; i++) ...[
          if (i > 0) const Divider(height: 1, indent: 70),
          _patient(rows[i]),
        ],
      ],
    ),
  );

  Widget _summary(int connected, int waiting) {
    final text = Theme.of(context).textTheme;
    Widget stat(String value, String label) => Expanded(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(value, style: text.headlineSmall?.copyWith(color: Colors.white, fontWeight: FontWeight.w800)),
          ),
          Text(
            label,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: text.bodySmall?.copyWith(color: const Color(0xFFCCFBF1)),
          ),
        ],
      ),
    );
    return Container(
      key: const ValueKey('caregiver-summary'),
      padding: const EdgeInsets.fromLTRB(18, 16, 18, 16),
      decoration: BoxDecoration(
        // Same deep green as the patient's next-dose card.
        color: AppTheme.tealDark,
        borderRadius: BorderRadius.circular(22),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Hello, ${_name.trim().split(' ').first}',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: text.titleLarge?.copyWith(color: Colors.white, fontWeight: FontWeight.w700),
                    ),
                    Text(
                      CareFormat.longDate(DateTime.now()),
                      style: text.bodySmall?.copyWith(color: const Color(0xFFCCFBF1)),
                    ),
                  ],
                ),
              ),
              Semantics(
                button: true,
                label: 'Open your profile',
                child: InkWell(
                  key: const ValueKey('caregiver-my-photo'),
                  customBorder: const CircleBorder(),
                  onTap: _signingOut ? null : _openProfile,
                  child: Container(
                    padding: const EdgeInsets.all(2),
                    decoration: const BoxDecoration(color: Colors.white, shape: BoxShape.circle),
                    child: PhotoAvatar(
                      api: widget.api,
                      userId: '${widget.user['id'] ?? ''}',
                      version: _myPhoto,
                      size: 44,
                      fallback: PatientAvatar(name: _name, size: 44),
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              stat('$connected', 'Connected'),
              stat('$waiting', 'Waiting'),
              stat('${_alerts.length}', 'Need a check'),
            ],
          ),
        ],
      ),
    );
  }

  Widget _emptyPeople() {
    final text = Theme.of(context).textTheme;
    return CareCard(
      padding: const EdgeInsets.fromLTRB(20, 24, 20, 24),
      child: Column(
        children: [
          Container(
            width: 56,
            height: 56,
            decoration: const BoxDecoration(color: AppTheme.tealSoft, shape: BoxShape.circle),
            child: const Icon(Icons.people_outline_rounded, color: AppTheme.tealDark, size: 28),
          ),
          const SizedBox(height: 12),
          Text('No one connected yet', style: text.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
          const SizedBox(height: 4),
          Text(
            'Add a patient with their QR code or Patient ID. Once they approve, their updates appear here.',
            textAlign: TextAlign.center,
            style: text.bodyMedium?.copyWith(color: AppTheme.muted),
          ),
        ],
      ),
    );
  }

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
    final searching = _query.trim().isNotEmpty;
    final foundConnected = connected.where(_matches).toList();
    final foundPending = pending.where(_matches).toList();
    return Scaffold(
      appBar: AppBar(
        title: const Text('People I care for'),
        actions: [
          // Always in reach, however long the patient list gets.
          Padding(
            padding: const EdgeInsets.only(right: 2),
            child: FilledButton.icon(
              key: const ValueKey('caregiver-add-top'),
              onPressed: _signingOut || _error?.status == 401 ? null : _addPatient,
              style: FilledButton.styleFrom(
                visualDensity: VisualDensity.compact,
                padding: const EdgeInsets.symmetric(horizontal: 14),
                minimumSize: const Size(0, 40),
              ),
              icon: const Icon(Icons.person_add_alt_1_rounded, size: 20),
              label: const Text('Add'),
            ),
          ),
          PopupMenuButton<_CaregiverMenu>(
            key: const ValueKey('caregiver-menu'),
            tooltip: 'More',
            enabled: !_signingOut,
            onSelected: _menu,
            itemBuilder: (_) => const [
              PopupMenuItem(
                value: _CaregiverMenu.profile,
                child: _MenuRow(icon: Icons.badge_outlined, label: 'My profile'),
              ),
              PopupMenuItem(
                value: _CaregiverMenu.privacy,
                child: _MenuRow(icon: Icons.privacy_tip_outlined, label: 'Privacy policy'),
              ),
              PopupMenuDivider(height: 9),
              PopupMenuItem(
                value: _CaregiverMenu.signOut,
                child: _MenuRow(icon: Icons.logout_rounded, label: 'Sign out'),
              ),
            ],
          ),
        ],
      ),
      body: HeartRefresh(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(16, 6, 16, 28),
          children: [
            _summary(connected.length, pending.length),
            if (connected.length + pending.length > 0) _searchField(connected.length + pending.length),
            if (_alerts.isNotEmpty) ...[
              const SizedBox(height: 12),
              _alertsCard(),
            ],
            if (_loading && _connections.isEmpty && _error == null) ...[
              const SizedBox(height: 8),
              const CardSkeleton(rows: 3),
            ],
            if (_error != null) ...[
              const SizedBox(height: 12),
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
              if (searching && foundConnected.isEmpty && foundPending.isEmpty) ...[
                const SizedBox(height: 16),
                CareCard(
                  key: const ValueKey('caregiver-search-empty'),
                  padding: const EdgeInsets.all(18),
                  child: Text(
                    'No one matches "${_query.trim()}". Try a name, a label like Father, or a Patient ID.',
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.bodyMedium?.copyWith(color: AppTheme.muted),
                  ),
                ),
              ] else ...[
                _heading(searching
                    ? 'People you look after (${foundConnected.length} of ${connected.length})'
                    : 'People you look after (${connected.length})'),
                if (connected.isEmpty) _emptyPeople() else if (foundConnected.isNotEmpty) _list(foundConnected),
                if (foundPending.isNotEmpty) ...[
                  _heading('Pending requests (${foundPending.length})'),
                  _list(foundPending),
                ],
              ],
              if (connected.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.fromLTRB(4, 8, 4, 0),
                  child: Text(
                    'Tap the tag to add a private label like Father or Bed 4.',
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(color: AppTheme.muted),
                  ),
                ),
              if (past.isNotEmpty && !searching)
                Theme(
                  data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
                  child: ExpansionTile(
                    tilePadding: const EdgeInsets.symmetric(horizontal: 4),
                    title: Text(
                      'Past requests (${past.length})',
                      style: Theme.of(context).textTheme.titleSmall?.copyWith(color: AppTheme.muted),
                    ),
                    children: [_list(past)],
                  ),
                ),
            ],
            // The large button only guides a new caregiver; after that, Add sits in the top bar.
            if (connected.isEmpty && pending.isEmpty) ...[
              const SizedBox(height: 18),
              FilledButton.icon(
                onPressed: _signingOut || _error?.status == 401 ? null : _addPatient,
                style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
                icon: const Icon(Icons.qr_code_scanner_rounded),
                label: const Text('Add a patient'),
              ),
            ],
            const SizedBox(height: 10),
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Icon(Icons.verified_user_outlined, size: 16, color: AppTheme.muted),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    'You only see what each person approves, and they can remove you at any time.',
                    style: Theme.of(context).textTheme.bodySmall?.copyWith(color: AppTheme.muted),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

/// One row of the menu: a teal icon and the label, in the app's style.
class _MenuRow extends StatelessWidget {
  const _MenuRow({required this.icon, required this.label});
  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) => Row(
    children: [
      Icon(icon, size: 22, color: AppTheme.tealDark),
      const SizedBox(width: 14),
      Flexible(
        child: Text(
          label,
          style: Theme.of(context).textTheme.bodyLarge?.copyWith(fontWeight: FontWeight.w600, color: AppTheme.ink),
        ),
      ),
    ],
  );
}
