import 'dart:async';
import 'dart:convert';
import 'dart:io' show Platform;

import 'package:flutter/material.dart';

import '../data/account_store.dart';
import '../data/api_client.dart';
import '../data/reminders.dart';
import 'report_form.dart';
import 'schedule_form.dart';
import 'prescription_scan_screen.dart';
import 'reading_form.dart';
import 'readings_screen.dart';
import 'reports_screen.dart';
import 'activity_screen.dart';
import '../data/health_source.dart';
import '../data/privacy_consent.dart';
import 'care_screen.dart';
import 'care_identity_screen.dart';
import 'edit_profile_screen.dart';
import 'manage_schedules_screen.dart';
import 'privacy_policy_screen.dart';
import 'welcome_screen.dart';
import 'delete_account_screen.dart';
import '../views/today_view.dart';
import '../views/history_view.dart';
import '../views/profile_view.dart';
import '../views/health_view.dart';
import '../widgets/risk_card.dart';
import '../widgets/care_notice.dart';
import '../widgets/connected_dose_card.dart';
import '../../core/theme/app_theme.dart';
import '../utils/care_format.dart';
import '../widgets/heart_refresh.dart';
import '../widgets/profile_photo.dart';

enum _DoseAction { record, resolveUpload, snooze }

class Dashboard extends StatefulWidget {
  const Dashboard({
    super.key,
    required this.store,
    required this.user,
    required this.onLogout,
    required this.onRenew,
    this.onProfileChanged,
    this.firstRun = false,
  });
  final AccountStore store;
  final Map<String, dynamic> user;
  final Future<void> Function() onLogout;
  final Future<void> Function(BuildContext) onRenew;
  final Future<void> Function(Map<String, dynamic>)? onProfileChanged;

  /// Just signed up: offer "Add your medicines" once.
  final bool firstRun;
  @override
  State<Dashboard> createState() => _DashboardState();
}

class _DashboardState extends State<Dashboard> with WidgetsBindingObserver {
  final reminders = Reminders();
  List<Map<String, dynamic>> _doses = [];
  int _tab = 0, _pendingCount = 0;
  late Map<String, dynamic> _profileData;
  bool _busy = false, _remindersEnabled = false;

  /// "Help improve CareLink" (anonymous records for training), from Settings.
  bool _research = false;

  /// Shown on Today and Health; loaded in the background.
  List<Map<String, dynamic>> _readings = [];
  List<String> _caregivers = [];

  /// Caregivers waiting for this patient's approval: (connection id, name).
  List<(String, String)> _requests = [];
  int? _steps, _heartRate;
  DateTime? _heartAt;
  DateTime? _extrasAt;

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
    if (widget.firstRun) {
      WidgetsBinding.instance.addPostFrameCallback((_) => _welcome());
    }
    reminders.onAction = (payload, action) async {
      final dose = Map<String, dynamic>.from(jsonDecode(payload));
      if (dose['type'] == 'care_request') {
        // "New care request" notification: open My care team to review it.
        if (mounted) await _care();
        return;
      }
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
      unawaited(_loadResearch());
      unawaited(_refreshMe());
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

  /// The last refresh could not reach the internet; cleared on the next success.
  bool _offline = false;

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
    var expired = false, offline = false;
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
      } else if (e.isOffline) {
        offline = true; // A slim grey line; saved data stays on screen.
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
          _offline = offline;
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
    final extras = _extrasAt;
    if (extras == null || DateTime.now().difference(extras) > const Duration(minutes: 5)) {
      unawaited(_loadExtras());
    } else {
      unawaited(_checkConnections());
    }
  }

