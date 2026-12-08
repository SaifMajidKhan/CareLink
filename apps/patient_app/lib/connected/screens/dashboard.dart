import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';

import '../data/account_store.dart';
import '../data/api_client.dart';
import '../data/reminders.dart';
import 'report_form.dart';
import 'schedule_form.dart';
import 'prescription_scan_screen.dart';
import 'readings_screen.dart';
import 'reports_screen.dart';
import 'activity_screen.dart';
import '../data/health_source.dart';
import 'care_screen.dart';
import 'care_identity_screen.dart';
import 'edit_profile_screen.dart';
import 'manage_schedules_screen.dart';
import 'patient_settings_screen.dart';
import 'delete_account_screen.dart';
import '../views/today_view.dart';
import '../views/history_view.dart';
import '../views/profile_view.dart';
import '../widgets/carelink_brand.dart';
import '../widgets/care_notice.dart';
import '../widgets/connected_dose_card.dart';
import '../../core/theme/app_theme.dart';
import '../utils/care_format.dart';

enum _DoseAction { record, resolveUpload, snooze }

class Dashboard extends StatefulWidget {
  const Dashboard({
    super.key,
    required this.store,
    required this.user,
    required this.onLogout,
    required this.onRenew,
    this.onProfileChanged,
  });
  final AccountStore store;
  final Map<String, dynamic> user;
  final Future<void> Function() onLogout;
  final Future<void> Function(BuildContext) onRenew;
  final Future<void> Function(Map<String, dynamic>)? onProfileChanged;
  @override
  State<Dashboard> createState() => _DashboardState();
}

class _DashboardState extends State<Dashboard> with WidgetsBindingObserver {
  final reminders = Reminders();
  List<Map<String, dynamic>> _doses = [];
  int _tab = 0, _pendingCount = 0;
  late Map<String, dynamic> _profileData;
  bool _busy = false, _remindersEnabled = false;

  /// The 30-day sign-in has expired: Today shows a "Sign in again" banner.
  bool _signInExpired = false;
  String? _message, _updated;
  DateTime _historyDate = DateUtils.dateOnly(DateTime.now());
  Timer? _retry;
  AccountStore get store => widget.store;
  @override
  void initState() {
    super.initState();
    _profileData = Map<String, dynamic>.from(widget.user);
    WidgetsBinding.instance.addObserver(this);
    reminders.onAction = (payload, action) async {
      final dose = Map<String, dynamic>.from(jsonDecode(payload));
      if (dose['account'] != store.scope) return;
      await _refresh();
      if (!mounted) return;
      final matches = _doses.where((d) => d['key'] == dose['key']);
      if (matches.isEmpty) return;
      final current = matches.first;
      if (current['report'] != null || current['pending'] == true) return;
      if (action == 'snooze') {
        await reminders.snooze(current);
      } else {
        await _record(
          current,
          action == 'taken' || action == 'skipped' ? action : null,
        );
      }
    };
    _start();
    _retry = Timer.periodic(const Duration(seconds: 60), (_) => _refresh());
  }

  Future<void> _start() async {
    try {
      final settings = await store.cached('reminders');
      _remindersEnabled = settings?['data'] == true;
      await reminders.initialize();
      await _refresh();
      await reminders.handleLaunch();
    } catch (_) {
      if (mounted) {
        setState(
          () => _message =
              'Reminders could not be restored. Open Settings → Refresh reminders.',
        );
      }
    }
  }

