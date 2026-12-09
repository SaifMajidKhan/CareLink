import 'package:flutter/material.dart';

import '../data/account_store.dart';
import '../data/api_client.dart';
import '../../core/theme/app_theme.dart';
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/care_empty_state.dart';
import '../widgets/care_notice.dart';
import 'schedule_form.dart';
import '../widgets/skeleton.dart';
import '../widgets/heart_refresh.dart';

enum _MedicineAction { important, endDate, stop, delete }

class ManageSchedulesScreen extends StatefulWidget {
  const ManageSchedulesScreen({
    super.key,
    required this.api,
    required this.patientId,
    this.onScan,
  });
  final ApiClient api;
  final String patientId;

  /// Opens the prescription scanner; the list reloads afterwards.
  final Future<void> Function()? onScan;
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
                    ? '${row['name']} is important. Your caregivers are alerted if a dose is not confirmed.'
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
      // Taller sheet that scrolls, so every option fits on small phones.
      isScrollControlled: true,
      builder: (sheet) => SafeArea(
        child: SingleChildScrollView(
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
      '${row['name']} stops after today. Your history is kept.',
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
    setState(() {
      _busy = true;
      _error = null;
    });
    String? refused;
    try {
      await widget.api.call('DELETE', '/schedules/${row['id']}');
      if (mounted) {
        ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text('${row['name']} deleted.')));
      }
    } on ApiFailure catch (failure) {
      if (failure.status == 409) {
        refused = failure.message;
      } else if (mounted) {
        setState(() => _error = failure.message);
      }
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
    if (!mounted) return;
    if (refused != null) {
      // It has dose records: keep the history and offer to stop it instead.
      final stop = await _confirm(
        '${row['name']} has dose records',
        'To keep your history, it can’t be deleted. Stop it instead? No more reminders after today, and it moves to Past medicines tomorrow.',
        'Stop taking',
      );
      if (stop && mounted) {
        await _run(
          () => widget.api.call('POST', '/schedules/${row['id']}/stop', {
            'end': dayKey(DateTime.now()),
          }),
          '${row['name']} stops after today. It moves to Past medicines tomorrow.',
        );
      }
      return;
    }
    await _load();
  }

