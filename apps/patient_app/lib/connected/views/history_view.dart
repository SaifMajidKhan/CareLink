import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/account_store.dart' show dayKey;
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import '../widgets/health_colors.dart';
import '../widgets/skeleton.dart';

enum _Filter { all, medicines, readings }

/// History: a week strip to pick a day, then that day's medicines and
/// readings in time order, with the same round status ticks as Today.
class HistoryView extends StatefulWidget {
  const HistoryView({
    super.key,
    required this.date,
    required this.doses,
    required this.onDate,
    required this.onCalendar,
    required this.onDoseDetails,
    this.allDoses = const [],
    this.readings = const [],
    this.onReadings,
    this.updated,
    this.busy = false,
    this.now,
  });

  /// The chosen day and its doses.
  final DateTime date;
  final List<Map<String, dynamic>> doses;

  /// Every downloaded dose (for the week dots) and reading.
  final List<Map<String, dynamic>> allDoses, readings;
  final ValueChanged<DateTime> onDate;
  final VoidCallback onCalendar;
  final ValueChanged<Map<String, dynamic>> onDoseDetails;
  final VoidCallback? onReadings;
  final String? updated;
  final bool busy;
  final DateTime? now;

  @override
  State<HistoryView> createState() => _HistoryViewState();
}

class _Row {
  const _Row(this.at, this.child);
  final DateTime at;
  final Widget child;
}

class _HistoryViewState extends State<HistoryView> {
  _Filter _filter = _Filter.all;

  DateTime get _today => DateUtils.dateOnly(widget.now ?? DateTime.now());

  String _dayTitle(DateTime day) {
    final label = '${CareFormat.weekday(day)} ${CareFormat.date(day)}';
    if (DateUtils.isSameDay(day, _today)) return 'Today · $label';
    if (DateUtils.isSameDay(day, _today.subtract(const Duration(days: 1)))) {
      return 'Yesterday · $label';
    }
    return label;
  }