  @override
  void didUpdateWidget(covariant Dashboard oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.user != widget.user) {
      _profileData = Map<String, dynamic>.from(widget.user);
    }
  }

  @override
  void dispose() {
    _retry?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _refresh();
  }

  bool _refreshAgain = false;

  Future<void> _refresh() async {
    if (_busy) {
      // A refresh is already running (for example the 60-second timer).
      // Run once more afterwards so a report saved meanwhile appears.
      _refreshAgain = true;
      return;
    }
    if (!mounted) return;
    setState(() => _busy = true);
    String? message;
    var expired = false;
    final start = dayKey(DateTime.now().subtract(const Duration(days: 30)));
    final end = dayKey(DateTime.now().add(const Duration(days: 7)));
    try {
      await store.sync();
      final data = await store.api.call(
        'GET',
        '/patients/${store.userId}/doses?start=$start&end=$end',
      );
      await store.cache('doses', data);
    } on ApiFailure catch (e) {
      if (e.status == 401) {
        expired = true; // Shown as a banner with a button, not as an error.
      } else {
        message = e.toString();
      }
    } catch (e) {
      message = e.toString();
    }
    try {
      final cached = await store.cached('doses');
      final pending = await store.pending();
      final rows = (cached?['data'] as List? ?? [])
          .map((d) => Map<String, dynamic>.from(d))
          .toList();
      for (final dose in rows) {
        dose['account'] = store.scope;
        final queued = pending.where((p) => p['key'] == dose['key']);
        if (queued.isNotEmpty) {
          dose['server_report'] = dose['report'];
          dose['report'] = queued.first['body'];
          dose['pending'] = true;
          dose['upload_error'] = queued.first['error'];
          dose['status'] = queued.first['body']['outcome'];
        } else {
          final ack = await store.cached('report:${dose['key']}');
          if (ack != null &&
              (dose['report'] == null ||
                  (ack['data']['version'] as int) >
                      (dose['report']['version'] as int))) {
            dose['report'] = ack['data'];
            dose['status'] = ack['data']['outcome'];
          }
        }
      }
      if (_remindersEnabled) {
        await reminders.schedule(rows);
      }
      if (mounted) {
        setState(() {
          _doses = rows;
          _pendingCount = pending.length;
          _updated = cached?['updated'];
          _message = message;
          _signInExpired = expired;
        });
      }
    } catch (e) {
      if (mounted) {
        setState(() => _message = 'Phone storage could not be loaded: $e');
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
    if (_refreshAgain && mounted) {
      _refreshAgain = false;
      await _refresh();
    }
  }

  Future<void> _record(Map<String, dynamic> dose, [String? initial]) async {
    final saved = await Navigator.push<String>(
      context,
      MaterialPageRoute(
        builder: (_) => ReportForm(
          dose: dose,
          store: store,
          initialOutcome: initial,
          afterSave: () async {
            try {
              await reminders.cancel(dose['key']);
            } catch (_) {
              /* Report remains safely queued if notification cancellation fails. */
            }
          },
        ),
      ),
    );
    if (mounted && saved != null) {
      final label = saved == 'taken' ? 'taken' : 'skipped';
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(
          SnackBar(content: Text('Saved: ${dose['name'] ?? 'Dose'} $label')),
        );
    }
    if (mounted) await _refresh();
  }

  Future<void> _scanPrescription() async {
    final added = await Navigator.push<int>(
      context,
      MaterialPageRoute(builder: (_) => PrescriptionScanScreen(api: store.api)),
    );
    if (!mounted) return;
    if (added != null && added > 0) {
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(
          SnackBar(
            content: Text(
              'Added $added ${added == 1 ? 'medicine' : 'medicines'} from your prescription',
            ),
          ),
        );
    }
    await _refresh();
  }

  Future<void> _addSchedule() async {
    await Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => ScheduleForm(api: store.api)),
    );
    if (mounted) await _refresh();
  }

  Future<void> _enable() async {
    try {
      final allowed = await reminders.permission();
      if (!allowed) {
        if (mounted) {
          setState(
            () => _message =
                'Notifications are turned off for CareLink. Open Android Settings → Apps → CareLink → Notifications to allow them, then try again.',
          );
        }
        return;
      }
      if (!mounted) return;
      setState(() => _remindersEnabled = true);
      await store.cache('reminders', true);
      await _refresh();
      if (mounted) {
        setState(
          () => _message = 'Reminders scheduled for the next 7 days. Open CareLink regularly to renew them. Android may delay delivery.',
        );
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _message = 'Reminders could not be set up. Please try again.',
        );
      }
    }
  }

  Future<void> _disableReminders() async {
    try {
      await reminders.cancelAll();
      await store.cache('reminders', false);
      if (!mounted) return;
      setState(() {
        _remindersEnabled = false;
        _message = 'Reminders are off. Your schedule is unchanged.';
      });
    } catch (_) {
      if (mounted) {
        setState(
          () => _message = 'Reminders could not be turned off. Please try again.',
        );
      }
    }
  }

  Future<void> _editProfile() async {
    final result = await Navigator.push<Map<String, dynamic>>(
      context,
      MaterialPageRoute(
        builder: (_) =>
            EditProfileScreen(api: store.api, profile: _profileData),
      ),
    );
    if (result == null || !mounted) return;
    setState(() => _profileData = result);
    try {
      await widget.onProfileChanged?.call(result);
    } catch (_) {
      if (mounted) {
        setState(
          () => _message = 'Your profile was saved online. This phone could not remember the updated details yet.',
        );
      }
    }
  }

  Future<void> _logout() async {
    if ((await store.pending()).isNotEmpty) {
      if (mounted) {
        setState(
          () => _message =
              'Upload or resolve pending reports before signing out.',
        );
      }
      return;
    }
    if (!mounted) return;
    final yes = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Sign out?'),
        content: const Text(
          'This clears downloaded account records and reminders from this phone. Uploaded records stay on the server.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(c, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(c, true),
            child: const Text('Sign out'),
          ),
        ],
      ),
    );
    if (yes != true) return;
    try {
      await store.api.call('POST', '/auth/logout');
    } on ApiFailure {
      // Remote revocation is best-effort; confirmed local sign-out must work offline.
      // The pending-report guard above still protects unsent records.
    }
    try {
      await reminders.cancelAll();
      await store.clear();
      await widget.onLogout();
    } catch (e) {
      if (mounted) setState(() => _message = e.toString());
    }
  }

  Future<void> _renewSignIn() async {
    await widget.onRenew(context);
    if (mounted) await _refresh();
  }

  Future<void> _deleteAccount() async {
    final deleted = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => DeleteAccountScreen(
          api: store.api,
          pendingReports: _pendingCount,
          onSignOutInstead: _logout,
        ),
      ),
    );
    if (deleted != true) return;
    try {
      await reminders.cancelAll();
      await store.clear();
    } catch (_) {
      // The account is already deleted on the server; finish signing out.
    }
    await widget.onLogout();
  }

  Future<void> _conflict(Map<String, dynamic> dose) async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(
        title: const Text('Review upload problem'),
        content: SelectableText(
          'On this phone: ${_describe(dose['report'])}\n\nLast downloaded server report: ${_describe(dose['server_report'])}\n\n${dose['upload_error']}\n\nDiscarding removes only this unsent local version. Refresh first to check the latest server record.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(c, false),
            child: const Text('Keep local report'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(c, true),
            child: const Text('Discard local version'),
          ),
        ],
      ),
    );
    if (yes == true) {
      await store.discardConflict(dose['key']);
      await _refresh();
    }
  }

  String _describe(dynamic report) => report == null
      ? 'No report available'
      : '${report['outcome']}\nRecorded: ${CareFormat.stamp(report['recorded_at'])}${report['taken_at'] == null ? '' : '\nTaken: ${CareFormat.stamp(report['taken_at'])}'}';

  Future<void> _identity() async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => CareIdentityScreen(
          patientId: store.userId,
          name: '${_profileData['name']}',
        ),
      ),
    );
  }

  Future<void> _care() async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => CareScreen(
          api: store.api,
          patientId: store.userId,
          name: '${_profileData['name']}',
        ),
      ),
    );
  }

  Future<void> _readings() async {
    await Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => ReadingsScreen(store: store)),
    );
  }

  Future<void> _reports() async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => ReportsScreen(store: store, doses: _doses),
      ),
    );
  }

  Future<void> _activity() async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => ActivityScreen(source: HealthConnectSource()),
      ),
    );
  }

  Future<void> _manageSchedules() async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) =>
            ManageSchedulesScreen(api: store.api, patientId: store.userId),
      ),
    );
    if (mounted) await _refresh();
  }

  Future<void> _snooze(Map<String, dynamic> dose) async {
    try {
      await reminders.snooze(dose);
      if (mounted) {
        setState(
          () => _message =
              'Reminder snoozed for 10 minutes. Your schedule is unchanged.',
        );
      }
    } catch (error) {
      if (mounted) setState(() => _message = error.toString());
    }
  }

  Future<void> _pickHistoryDate() async {
    final today = DateUtils.dateOnly(DateTime.now());
    final picked = await showDatePicker(
      context: context,
      initialDate: _historyDate,
      firstDate: DateTime(today.year, today.month, today.day - 30),
      lastDate: today,
      helpText: 'Choose a day',
    );
    if (picked != null && mounted) setState(() => _historyDate = picked);
  }

  Future<void> _settings() async {
    final action = await Navigator.push<PatientSettingsAction>(
      context,
      MaterialPageRoute(
        builder: (_) => PatientSettingsScreen(
          remindersEnabled: _remindersEnabled,
          updated: _updated,
          pending: _pendingCount,
        ),
      ),
    );
    if (!mounted) return;
    switch (action) {
      case PatientSettingsAction.reminders:
        await _enable();
      case PatientSettingsAction.remindersOff:
        await _disableReminders();
      case PatientSettingsAction.reconnect:
        await widget.onRenew(context);
      case PatientSettingsAction.signOut:
        await _logout();
      case PatientSettingsAction.deleteAccount:
        await _deleteAccount();
      case null:
        break;
    }
  }

  Future<void> _doseDetails(Map<String, dynamic> dose) async {
    final action = await Navigator.push<_DoseAction>(
      context,
      MaterialPageRoute(
        builder: (page) => Scaffold(
          appBar: AppBar(title: const Text('Dose details')),
          body: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              ConnectedDoseCard(
                dose: dose,
                onRecord: () => Navigator.pop(page, _DoseAction.record),
                onConflict: () =>
                    Navigator.pop(page, _DoseAction.resolveUpload),
                onSnooze: _remindersEnabled
                    ? () => Navigator.pop(page, _DoseAction.snooze)
                    : null,
              ),
            ],
          ),
        ),
      ),
    );
    if (!mounted || action == null) return;
    final current = _doses
        .where((row) => row['key'] == dose['key'])
        .firstOrNull;
    if (current == null) return;
    switch (action) {
      case _DoseAction.record:
        if (current['pending'] != true) await _record(current);
      case _DoseAction.resolveUpload:
        if (current['upload_error'] != null) await _conflict(current);
      case _DoseAction.snooze:
        if (current['report'] == null) await _snooze(current);
    }
  }

  Widget _card(Map<String, dynamic> dose) => ConnectedDoseCard(
    dose: dose,
    onRecord: () => _record(dose),
    onConflict: () => _conflict(dose),
    onSnooze: _remindersEnabled ? () => _snooze(dose) : null,
  );

  @override
  Widget build(BuildContext context) {
    final day = dayKey(_tab == 1 ? _historyDate : DateTime.now());
    final visible = _doses
        .where(
          (dose) => _tab == 0
              ? dayKey(DateTime.parse(dose['scheduled_at']).toLocal()) == day
              : dose['day'] == day,
        )
        .toList();
    final view = switch (_tab) {
      1 => HistoryView(
        date: _historyDate,
        doses: visible,
        onDoseDetails: _doseDetails,
        updated: _updated,
        busy: _busy,
        onCalendar: _pickHistoryDate,
        onDate: (date) => setState(() => _historyDate = date),
      ),
      2 => ProfileView(
        user: _profileData,
        onEdit: _editProfile,
        onIdentity: _identity,
        onCare: _care,
        onReadings: _readings,
        onReports: _reports,
        onActivity: _activity,
        onManage: _manageSchedules,
        onSettings: _settings,
      ),
      _ => TodayView(
        unavailable: _updated == null && _message != null,
        onRetry: _refresh,
        name: '${_profileData['name']}',
        doses: visible,
        doseBuilder: _card,
        onDoseDetails: _doseDetails,
        updated: _updated,
        pending: _pendingCount,
        busy: _busy,
        onAdd: _addSchedule,
        onScan: _scanPrescription,
      ),
    };
    return Scaffold(
      appBar: AppBar(
        title: const CareLinkBrand(compact: true),
        toolbarHeight: 56,
        actions: [
          Container(
            margin: const EdgeInsets.fromLTRB(0, 4, 12, 4),
            decoration: BoxDecoration(
              color: Colors.white,
              borderRadius: BorderRadius.circular(15),
              border: Border.all(color: AppTheme.border),
            ),
            child: IconButton(
              tooltip: 'Refresh updates',
              onPressed: _busy ? null : _refresh,
              icon: const Icon(Icons.sync_rounded, color: AppTheme.teal),
            ),
          ),
        ],
      ),
      body: Column(
        children: [
          if (_busy) const LinearProgressIndicator(minHeight: 2),
          if (_signInExpired)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
              child: const CareNotice(
                'Please sign in again to keep your records uploading. Nothing on this phone is lost.',
                warning: true,
                icon: Icons.lock_clock_outlined,
              ),
            ),
          if (_signInExpired)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 6, 16, 0),
              child: FilledButton.icon(
                key: const ValueKey('sign-in-again'),
                onPressed: _renewSignIn,
                icon: const Icon(Icons.login_rounded),
                label: const Text('Sign in again'),
              ),
            ),
          if (_message != null)
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 0),
              child: CareNotice(
                _message!,
                warning: true,
                onDismiss: () => setState(() => _message = null),
              ),
            ),
          Expanded(
            child: RefreshIndicator(
              onRefresh: _refresh,
              child: AnimatedSwitcher(
                duration: Duration(
                  milliseconds: MediaQuery.disableAnimationsOf(context)
                      ? 0
                      : 180,
                ),
                child: KeyedSubtree(key: ValueKey(_tab), child: view),
              ),
            ),
          ),
        ],
      ),
      bottomNavigationBar: SafeArea(
        top: false,
        minimum: const EdgeInsets.fromLTRB(12, 4, 12, 6),
        child: DecoratedBox(
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(24),
            border: Border.all(color: AppTheme.border),
            boxShadow: const [
              BoxShadow(
                color: Color(0x080F172A),
                blurRadius: 20,
                offset: Offset(0, 6),
              ),
            ],
          ),
          child: ClipRRect(
            borderRadius: BorderRadius.circular(24),
            child: NavigationBar(
              height: MediaQuery.textScalerOf(context).scale(14) > 19 ? 92 : 68,
              selectedIndex: _tab,
              onDestinationSelected: (index) => setState(() => _tab = index),
              destinations: const [
                NavigationDestination(
                  icon: Icon(Icons.home_outlined),
                  selectedIcon: Icon(Icons.home_rounded),
                  label: 'Today',
                ),
                NavigationDestination(
                  icon: Icon(Icons.history_outlined),
                  selectedIcon: Icon(Icons.history_rounded),
                  label: 'History',
                ),
                NavigationDestination(
                  icon: Icon(Icons.person_outline_rounded),
                  selectedIcon: Icon(Icons.person_rounded),
                  label: 'Profile',
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