  /// One medicine in two short lines: name, then dose · times · since.
  Widget _medicineCard(dynamic row) {
    final text = Theme.of(context).textTheme;
    final important = row['important'] == true;
    final active = _active(row);
    final times = [for (final time in row['times']) CareFormat.clock('$time')].join(', ');
    final since = CareFormat.date(DateTime.parse(row['start']));
    final dates = row['end'] == null
        ? 'since $since'
        : active && CareFormat.sameDay(DateTime.parse(row['end']), DateTime.now())
        ? 'last day today'
        : active
        ? 'until ${CareFormat.date(DateTime.parse(row['end']))}'
        : 'stopped ${CareFormat.date(DateTime.parse(row['end']))}';
    return CareCard(
      padding: const EdgeInsets.fromLTRB(12, 10, 4, 10),
      onTap: _busy ? null : () => _actions(row),
      child: Row(
        children: [
          Container(
            width: 42,
            height: 42,
            decoration: BoxDecoration(
              color: active ? const Color(0xFFE3F1EF) : const Color(0xFFEEF2F6),
              borderRadius: BorderRadius.circular(13),
            ),
            child: Icon(Icons.medication_rounded, color: active ? AppTheme.tealDark : AppTheme.muted, size: 22),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '${row['name']}',
                  style: text.titleMedium,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                const SizedBox(height: 2),
                Text(
                  '${row['instructions']}',
                  style: text.bodySmall,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
                const SizedBox(height: 4),
                Row(
                  children: [
                    const Icon(Icons.schedule_rounded, size: 15, color: AppTheme.teal),
                    const SizedBox(width: 4),
                    Flexible(
                      child: Text(
                        '$times · $dates',
                        style: text.bodySmall?.copyWith(color: AppTheme.tealDark, fontWeight: FontWeight.w600),
                        maxLines: 2,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ],
                ),
                if (row['timezone'] != 'Asia/Karachi')
                  Text(CareFormat.zone(row['timezone']), style: text.bodySmall),
              ],
            ),
          ),
          if (active)
            IconButton(
              key: ValueKey('important-${row['id']}'),
              tooltip: important
                  ? 'Important: caregivers are alerted. Tap to turn off.'
                  : 'Mark as important medicine',
              onPressed: _busy ? null : () => _setImportant(row, !important),
              icon: Icon(
                important ? Icons.star_rounded : Icons.star_outline_rounded,
                color: important ? const Color(0xFFD97706) : null,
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
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('My medicines'),
      actions: [
        IconButton.filledTonal(
          key: const ValueKey('add-medicine'),
          tooltip: 'Add a medicine',
          onPressed: _busy ? null : _add,
          style: IconButton.styleFrom(
            backgroundColor: const Color(0xFFE3F1EF),
            foregroundColor: AppTheme.tealDark,
          ),
          icon: const Icon(Icons.add_rounded),
        ),
        const SizedBox(width: 8),
      ],
    ),
    body: HeartRefresh(
      onRefresh: _load,
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 6, 16, 32),
        children: [
          if (_busy && _rows.isEmpty) const CardSkeleton(rows: 3, title: false),
          if (_error != null) ...[
            CareNotice(_error!, error: true),
            const SizedBox(height: 16),
          ],
          if (widget.onScan != null && _rows.isNotEmpty) ...[
            Material(
              color: const Color(0xFFE3F1EF),
              borderRadius: BorderRadius.circular(16),
              child: InkWell(
                key: const ValueKey('scan-more'),
                borderRadius: BorderRadius.circular(16),
                onTap: _busy
                    ? null
                    : () async {
                        await widget.onScan!();
                        if (mounted) await _load();
                      },
                child: const Padding(
                  padding: EdgeInsets.symmetric(horizontal: 14, vertical: 13),
                  child: Row(
                    children: [
                      Icon(Icons.document_scanner_outlined, color: AppTheme.tealDark),
                      SizedBox(width: 12),
                      Expanded(
                        child: Text(
                          'Scan a prescription to add more',
                          style: TextStyle(color: AppTheme.tealDark, fontWeight: FontWeight.w700),
                        ),
                      ),
                      Icon(Icons.chevron_right_rounded, color: AppTheme.tealDark),
                    ],
                  ),
                ),
              ),
            ),
            const SizedBox(height: 12),
          ],
          if (!_busy && _rows.isEmpty)
            CareEmptyState(
              icon: Icons.medication_outlined,
              title: 'Your medicines belong here',
              message: 'Add a medicine and the instructions you were given.',
              actionLabel: 'Add a medicine',
              onAction: _add,
            ),
          for (final row in _rows.where(_active)) ...[
            _medicineCard(row),
            const SizedBox(height: 10),
          ],
          if (_rows.any((row) => !_active(row)))
            ExpansionTile(
              key: const ValueKey('past-medicines'),
              tilePadding: const EdgeInsets.symmetric(horizontal: 4),
              title: Text('Past medicines (${_rows.where((row) => !_active(row)).length})'),
              subtitle: const Text('Stopped. Their dose history is kept.'),
              children: [
                for (final row in _rows.where((row) => !_active(row))) ...[
                  _medicineCard(row),
                  const SizedBox(height: 10),
                ],
              ],
            ),
          if (_rows.isNotEmpty) ...[
            const SizedBox(height: 8),
            Text(
              'Tap ⋮ to set an end date, stop or delete. Medicines with dose records can be stopped, not deleted, so your history stays. The star marks an important medicine.',
              style: Theme.of(context).textTheme.bodySmall?.copyWith(color: AppTheme.muted),
            ),
          ],
        ],
      ),
    ),
  );
}
