import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/health_colors.dart';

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
  });

  /// Readings downloaded to the phone, any order.
  final List<Map<String, dynamic>> readings;
  final int? steps, heartRate;
  final DateTime? heartAt;
  final VoidCallback onBloodPressure, onSugar, onActivity, onReadings, onReports;

  List<Map<String, dynamic>> _of(String kind) {
    final rows = readings.where((r) => r['kind'] == kind).toList();
    rows.sort((a, b) => '${b['measured_at']}'.compareTo('${a['measured_at']}'));
    return rows;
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
        _ReadingCard(
          key: const ValueKey('health-bp'),
          color: HealthColors.pressure,
          icon: Icons.monitor_heart_outlined,
          label: 'Blood pressure',
          value: bp.isEmpty ? null : '${CareFormat.number(bp.first['value'])}/${CareFormat.number(bp.first['secondary'])}',
          unit: 'mmHg',
          detail: bp.isEmpty
              ? 'No readings yet. Tap + Blood pressure to add one.'
              : '${bp.first['pulse'] is num ? 'Pulse ${CareFormat.number(bp.first['pulse'])} · ' : ''}${stamp(bp.first)}',
          trend: [for (final r in bp.take(7).toList().reversed) (num.tryParse('${r['value']}') ?? 0).toDouble()],
          onTap: onReadings,
        ),
        const SizedBox(height: 10),
        _ReadingCard(
          key: const ValueKey('health-sugar'),
          color: HealthColors.sugar,
          icon: Icons.water_drop_outlined,
          label: 'Sugar',
          value: sugar.isEmpty ? null : CareFormat.number(sugar.first['value']),
          unit: sugar.isEmpty ? 'mg/dL' : '${sugar.first['unit']}',
          detail: sugar.isEmpty ? 'No readings yet. Tap + Sugar to add one.' : stamp(sugar.first),
          trend: [for (final r in sugar.take(7).toList().reversed) (num.tryParse('${r['value']}') ?? 0).toDouble()],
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

class _ReadingCard extends StatelessWidget {
  const _ReadingCard({
    super.key,
    required this.color,
    required this.icon,
    required this.label,
    required this.value,
    required this.unit,
    required this.detail,
    required this.trend,
    required this.onTap,
  });
  final HealthColor color;
  final IconData icon;
  final String label, unit, detail;
  final String? value;
  final List<double> trend;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final top = trend.isEmpty ? 1.0 : trend.reduce((a, b) => a > b ? a : b);
    return CareCard(
      padding: const EdgeInsets.all(14),
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              _Badge(color: color, icon: icon),
              const SizedBox(width: 10),
              Expanded(child: Text(label, style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700))),
              const Icon(Icons.chevron_right_rounded, color: AppTheme.muted),
            ],
          ),
          const SizedBox(height: 8),
          if (value != null)
            Text.rich(
              TextSpan(
                text: value,
                style: text.headlineMedium?.copyWith(fontWeight: FontWeight.w700),
                children: [TextSpan(text: '  $unit', style: text.bodyMedium?.copyWith(color: AppTheme.muted))],
              ),
            ),
          Text(detail, style: text.bodySmall?.copyWith(color: AppTheme.muted)),
          if (trend.length > 1) ...[
            const SizedBox(height: 10),
            ExcludeSemantics(
              child: SizedBox(
                height: 40,
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    for (var i = 0; i < trend.length; i++)
                      Expanded(
                        child: Padding(
                          padding: const EdgeInsets.symmetric(horizontal: 2.5),
                          child: FractionallySizedBox(
                            heightFactor: top <= 0 ? 0.1 : (trend[i] / top).clamp(0.1, 1.0),
                            alignment: Alignment.bottomCenter,
                            child: Container(
                              decoration: BoxDecoration(
                                color: i == trend.length - 1 ? color.main : const Color(0xFFDDE5E8),
                                borderRadius: BorderRadius.circular(4),
                              ),
                            ),
                          ),
                        ),
                      ),
                  ],
                ),
              ),
            ),
          ],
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
