import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/health_colors.dart';
import '../widgets/skeleton.dart';

/// The Health tab: blood pressure, sugar, steps and reports in one place.
class HealthView extends StatelessWidget {
  const HealthView({
    super.key,
    required this.readings,
    required this.onBloodPressure,
    required this.onSugar,
    required this.onActivity,
    required this.onReadings,
    required this.onReports,
    this.steps,
    this.heartRate,
    this.heartAt,
    this.loading = false,
  });

  /// Readings downloaded to the phone, any order.
  final List<Map<String, dynamic>> readings;
  final int? steps, heartRate;
  final DateTime? heartAt;

  /// First load: show grey shapes instead of "No readings yet".
  final bool loading;
  final VoidCallback onBloodPressure, onSugar, onActivity, onReadings, onReports;

  List<Map<String, dynamic>> _of(String kind) {
    final rows = readings.where((r) => r['kind'] == kind).toList();
    rows.sort((a, b) => '${b['measured_at']}'.compareTo('${a['measured_at']}'));
    return rows;
  }

  /// The latest reading of each of the last 7 days (today last); null when
  /// that day has none. [rows] must be newest first.
  static List<Map<String, dynamic>?> week(List<Map<String, dynamic>> rows, DateTime now) {
    final today = DateTime(now.year, now.month, now.day);
    final days = List<Map<String, dynamic>?>.filled(7, null);
    for (final row in rows) {
      final at = DateTime.tryParse('${row['measured_at']}')?.toLocal();
      if (at == null || num.tryParse('${row['value']}') == null) continue;
      final ago = today.difference(DateTime(at.year, at.month, at.day)).inDays;
      if (ago < 0 || ago > 6) continue;
      days[6 - ago] ??= row;
    }
    return days;
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final bp = _of('blood_pressure'), sugar = _of('glucose');
    String stamp(Map<String, dynamic> row) => CareFormat.stamp('${row['measured_at']}');
    return ListView(
      key: const PageStorageKey('patient-health'),
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 20),
      children: [
        Semantics(
          header: true,
          child: Text('Health', style: text.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(child: _AddButton(label: 'Blood pressure', color: HealthColors.pressure, onTap: onBloodPressure)),
            const SizedBox(width: 10),
            Expanded(child: _AddButton(label: 'Sugar', color: HealthColors.sugar, onTap: onSugar)),
          ],
        ),
        const SizedBox(height: 14),
        if (loading) const HealthSkeleton(),
        if (!loading) ...[
        _ReadingCard(
          key: const ValueKey('health-bp'),
          color: HealthColors.pressure,
          icon: Icons.monitor_heart_outlined,
          label: 'Blood pressure',
          latest: bp.isEmpty ? null : bp.first,
          unit: (_) => 'mmHg',
          value: (r) => '${CareFormat.number(r['value'])}/${CareFormat.number(r['secondary'])}',
          detail: (r) => '${r['pulse'] is num ? 'Pulse ${CareFormat.number(r['pulse'])} · ' : ''}${stamp(r)}',
          empty: 'No readings yet. Tap + Blood pressure to add one.',
          week: week(bp, DateTime.now()),
          onTap: onReadings,
        ),
        const SizedBox(height: 10),
        _ReadingCard(
          key: const ValueKey('health-sugar'),
          color: HealthColors.sugar,
          icon: Icons.water_drop_outlined,
          label: 'Sugar',
          latest: sugar.isEmpty ? null : sugar.first,
          unit: (r) => '${r['unit'] ?? 'mg/dL'}',
          value: (r) => CareFormat.number(r['value']),
          detail: stamp,
          empty: 'No readings yet. Tap + Sugar to add one.',
          week: week(sugar, DateTime.now()),
          onTap: onReadings,
        ),
        const SizedBox(height: 10),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: _SmallCard(
                key: const ValueKey('health-steps'),
                color: HealthColors.steps,
                icon: Icons.directions_walk_rounded,
                label: 'Steps',
                value: steps == null ? 'Connect' : CareFormat.count(steps!),
                action: steps == null,
                detail: steps == null ? 'Turn on Health Connect to see steps' : 'Goal 6,000',
                progress: steps == null ? null : (steps! / 6000).clamp(0.0, 1.0),
                onTap: onActivity,
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: _SmallCard(
                key: const ValueKey('health-heart'),
                color: HealthColors.heart,
                icon: Icons.favorite_border_rounded,
                label: 'Heart rate',
                value: heartRate == null ? (steps == null ? 'Connect' : '—') : '$heartRate bpm',
                action: heartRate == null && steps == null,
                detail: heartRate == null
                    ? 'From your watch or phone'
                    : heartAt == null
                    ? 'Latest'
                    : 'Latest · ${CareFormat.time(heartAt!)}',
                onTap: onActivity,
              ),
            ),
          ],
        ),
        ],
        const SizedBox(height: 10),
        CareCard(
          key: const ValueKey('health-reports'),
          padding: const EdgeInsets.all(14),
          onTap: onReports,
          child: Row(
            children: [
              _Badge(color: HealthColors.reports, icon: Icons.insights_rounded),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Reports', style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
                    Text('7 and 30 days · share with your doctor', style: text.bodySmall?.copyWith(color: AppTheme.muted)),
                  ],
                ),
              ),
              const Icon(Icons.chevron_right_rounded, color: AppTheme.muted),
            ],
          ),
        ),
        const SizedBox(height: 8),
        Row(
          children: [
            const Icon(Icons.link_rounded, size: 15, color: AppTheme.muted),
            const SizedBox(width: 6),
            Expanded(
              child: Text(
                'Steps and heart rate come from Health Connect',
                style: text.bodySmall?.copyWith(color: AppTheme.muted),
              ),
            ),
          ],
        ),
        const SizedBox(height: 2),
        Align(
          alignment: Alignment.centerLeft,
          child: TextButton.icon(
            onPressed: onReadings,
            icon: const Icon(Icons.list_alt_rounded),
            label: const Text('All readings'),
          ),
        ),
      ],
    );
  }
}

