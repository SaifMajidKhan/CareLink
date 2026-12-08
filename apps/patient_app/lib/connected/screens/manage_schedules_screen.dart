import 'package:flutter/material.dart';

import '../data/account_store.dart';
import '../data/api_client.dart';
import '../../core/theme/app_theme.dart';
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/care_empty_state.dart';
import '../widgets/care_notice.dart';
import 'schedule_form.dart';

enum _MedicineAction { important, endDate, stop, delete }

class ManageSchedulesScreen extends StatefulWidget {
  const ManageSchedulesScreen({
    super.key,
    required this.api,
    required this.patientId,
  });
  final ApiClient api;
  final String patientId;
  @override
  State<ManageSchedulesScreen> createState() => _ManageSchedulesScreenState();
}

class _ManageSchedulesScreenState extends State<ManageSchedulesScreen> {
  List<dynamic> _rows = [];
  bool _busy = false;
  String? _error;
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final data = await widget.api.call(
        'GET',
        '/patients/${widget.patientId}/schedules',
      );
      if (mounted) setState(() => _rows = data as List);
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _add() async {
    final saved = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => ScheduleForm(api: widget.api)),
    );
    if (saved == true && mounted) await _load();
  }

  Future<void> _end(dynamic row) async {
    final today = DateUtils.dateOnly(DateTime.now());
    final starts = DateTime.parse(row['start']);
    final first = starts.isAfter(today) ? starts : today;
    final last = row['end'] == null
        ? first.add(const Duration(days: 730))
        : DateTime.parse(row['end']);
    if (last.isBefore(first)) return;
    final date = await showDatePicker(
      context: context,
      initialDate: first,
      firstDate: first,
      lastDate: last,
      helpText: 'Last scheduled day',
    );
    if (date == null || !mounted) return;
    final accepted = await showDialog<bool>(
      context: context,
      builder: (dialog) => AlertDialog(
        title: const Text('Update the end date?'),
        content: Text(
          '${row['name']} will be scheduled through ${CareFormat.date(date, year: true)}. Your existing dose records stay unchanged.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialog, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialog, true),
            child: const Text('Save end date'),
          ),
        ],
      ),
    );
    if (accepted != true || !mounted) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.api.call('POST', '/schedules/${row['id']}/stop', {
        'end': dayKey(date),
      });
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
    if (mounted && _error == null) await _load();
  }

  Future<void> _setImportant(dynamic row, bool value) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.api.call('POST', '/schedules/${row['id']}/important', {
        'important': value,
      });
      if (mounted) {
        ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(
            SnackBar(
              content: Text(
                value
                    ? '${row['name']} is important. Your caregivers will be alerted if a dose is not confirmed.'
                    : '${row['name']} is no longer marked important.',
              ),
            ),
          );
      }
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
    if (mounted && _error == null) await _load();
  }

  bool _active(dynamic row) =>
      row['end'] == null ||
      !DateTime.parse(row['end']).isBefore(DateUtils.dateOnly(DateTime.now()));

  /// Actions in a bottom sheet, the way Instagram and Facebook show "⋯" menus.
  Future<void> _actions(dynamic row) async {
    final active = _active(row);
    final important = row['important'] == true;
    final action = await showModalBottomSheet<_MedicineAction>(
      context: context,
      showDragHandle: true,
      builder: (sheet) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
              child: Text(
                '${row['name']}',
                style: Theme.of(sheet).textTheme.titleLarge,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ),
            ListTile(
              leading: Icon(important ? Icons.star_rounded : Icons.star_outline_rounded,
                  color: const Color(0xFFD97706)),
              title: Text(important ? 'Remove from important' : 'Mark as important'),
              subtitle: const Text('Approved caregivers are alerted if a dose is not confirmed.'),
              onTap: () => Navigator.pop(sheet, _MedicineAction.important),
            ),
            if (active) ...[
              ListTile(
                leading: const Icon(Icons.event_available_outlined),
                title: const Text('Set an end date'),
                onTap: () => Navigator.pop(sheet, _MedicineAction.endDate),
              ),
              ListTile(
                key: const ValueKey('medicine-stop'),
                leading: const Icon(Icons.stop_circle_outlined),
                title: const Text('Stop taking from today'),
                subtitle: const Text('Your dose history is kept.'),
                onTap: () => Navigator.pop(sheet, _MedicineAction.stop),
              ),
            ],
            const Divider(),
            ListTile(
              key: const ValueKey('medicine-delete'),
              leading: const Icon(Icons.delete_outline_rounded, color: AppTheme.danger),
              title: const Text('Delete medicine', style: TextStyle(color: AppTheme.danger)),
              subtitle: const Text('Only for a medicine added by mistake.'),
              onTap: () => Navigator.pop(sheet, _MedicineAction.delete),
            ),
            const SizedBox(height: 8),
          ],
        ),
      ),
    );
    if (!mounted || action == null) return;
    switch (action) {
      case _MedicineAction.important:
        await _setImportant(row, !important);
      case _MedicineAction.endDate:
        await _end(row);
      case _MedicineAction.stop:
        await _stopToday(row);
      case _MedicineAction.delete:
        await _delete(row);
    }
  }

  Future<bool> _confirm(String title, String message, String action, {bool danger = false}) async =>
      await showDialog<bool>(
        context: context,
        builder: (dialog) => AlertDialog(
          title: Text(title),
          content: Text(message),
          actions: [
            TextButton(onPressed: () => Navigator.pop(dialog, false), child: const Text('Cancel')),
            FilledButton(
              style: danger ? FilledButton.styleFrom(backgroundColor: AppTheme.danger) : null,
              onPressed: () => Navigator.pop(dialog, true),
              child: Text(action),
            ),
          ],
        ),
      ) ==
      true;

  Future<void> _run(Future<void> Function() request, String done) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await request();
      if (mounted) {
        ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text(done)));
      }
    } on ApiFailure catch (failure) {
      if (mounted) setState(() => _error = failure.message);
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
    if (mounted) await _load();
  }

  Future<void> _stopToday(dynamic row) async {
    if (!await _confirm(
      'Stop ${row['name']}?',
      'No more reminders after today. Your dose history is kept.',
      'Stop taking',
    )) {
      return;
    }
    await _run(
      () => widget.api.call('POST', '/schedules/${row['id']}/stop', {
        'end': dayKey(DateTime.now()),
      }),
      '${row['name']} stopped. Your history is kept.',
    );
  }

  Future<void> _delete(dynamic row) async {
    if (!await _confirm(
      'Delete ${row['name']}?',
      'Use this only if it was added by mistake. If you have taken it, choose Stop taking instead so your history is kept.',
      'Delete',
      danger: true,
    )) {
      return;
    }
    await _run(
      () => widget.api.call('DELETE', '/schedules/${row['id']}'),
      '${row['name']} deleted.',
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('My medicines'),
      actions: [
        IconButton(
          tooltip: 'Refresh schedules',
          onPressed: _busy ? null : _load,
          icon: const Icon(Icons.refresh_rounded),
        ),
      ],
    ),
    body: RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 10, 16, 100),
        children: [
          if (_busy) const LinearProgressIndicator(),
          if (_error != null) ...[
            CareNotice(_error!, error: true),
            const SizedBox(height: 16),
          ],
          if (!_busy && _rows.isEmpty)
            CareEmptyState(
              icon: Icons.medication_outlined,
              title: 'Your medicines belong here',
              message: 'Add a medicine and the instructions you were given.',
              actionLabel: 'Add a medicine',
              onAction: _add,
            ),
          for (final row in _rows) ...[
            CareCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          row['name'],
                          style: Theme.of(context).textTheme.titleLarge,
                        ),
                      ),
                      IconButton(
                        key: ValueKey('important-${row['id']}'),
                        tooltip: row['important'] == true
                            ? 'Important: caregivers are alerted. Tap to turn off.'
                            : 'Mark as important medicine',
                        onPressed: _busy
                            ? null
                            : () => _setImportant(row, row['important'] != true),
                        icon: Icon(
                          row['important'] == true
                              ? Icons.star_rounded
                              : Icons.star_outline_rounded,
                          color: row['important'] == true
                              ? const Color(0xFFD97706)
                              : null,
                        ),
                      ),
                      IconButton(
                        key: ValueKey('more-${row['id']}'),
                        tooltip: 'More options',
                        onPressed: _busy ? null : () => _actions(row),
                        icon: const Icon(Icons.more_vert_rounded),
                      ),
                    ],
                  ),
                  if (row['important'] == true)
                    Text(
                      'Important · caregivers are alerted if a dose is not confirmed',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  const SizedBox(height: 8),
                  Text(row['instructions']),
                  const SizedBox(height: 16),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      for (final time in row['times'])
                        Chip(label: Text(CareFormat.clock(time))),
                    ],
                  ),
                  const SizedBox(height: 10),
                  if (row['timezone'] != 'Asia/Karachi')
                    Text(
                      CareFormat.zone(row['timezone']),
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  Text(
                    'From ${CareFormat.date(DateTime.parse(row['start']), year: true)}${row['end'] == null ? ' · Ongoing' : ' to ${CareFormat.date(DateTime.parse(row['end']), year: true)}'}',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ),
            ),
            const SizedBox(height: 14),
          ],
        ],
      ),
    ),
    floatingActionButton: _rows.isEmpty
        ? null
        : FloatingActionButton.extended(
            onPressed: _add,
            icon: const Icon(Icons.add_rounded),
            label: const Text('Add medicine'),
          ),
  );
}