  /// Dot under each day: all taken, something missed, or nothing due.
  Color? _dot(DateTime day) {
    final key = dayKey(day);
    final rows = widget.allDoses.where((d) => d['day'] == key).toList();
    if (rows.isEmpty) return null;
    final now = widget.now ?? DateTime.now();
    var due = 0, taken = 0;
    for (final dose in rows) {
      final at = DateTime.tryParse('${dose['scheduled_at']}')?.toLocal();
      if (at != null && at.isAfter(now) && dose['report'] == null) continue;
      due++;
      final report = dose['report'];
      if (report is Map && report['outcome'] == 'taken') taken++;
    }
    if (due == 0) return const Color(0xFFC8D3D1);
    if (taken == due) return AppTheme.tealDark;
    if (DateUtils.isSameDay(day, _today)) return const Color(0xFF99D5CC);
    return const Color(0xFFD9A441);
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final earliest = _today.subtract(const Duration(days: 30));
    // The week shown ends on the chosen day (or 3 days after it), never after today.
    var end = DateUtils.dateOnly(widget.date).add(const Duration(days: 3));
    if (end.isAfter(_today)) end = _today;
    final week = [for (var i = 6; i >= 0; i--) end.subtract(Duration(days: i))];
    final dayReadings = widget.readings.where((r) {
      final at = DateTime.tryParse('${r['measured_at']}')?.toLocal();
      return at != null && DateUtils.isSameDay(at, widget.date);
    }).toList();
    final taken = widget.doses.where((d) {
      final report = d['report'];
      return report is Map && report['outcome'] == 'taken';
    }).length;

    final rows = <_Row>[
      if (_filter != _Filter.readings)
        for (final dose in widget.doses)
          _Row(
            DateTime.tryParse('${dose['scheduled_at']}')?.toLocal() ?? widget.date,
            _DoseLine(dose: dose, now: widget.now, onTap: () => widget.onDoseDetails(dose)),
          ),
      if (_filter != _Filter.medicines)
        for (final reading in dayReadings)
          _Row(
            DateTime.tryParse('${reading['measured_at']}')?.toLocal() ?? widget.date,
            _ReadingLine(reading: reading, onTap: widget.onReadings),
          ),
    ]..sort((a, b) => a.at.compareTo(b.at));

    return ListView(
      key: const PageStorageKey('patient-history'),
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 20),
      children: [
        Row(
          children: [
            Expanded(
              child: Semantics(
                header: true,
                child: Text('History', style: text.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
              ),
            ),
            IconButton(
              tooltip: 'Choose a date',
              onPressed: widget.onCalendar,
              icon: const Icon(Icons.calendar_month_outlined),
            ),
          ],
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            for (final (filter, label) in const [
              (_Filter.all, 'All'),
              (_Filter.medicines, 'Medicines'),
              (_Filter.readings, 'Readings'),
            ])
              ChoiceChip(
                key: ValueKey('history-filter-${filter.name}'),
                label: Text(label),
                selected: _filter == filter,
                showCheckmark: false,
                onSelected: (_) => setState(() => _filter = filter),
              ),
          ],
        ),
        const SizedBox(height: 12),
        CareCard(
          key: const ValueKey('history-week'),
          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 8),
          child: Row(
            children: [
              for (final day in week)
                Expanded(
                  child: _DayButton(
                    day: day,
                    selected: DateUtils.isSameDay(day, widget.date),
                    dot: _dot(day),
                    onTap: day.isBefore(earliest) ? null : () => widget.onDate(day),
                  ),
                ),
            ],
          ),
        ),
        const SizedBox(height: 14),
        if (widget.busy && widget.updated == null)
          const CardSkeleton(rows: 4, title: false, leading: false)
        else
        CareCard(
          key: const ValueKey('history-day'),
          padding: EdgeInsets.zero,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(14, 12, 14, 8),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Expanded(
                      child: Text(
                        _dayTitle(widget.date),
                        style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700),
                      ),
                    ),
                    if (widget.doses.isNotEmpty)
                      Text(
                        '$taken of ${widget.doses.length} taken',
                        style: text.bodySmall?.copyWith(color: AppTheme.muted),
                      ),
                  ],
                ),
              ),
              if (rows.isEmpty)
                Padding(
                  padding: const EdgeInsets.fromLTRB(14, 4, 14, 14),
                  child: Text(
                    widget.busy && widget.updated == null
                        ? 'Loading your history…'
                        : widget.updated == null
                        ? 'No history downloaded yet.'
                        : _filter == _Filter.readings
                        ? 'No readings on this day.'
                        : 'Nothing recorded on this day.',
                    style: text.bodyMedium?.copyWith(color: AppTheme.muted),
                  ),
                )
              else
                for (final row in rows)
                  DecoratedBox(
                    decoration: const BoxDecoration(
                      border: Border(top: BorderSide(color: Color(0xFFEEF2F1))),
                    ),
                    child: row.child,
                  ),
            ],
          ),
        ),
        const SizedBox(height: 10),
        CareSyncLine(updated: widget.updated, busy: widget.busy),
      ],
    );
  }
}

class _DayButton extends StatelessWidget {
  const _DayButton({required this.day, required this.selected, this.dot, this.onTap});
  final DateTime day;
  final bool selected;
  final Color? dot;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Semantics(
      button: true,
      selected: selected,
      label: '${CareFormat.weekday(day)} ${CareFormat.date(day)}',
      child: ExcludeSemantics(
        child: InkWell(
          borderRadius: BorderRadius.circular(12),
          onTap: onTap,
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 150),
            margin: const EdgeInsets.symmetric(horizontal: 2),
            padding: const EdgeInsets.symmetric(vertical: 6),
            decoration: BoxDecoration(
              color: selected ? AppTheme.tealSoft : Colors.transparent,
              borderRadius: BorderRadius.circular(12),
            ),
            child: Column(
              children: [
                Text(
                  CareFormat.weekday(day).substring(0, 2),
                  style: text.labelSmall?.copyWith(color: AppTheme.muted),
                ),
                const SizedBox(height: 2),
                Text(
                  '${day.day}',
                  style: text.titleSmall?.copyWith(
                    fontWeight: FontWeight.w700,
                    color: onTap == null ? AppTheme.muted : null,
                  ),
                ),
                const SizedBox(height: 4),
                Container(
                  width: 8,
                  height: 8,
                  decoration: BoxDecoration(color: dot ?? Colors.transparent, shape: BoxShape.circle),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// One line: a status circle or icon, a title and status, and a time.
class _Line extends StatelessWidget {
  const _Line({
    required this.badge,
    required this.title,
    required this.status,
    required this.color,
    required this.time,
    this.onTap,
  });
  final Widget badge;
  final String title, status, time;
  final Color color;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 9, 14, 9),
        child: Row(
          children: [
            badge,
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title, maxLines: 2, overflow: TextOverflow.ellipsis, style: text.bodyLarge?.copyWith(fontWeight: FontWeight.w600)),
                  Text(status, maxLines: 2, overflow: TextOverflow.ellipsis, style: text.bodySmall?.copyWith(color: color, fontWeight: FontWeight.w600)),
                ],
              ),
            ),
            const SizedBox(width: 8),
            Text(time, style: text.bodySmall?.copyWith(color: AppTheme.muted)),
          ],
        ),
      ),
    );
  }
}