  /// Caregivers and care requests. Runs with every refresh (about once a
  /// minute while CareLink is open) and pops up a notification once for each
  /// new request.
  Future<void> _checkConnections() async {
    try {
      final rows = await store.api.call('GET', '/connections');
      if (rows is! List || !mounted) return;
      final mine = [
        for (final row in rows.whereType<Map>())
          if (row['patient'] == store.userId) row,
      ];
      final requests = [
        for (final row in mine)
          if (row['state'] == 'pending') ('${row['id']}', '${row['caregiver_name'] ?? 'A caregiver'}'),
      ];
      setState(() {
        _caregivers = [
          for (final row in mine)
            if (row['state'] == 'active') '${row['caregiver_name']}',
        ];
        _requests = requests;
      });
      final seen = <String>{
        for (final id in ((await store.cached('notified_requests'))?['data'] as List? ?? const [])) '$id',
      };
      final fresh = requests.where((r) => !seen.contains(r.$1)).toList();
      if (fresh.isEmpty) return;
      try {
        await reminders.permission();
      } catch (_) {
        // The card on Today still shows the request.
      }
      for (final (id, name) in fresh) {
        try {
          await reminders.careRequest(id, name);
        } catch (_) {
          // The card on Today still shows the request.
        }
      }
      await store.cache('notified_requests', [...seen, for (final r in fresh) r.$1]);
    } catch (_) {
      // Offline: the care team card keeps its last state.
    }
  }

  /// Readings, caregivers and today's steps for the Today and Health tabs.
  /// Each part is optional: a failure just leaves that part empty.
  Future<void> _loadExtras() async {
    _extrasAt = DateTime.now();
    try {
      final data = await store.api.call('GET', '/patients/${store.userId}/readings');
      await store.cache('readings', data);
    } catch (_) {
      // Use the copy saved on this phone.
    }
    try {
      final cached = await store.cached('readings');
      final rows = (cached?['data'] as List? ?? const [])
          .whereType<Map>()
          .map((row) => Map<String, dynamic>.from(row))
          .toList();
      if (mounted) setState(() => _readings = rows);
    } catch (_) {
      // Readings stay as they were.
    }
    await _checkConnections();
    if (!Platform.isAndroid) return;
    try {
      final source = HealthConnectSource();
      if (await source.isConnected()) {
        final now = DateTime.now();
        final midnight = DateTime(now.year, now.month, now.day);
        final steps = await source.steps(midnight, now);
        if (mounted) setState(() => _steps = steps);
        // Latest heart rate in the last day, if a watch or phone saved one.
        final samples = await source.samples(now.subtract(const Duration(days: 1)), now);
        final hearts = samples.where((s) => s.kind == 'heart_rate').toList()
          ..sort((a, b) => b.at.compareTo(a.at));
        if (hearts.isNotEmpty && mounted) {
          setState(() {
            _heartRate = hearts.first.value.round();
            _heartAt = hearts.first.at.toLocal();
          });
        }
      }
    } catch (_) {
      // Steps show "Tap to connect".
    }
  }