class _AddButton extends StatelessWidget {
  const _AddButton({required this.label, required this.color, required this.onTap});
  final String label;
  final HealthColor color;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => OutlinedButton.icon(
    style: OutlinedButton.styleFrom(
      backgroundColor: Colors.white,
      foregroundColor: AppTheme.ink,
      side: const BorderSide(color: AppTheme.border),
      minimumSize: const Size.fromHeight(48),
      textStyle: const TextStyle(fontWeight: FontWeight.w700),
    ),
    onPressed: onTap,
    icon: Icon(Icons.add_rounded, color: color.main),
    label: Text(label),
  );
}

class _Badge extends StatelessWidget {
  const _Badge({required this.color, required this.icon});
  final HealthColor color;
  final IconData icon;

  @override
  Widget build(BuildContext context) => Container(
    width: 40,
    height: 40,
    decoration: BoxDecoration(color: color.tint, borderRadius: BorderRadius.circular(13)),
    child: Icon(icon, color: color.main, size: 22),
  );
}

class _ReadingCard extends StatefulWidget {
  const _ReadingCard({
    super.key,
    required this.color,
    required this.icon,
    required this.label,
    required this.latest,
    required this.unit,
    required this.value,
    required this.detail,
    required this.empty,
    required this.week,
    required this.onTap,
  });
  final HealthColor color;
  final IconData icon;
  final String label, empty;
  final Map<String, dynamic>? latest;
  final String Function(Map<String, dynamic>) unit, value, detail;
  final List<Map<String, dynamic>?> week;
  final VoidCallback onTap;

  @override
  State<_ReadingCard> createState() => _ReadingCardState();
}