class _DoseLine extends StatelessWidget {
  const _DoseLine({required this.dose, required this.onTap, this.now});
  final Map<String, dynamic> dose;
  final VoidCallback onTap;
  final DateTime? now;

  @override
  Widget build(BuildContext context) {
    final report = dose['report'];
    final outcome = report is Map ? report['outcome'] : null;
    final scheduled = DateTime.tryParse('${dose['scheduled_at']}')?.toLocal();
    final takenAt = report is Map ? DateTime.tryParse('${report['taken_at'] ?? ''}')?.toLocal() : null;
    final reason = report is Map ? '${report['reason'] ?? ''}'.trim() : '';
    const amber = Color(0xFFB45309), grey = Color(0xFF94A3B8);
    final (String status, Color color, IconData icon, bool filled) = dose['upload_error'] != null
        ? ('Upload problem: tap to review', AppTheme.danger, Icons.priority_high_rounded, false)
        : dose['pending'] == true
        ? ('Saved on this phone—waiting to upload', amber, Icons.check_rounded, false)
        : outcome == 'taken'
        ? ('Taken', AppTheme.teal, Icons.check_rounded, true)
        : outcome == 'skipped'
        ? (reason.isEmpty ? 'Skipped' : 'Skipped · $reason', amber, Icons.remove_rounded, false)
        : scheduled != null && scheduled.isAfter(now ?? DateTime.now())
        ? ('Upcoming', AppTheme.muted, Icons.schedule_rounded, false)
        : ('Not recorded', grey, Icons.more_horiz_rounded, false);
    final time = takenAt ?? scheduled;
    return _Line(
      badge: Container(
        width: 30,
        height: 30,
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          color: filled ? AppTheme.teal : Colors.white,
          border: Border.all(color: filled ? AppTheme.teal : color, width: 2),
        ),
        child: Icon(icon, size: 16, color: filled ? Colors.white : color),
      ),
      title: '${dose['name']}',
      status: status,
      color: color,
      time: time == null ? '' : CareFormat.time(time),
      onTap: onTap,
    );
  }
}

class _ReadingLine extends StatelessWidget {
  const _ReadingLine({required this.reading, this.onTap});
  final Map<String, dynamic> reading;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final pressure = reading['kind'] == 'blood_pressure';
    final color = pressure ? HealthColors.pressure : HealthColors.sugar;
    final at = DateTime.tryParse('${reading['measured_at']}')?.toLocal();
    final pulse = reading['pulse'];
    return _Line(
      badge: Container(
        width: 30,
        height: 30,
        decoration: BoxDecoration(color: color.tint, borderRadius: BorderRadius.circular(9)),
        child: Icon(
          pressure ? Icons.monitor_heart_outlined : Icons.water_drop_outlined,
          size: 17,
          color: color.main,
        ),
      ),
      title: pressure
          ? '${CareFormat.number(reading['value'])}/${CareFormat.number(reading['secondary'])} mmHg'
          : '${CareFormat.number(reading['value'])} ${reading['unit'] ?? 'mg/dL'}',
      status: pressure
          ? 'Blood pressure${pulse is num ? ' · pulse ${CareFormat.number(pulse)}' : ''}'
          : 'Sugar',
      color: color.main,
      time: at == null ? '' : CareFormat.time(at),
      onTap: onTap,
    );
  }
}