  /// One tap on "I took it": records the dose as taken now, without a form.
  /// A dose that already has a report opens its details instead.
  Future<void> _quickTake(Map<String, dynamic> dose) async {
    if (dose['report'] != null || dose['pending'] == true) {
      await _doseDetails(dose);
      return;
    }
    try {
      final now = DateTime.now().toUtc().toIso8601String();
      await store.queue(dose['key'], {
        'request_id': requestId(),
        'schedule_id': dose['schedule_id'],
        'day': dose['day'],
        'time': dose['time'],
        'outcome': 'taken',
        'taken_at': now,
        'recorded_at': now,
        'approximate': false,
        'expected_version': 0,
        'reason': '',
      });
      try {
        await reminders.cancel(dose['key']);
      } catch (_) {
        // The report is saved even if the notification could not be removed.
      }
      if (mounted) {
        ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text('${dose['name'] ?? 'Dose'} recorded as taken')));
      }
    } catch (error) {
      if (mounted) setState(() => _message = error.toString());
    }
    if (mounted) await _refresh();
  }

  Future<void> _addReading(String kind) async {
    await Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => ReadingForm(api: store.api, initialKind: kind)),
    );
    if (mounted) await _loadExtras();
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

  Future<void> _welcome() async {
    if (!mounted) return;
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (page) => SetupFirstMedScreen(
          onScan: () {
            Navigator.pop(page);
            _scanPrescription();
          },
          onType: () {
            Navigator.pop(page);
            _addSchedule();
          },
        ),
      ),
    );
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

  /// The latest name, condition and photo version from the server.
  Future<void> _refreshMe() async {
    try {
      final me = await store.api.call('GET', '/me');
      if (me is Map && me['id'] == store.userId && mounted) {
        setState(() => _profileData = {..._profileData, ...Map<String, dynamic>.from(me)});
      }
    } catch (_) {
      // Offline: keep the saved profile.
    }
  }

  PhotoRef get _photo => PhotoRef(store.api, store.userId, _profileData['photo'] as String?);

  Future<void> _editProfile() async {
    final result = await Navigator.push<Map<String, dynamic>>(
      context,
      MaterialPageRoute(
        builder: (_) =>
            EditProfileScreen(api: store.api, profile: _profileData),
      ),
    );
    // A photo is saved straight away, even when the form is left without saving.
    if (result == null) {
      await _refreshMe();
      return;
    }
    if (!mounted) return;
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

  Future<void> _loadResearch() async {
    // Records the first-launch agreement on this account, then shows the switch.
    await PrivacyConsent.sync(store.api, store.userId);
    final value = await PrivacyConsent.research(store.api);
    if (mounted) setState(() => _research = value);
  }

  Future<void> _setResearch(bool value) async {
    final before = _research;
    setState(() => _research = value);
    try {
      final saved = await PrivacyConsent.setResearch(store.api, store.userId, value);
      if (mounted) setState(() => _research = saved);
    } on ApiFailure catch (failure) {
      if (!mounted) return;
      setState(() => _research = before);
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            failure.isOffline
                ? 'You are offline. Try again when connected.'
                : 'This setting could not be changed right now. Please try again later.',
          ),
        ),
      );
    }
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
    if (mounted) await _loadExtras();
  }

  Future<void> _openReadings() async {
    await Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => ReadingsScreen(store: store)),
    );
    if (mounted) await _loadExtras();
  }

  Future<void> _reports() async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => ReportsScreen(
          store: store,
          doses: _doses,
          patientName: '${_profileData['name'] ?? ''}',
          condition: '${_profileData['condition'] ?? ''}',
        ),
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
            ManageSchedulesScreen(
              api: store.api,
              patientId: store.userId,
              onScan: _scanPrescription,
            ),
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

  /// Reminders on Profile: turn on, refresh or turn off, in a small sheet.
  Future<void> _reminderOptions() async {
    final choice = await showModalBottomSheet<String>(
      context: context,
      showDragHandle: true,
      builder: (sheet) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                _remindersEnabled ? 'Reminders are on' : 'Reminders are off',
                style: Theme.of(sheet).textTheme.titleLarge,
              ),
              const SizedBox(height: 6),
              Text(
                'CareLink reminds you at each medicine time, up to 7 days ahead. Your schedule is never changed.',
                style: Theme.of(sheet).textTheme.bodyMedium,
              ),
              const SizedBox(height: 16),
              FilledButton.icon(
                key: const ValueKey('reminders-on'),
                onPressed: () => Navigator.pop(sheet, 'on'),
                icon: const Icon(Icons.notifications_active_outlined),
                label: Text(_remindersEnabled ? 'Refresh reminders' : 'Turn on reminders'),
              ),
              if (_remindersEnabled) ...[
                const SizedBox(height: 8),
                OutlinedButton.icon(
                  key: const ValueKey('reminders-off'),
                  onPressed: () => Navigator.pop(sheet, 'off'),
                  icon: const Icon(Icons.notifications_off_outlined),
                  label: const Text('Turn off reminders'),
                ),
              ],
            ],
          ),
        ),
      ),
    );
    if (!mounted) return;
    if (choice == 'on') await _enable();
    if (choice == 'off') await _disableReminders();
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
        allDoses: _doses,
        readings: _readings,
        onReadings: _openReadings,
      ),
      2 => HealthView(
        readings: _readings,
        steps: _steps,
        heartRate: _heartRate,
        heartAt: _heartAt,
        onBloodPressure: () => _addReading('blood_pressure'),
        onSugar: () => _addReading('glucose'),
        onActivity: _activity,
        onReadings: _openReadings,
        onReports: _reports,
        loading: _busy && _updated == null,
      ),
      3 => ProfileView(
        user: _profileData,
        remindersOn: _remindersEnabled,
        caregivers: _caregivers,
        onEdit: _editProfile,
        onIdentity: _identity,
        onCare: _care,
        onManage: _manageSchedules,
        onReports: _reports,
        onReminders: _reminderOptions,
        onHealthConnect: _activity,
        onPrivacy: () => Navigator.push(
          context,
          MaterialPageRoute(builder: (_) => const PrivacyPolicyScreen()),
        ),
        onSignOut: _logout,
        onDelete: _deleteAccount,
        research: _research,
        onResearch: _setResearch,
        photo: _photo,
      ),
      _ => TodayView(
        photo: _photo,
        requests: [for (final r in _requests) r.$2],
        unavailable: _updated == null && _message != null,
        onRetry: _refresh,
        name: '${_profileData['name']}',
        doses: visible,
        allDoses: _doses,
        onDoseDetails: _doseDetails,
        onTake: _quickTake,
        onSkip: (dose) => _record(dose, 'skipped'),
        onSnooze: _remindersEnabled ? _snooze : null,
        onRecord: (dose) => _record(dose),
        onConflict: _conflict,
        onProfile: () => setState(() => _tab = 3),
        onBloodPressure: () => _addReading('blood_pressure'),
        onSugar: () => _addReading('glucose'),
        onSteps: _activity,
        onHealth: () => setState(() => _tab = 2),
        onReports: _reports,
        onCare: _care,
        onIdentity: _identity,
        readings: _readings,
        steps: _steps,
        caregivers: _caregivers,
        riskLine: RiskLine(api: store.api, patientId: store.userId, onTap: _reports),
        updated: _updated,
        pending: _pendingCount,
        busy: _busy,
        onAdd: _addSchedule,
        onScan: _scanPrescription,
        onHistory: () => setState(() => _tab = 1),
      ),
    };
    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
        children: [
          if (_offline && !_signInExpired)
            Padding(
              key: const ValueKey('offline-line'),
              padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
              child: Semantics(
                liveRegion: true,
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
                  decoration: BoxDecoration(
                    color: const Color(0xFFEEF2F5),
                    borderRadius: BorderRadius.circular(99),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.cloud_off_rounded, size: 16, color: AppTheme.muted),
                      const SizedBox(width: 8),
                      Flexible(
                        child: Text(
                          'Offline · showing saved data',
                          style: Theme.of(context).textTheme.bodySmall?.copyWith(
                            color: AppTheme.muted,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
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
            child: HeartRefresh(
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
      ),
      bottomNavigationBar: DecoratedBox(
        decoration: const BoxDecoration(
          color: Colors.white,
          border: Border(top: BorderSide(color: AppTheme.border)),
        ),
        child: NavigationBar(
          height: MediaQuery.textScalerOf(context).scale(14) > 19 ? 88 : 68,
          backgroundColor: Colors.white,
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
              icon: Icon(Icons.monitor_heart_outlined),
              selectedIcon: Icon(Icons.monitor_heart_rounded),
              label: 'Health',
            ),
            NavigationDestination(
              icon: Icon(Icons.person_outline_rounded),
              selectedIcon: Icon(Icons.person_rounded),
              label: 'Profile',
            ),
          ],
        ),
      ),
    );
  }
}