class _ReadingCardState extends State<_ReadingCard> {
  /// The candle the user tapped; null shows the latest reading.
  int? _picked;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final picked = _picked == null ? null : widget.week[_picked!];
    final shown = picked ?? widget.latest;
    // The highlighted candle: the tapped one, or the day of the latest reading.
    final lit = _picked ?? widget.week.lastIndexWhere((day) => day != null);
    return CareCard(
      padding: const EdgeInsets.all(14),
      onTap: widget.onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              _Badge(color: widget.color, icon: widget.icon),
              const SizedBox(width: 10),
              Expanded(child: Text(widget.label, style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700))),
              const Icon(Icons.chevron_right_rounded, color: AppTheme.muted),
            ],
          ),
          const SizedBox(height: 8),
          if (shown != null)
            Text.rich(
              TextSpan(
                text: widget.value(shown),
                style: text.headlineMedium?.copyWith(fontWeight: FontWeight.w700),
                children: [TextSpan(text: '  ${widget.unit(shown)}', style: text.bodyMedium?.copyWith(color: AppTheme.muted))],
              ),
            ),
          Text(
            shown == null ? widget.empty : widget.detail(shown),
            style: text.bodySmall?.copyWith(color: AppTheme.muted),
          ),
          const SizedBox(height: 12),
          _WeekCandles(
            week: widget.week,
            color: widget.color,
            lit: lit < 0 ? null : lit,
            onPick: (i) => setState(() => _picked = _picked == i ? null : i),
          ),
        ],
      ),
    );
  }
}

/// Seven candles, one per day (oldest left, today right). The highlighted day
/// is dark, the others light; days without a reading stay as a low grey stub.
/// Tapping a day with a reading shows it above.
class _WeekCandles extends StatelessWidget {
  const _WeekCandles({required this.week, required this.color, required this.lit, required this.onPick});
  final List<Map<String, dynamic>?> week;
  final HealthColor color;
  final int? lit;
  final ValueChanged<int> onPick;

  @override
  Widget build(BuildContext context) {
    final values = [for (final day in week) day == null ? null : num.tryParse('${day['value']}')?.toDouble()];
    final known = values.whereType<double>().toList();
    final low = known.isEmpty ? 0.0 : known.reduce((a, b) => a < b ? a : b);
    final high = known.isEmpty ? 0.0 : known.reduce((a, b) => a > b ? a : b);
    const stub = 6.0, tallest = 40.0, shortest = 18.0;
    double heightOf(double v) =>
        high == low ? tallest * 0.7 : shortest + (tallest - shortest) * (v - low) / (high - low);
    return SizedBox(
      key: const ValueKey('week-candles'),
      height: tallest,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          for (var i = 0; i < 7; i++)
            Expanded(
              child: Semantics(
                button: values[i] != null,
                label: values[i] == null ? 'No reading' : 'Show this day',
                child: GestureDetector(
                  key: ValueKey('candle-$i'),
                  behavior: HitTestBehavior.opaque,
                  onTap: values[i] == null ? null : () => onPick(i),
                  child: Align(
                    alignment: Alignment.bottomCenter,
                    child: AnimatedContainer(
                      duration: const Duration(milliseconds: 200),
                      margin: const EdgeInsets.symmetric(horizontal: 3),
                      height: values[i] == null ? stub : heightOf(values[i]!),
                      decoration: BoxDecoration(
                        color: values[i] == null
                            ? const Color(0xFFEEF2F5)
                            : i == lit
                            ? color.main
                            : color.main.withValues(alpha: 0.28),
                        borderRadius: BorderRadius.circular(6),
                      ),
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _SmallCard extends StatelessWidget {
  const _SmallCard({
    super.key,
    required this.color,
    required this.icon,
    required this.label,
    required this.value,
    required this.detail,
    required this.onTap,
    this.progress,
    this.action = false,
  });
  final HealthColor color;
  final IconData icon;
  final String label, value, detail;
  final double? progress;
  final VoidCallback onTap;

  /// The value is a call to action, like "Connect".
  final bool action;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return CareCard(
      padding: const EdgeInsets.all(14),
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 30,
                height: 30,
                decoration: BoxDecoration(color: color.tint, borderRadius: BorderRadius.circular(10)),
                child: Icon(icon, size: 17, color: color.main),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(
              value,
              style: text.headlineSmall?.copyWith(
                fontWeight: FontWeight.w700,
                color: action ? AppTheme.tealDark : null,
              ),
            ),
          ),
          if (progress != null) ...[
            const SizedBox(height: 6),
            ClipRRect(
              borderRadius: BorderRadius.circular(3),
              child: LinearProgressIndicator(value: progress, minHeight: 6, color: color.main, backgroundColor: color.tint),
            ),
          ],
          const SizedBox(height: 6),
          Text(detail, maxLines: 2, overflow: TextOverflow.ellipsis, style: text.bodySmall?.copyWith(color: AppTheme.muted)),
        ],
      ),
    );
  }
}
