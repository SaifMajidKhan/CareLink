import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/account_store.dart';
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/care_empty_state.dart';
import '../widgets/care_notice.dart';
import '../widgets/health_colors.dart';
import 'reading_form.dart';
import '../widgets/skeleton.dart';
import '../widgets/heart_refresh.dart';

class ReadingsScreen extends StatefulWidget {
  const ReadingsScreen({super.key, required this.store});
  final AccountStore store;
  @override
  State<ReadingsScreen> createState() => _ReadingsScreenState();
}

class _ReadingsScreenState extends State<ReadingsScreen> {
  List<dynamic> _rows = [];
  String? _error, _updated;
  bool _busy = false;

  /// null for all, or 'blood_pressure' / 'glucose'.
  String? _kind;
  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _busy = true);
    String? error;
    try {
      final data = await widget.store.api.call(
        'GET',
        '/patients/${widget.store.userId}/readings',
      );
      await widget.store.cache('readings', data);
    } catch (failure) {
      error = failure.toString();
    }
    try {
      final cache = await widget.store.cached('readings');
      if (mounted) {
        // Newest measurement first, even when an older reading is added later.
        final rows = List<dynamic>.from(cache?['data'] ?? [])
          ..sort(
            (a, b) => '${b['measured_at']}'.compareTo('${a['measured_at']}'),
          );
        setState(() {
          _rows = rows;
          _updated = cache?['updated'];
          _error = error;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = 'The saved readings on this phone could not be loaded. Please try again.',
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _add() async {
    final saved = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => ReadingForm(api: widget.store.api)),
    );
    if (saved == true && mounted) await _load();
  }

  /// One compact line, like History: a coloured badge, the value, and the time.
  Widget _reading(dynamic row) {
    final text = Theme.of(context).textTheme;
    final pressure = row['kind'] == 'blood_pressure';
    final color = pressure ? HealthColors.pressure : HealthColors.sugar;
    final at = DateTime.tryParse('${row['measured_at']}')?.toLocal();
    final pulse = row['pulse'];
    return Padding(
      padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
      child: Row(
        children: [
          Container(
            width: 36,
            height: 36,
            decoration: BoxDecoration(color: color.tint, borderRadius: BorderRadius.circular(11)),
            child: Icon(
              pressure ? Icons.monitor_heart_outlined : Icons.water_drop_outlined,
              size: 19,
              color: color.main,
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text.rich(
                  TextSpan(
                    text: pressure
                        ? '${CareFormat.number(row['value'])}/${CareFormat.number(row['secondary'])}'
                        : CareFormat.number(row['value']),
                    style: text.titleMedium?.copyWith(fontWeight: FontWeight.w700),
                    children: [
                      TextSpan(
                        text: '  ${row['unit'] ?? ''}',
                        style: text.bodySmall?.copyWith(color: AppTheme.muted),
                      ),
                    ],
                  ),
                ),
                Text(
                  pressure
                      ? 'Blood pressure${pulse is num ? ' · pulse ${CareFormat.number(pulse)}' : ''}'
                      : 'Sugar',
                  style: text.bodySmall?.copyWith(color: color.main, fontWeight: FontWeight.w600),
                ),
              ],
            ),
          ),
          Text(at == null ? '' : CareFormat.time(at), style: text.bodySmall?.copyWith(color: AppTheme.muted)),
        ],
      ),
    );
  }

  String _dayLabel(DateTime day) {
    final today = DateUtils.dateOnly(DateTime.now());
    if (DateUtils.isSameDay(day, today)) return 'Today';
    if (DateUtils.isSameDay(day, today.subtract(const Duration(days: 1)))) return 'Yesterday';
    return '${CareFormat.weekday(day)} ${CareFormat.date(day)}';
  }

  @override
  Widget build(BuildContext context) {
    final rows = _rows
        .where((row) => _kind == null || row['kind'] == _kind)
        .toList();
    // Newest first, grouped under a heading per day.
    final groups = <DateTime, List<dynamic>>{};
    for (final row in rows) {
      final at = DateTime.tryParse('${row['measured_at']}')?.toLocal();
      if (at == null) continue;
      groups.putIfAbsent(DateUtils.dateOnly(at), () => []).add(row);
    }
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: const Text('Health readings')),
      body: HeartRefresh(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 100),
          children: [
            if (_busy && _rows.isEmpty) const CardSkeleton(rows: 4),
            if (_error != null) ...[
              const SizedBox(height: 8),
              CareNotice(_error!, error: true),
            ],
            if (_rows.isNotEmpty) ...[
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                children: [
                  for (final (kind, label) in const [
                    (null, 'All'),
                    ('blood_pressure', 'Blood pressure'),
                    ('glucose', 'Sugar'),
                  ])
                    ChoiceChip(
                      label: Text(label),
                      selected: _kind == kind,
                      showCheckmark: false,
                      onSelected: (_) => setState(() => _kind = kind),
                    ),
                ],
              ),
            ],
            if (!_busy && _rows.isEmpty && _error == null)
              CareEmptyState(
                icon: Icons.monitor_heart_outlined,
                title: 'A clearer picture starts here',
                message: 'Save a reading when you have one. The date, time and unit stay with your record.',
                actionLabel: 'Add a reading',
                onAction: _add,
              ),
            for (final entry in groups.entries) ...[
              Padding(
                padding: const EdgeInsets.fromLTRB(4, 16, 4, 6),
                child: Text(
                  _dayLabel(entry.key),
                  style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700),
                ),
              ),
              CareCard(
                padding: EdgeInsets.zero,
                child: Column(
                  children: [
                    for (var i = 0; i < entry.value.length; i++) ...[
                      if (i > 0) const Divider(height: 1),
                      _reading(entry.value[i]),
                    ],
                  ],
                ),
              ),
            ],
            if (_rows.isNotEmpty) ...[
              const SizedBox(height: 16),
              const CareNotice(
                'These are the values you recorded. Follow your healthcare professional’s advice about what they mean.',
              ),
              const SizedBox(height: 8),
              CareSyncLine(updated: _updated, busy: _busy),
            ],
          ],
        ),
      ),
      floatingActionButton: _rows.isEmpty
          ? null
          : FloatingActionButton.extended(
              onPressed: _add,
              icon: const Icon(Icons.add_rounded),
              label: const Text('Add reading'),
            ),
    );
  }
}
