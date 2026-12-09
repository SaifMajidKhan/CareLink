import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../../core/theme/app_theme.dart';
import '../data/account_store.dart';
import '../models/care_report.dart';
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import '../widgets/report_charts.dart';
import '../widgets/risk_card.dart';

/// Adherence and reading trends for the last 7 or 30 days.
///
/// Built from the doses and readings already downloaded to the phone, so it
/// also works offline. Nothing here is a diagnosis.
class ReportsScreen extends StatefulWidget {
  const ReportsScreen({
    super.key,
    required this.store,
    required this.doses,
    this.today,
  });
  final AccountStore store;
  final List<Map<String, dynamic>> doses;
  final DateTime? today;

  @override
  State<ReportsScreen> createState() => _ReportsScreenState();
}

class _ReportsScreenState extends State<ReportsScreen> {
  int _days = 7;
  List<dynamic> _readings = [];
  bool _loading = true;
  String? _readingsError;

  DateTime get _today => widget.today ?? DateTime.now();

  @override
  void initState() {
    super.initState();
    _loadReadings();
  }

  Future<void> _loadReadings() async {
    // Show the saved copy first, then try the server.
    await _useCachedReadings();
    String? error;
    try {
      final data = await widget.store.api.call(
        'GET',
        '/patients/${widget.store.userId}/readings',
      );
      await widget.store.cache('readings', data);
      await _useCachedReadings();
    } catch (_) {
      error = 'Readings could not be updated. Showing the readings saved on this phone.';
    }
    if (mounted) {
      setState(() {
        _loading = false;
        _readingsError = _readings.isEmpty ? error : null;
      });
    }
  }

  Future<void> _useCachedReadings() async {
    try {
      final cache = await widget.store.cached('readings');
      if (mounted) setState(() => _readings = List<dynamic>.from(cache?['data'] ?? []));
    } catch (_) {
      // Keep whatever is already shown.
    }
  }

  Future<void> _copy(AdherenceReport report, ReadingSummary readings) async {
    await Clipboard.setData(ClipboardData(text: reportText(report, readings)));
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        const SnackBar(
          content: Text('Report copied. Paste it into a message to your doctor.'),
        ),
      );
  }

  @override
  Widget build(BuildContext context) {
    final report = AdherenceReport(widget.doses, today: _today, days: _days);
    final readings = ReadingSummary(_readings, today: _today, days: _days);
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Reports'),
        actions: [
          IconButton(
            tooltip: 'Copy report',
            onPressed: () => _copy(report, readings),
            icon: const Icon(Icons.copy_rounded),
          ),
        ],
      ),
      body: ListView(
        key: const PageStorageKey('patient-reports'),
        padding: const EdgeInsets.fromLTRB(16, 10, 16, 32),
        children: [
          SegmentedButton<int>(
            key: const ValueKey('report-period'),
            segments: const [
              ButtonSegment(value: 7, label: Text('7 days')),
              ButtonSegment(value: 30, label: Text('30 days')),
            ],
            selected: {_days},
            showSelectedIcon: false,
            onSelectionChanged: (value) => setState(() => _days = value.first),
          ),
          const SizedBox(height: 8),
          Text(
            '${CareFormat.date(report.start)} – ${CareFormat.date(report.end, year: true)}',
            style: text.bodySmall,
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 12),
          _Summary(report: report),
          const SizedBox(height: 12),
          RiskCard(api: widget.store.api, patientId: widget.store.userId),
          if (report.due > 0) ...[
            const CareSectionHeading('Day by day'),
            CareCard(
              padding: const EdgeInsets.fromLTRB(14, 16, 14, 14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  DailyDoseChart(days: report.daily),
                  const SizedBox(height: 12),
                  const ChartLegend([
                    (ReportColors.taken, 'Taken'),
                    (ReportColors.skipped, 'Skipped'),
                    (ReportColors.unconfirmed, 'Not confirmed'),
                  ]),
                ],
              ),
            ),
            const CareSectionHeading('By medicine'),
            CareCard(
              padding: const EdgeInsets.fromLTRB(16, 6, 16, 6),
              child: Column(
                children: [
                  for (var i = 0; i < report.byMedicine.length; i++) ...[
                    if (i > 0) const Divider(),
                    _MedicineRow(medicine: report.byMedicine[i]),
                  ],
                ],
              ),
            ),
          ],
          const CareSectionHeading('Health readings'),
          if (_loading && _readings.isEmpty) const LinearProgressIndicator(),
          if (_readingsError != null) ...[
            CareNotice(_readingsError!, warning: true),
            const SizedBox(height: 10),
          ],
          if (!_loading && readings.isEmpty && _readingsError == null)
            const CareNotice(
              'No readings in this period. Add blood pressure or glucose from Profile → Health readings.',
            ),
          if (readings.pressure.isNotEmpty) _PressureCard(readings: readings),
          if (readings.pressure.isNotEmpty && readings.glucose.isNotEmpty)
            const SizedBox(height: 12),
          if (readings.glucose.isNotEmpty) _GlucoseCard(readings: readings),
          const SizedBox(height: 16),
          const CareNotice(
            'These figures count what was recorded in CareLink. A dose with no report is “not confirmed”, not missed. Share them with your doctor; they are not a diagnosis.',
          ),
          const SizedBox(height: 12),
          OutlinedButton.icon(
            onPressed: () => _copy(report, readings),
            icon: const Icon(Icons.copy_rounded),
            label: const Text('Copy report for my doctor'),
          ),
        ],
      ),
    );
  }
}

class _Summary extends StatelessWidget {
  const _Summary({required this.report});
  final AdherenceReport report;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    if (report.due == 0) {
      return const CareCard(
        child: Text(
          'No doses were due in this period. Reports appear once you have medicines with past doses.',
        ),
      );
    }
    return CareCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            formatPercent(report.takenRate),
            key: const ValueKey('report-taken-rate'),
            style: text.displaySmall?.copyWith(
              color: AppTheme.tealDark,
              fontWeight: FontWeight.w700,
            ),
          ),
          Text(
            '${report.taken} of ${report.due} due doses reported taken',
            style: text.titleMedium,
          ),
          const SizedBox(height: 14),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              _Stat('Taken', report.taken, ReportColors.taken),
              _Stat('Skipped', report.skipped, ReportColors.skipped),
              _Stat('Not confirmed', report.unconfirmed, ReportColors.unconfirmed),
            ],
          ),
          if (report.streak > 0) ...[
            const SizedBox(height: 14),
            Row(
              children: [
                const Icon(Icons.local_fire_department_rounded, color: AppTheme.teal),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    report.streak == 1
                        ? '1 day with every dose taken'
                        : '${report.streak} days in a row with every dose taken',
                    style: text.bodyMedium,
                  ),
                ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _Stat extends StatelessWidget {
  const _Stat(this.label, this.count, this.color);
  final String label;
  final int count;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
    decoration: BoxDecoration(
      border: Border.all(color: AppTheme.border),
      borderRadius: BorderRadius.circular(14),
    ),
    child: Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 10,
          height: 10,
          decoration: BoxDecoration(color: color, shape: BoxShape.circle),
        ),
        const SizedBox(width: 8),
        Flexible(child: Text('$label: $count')),
      ],
    ),
  );
}

class _MedicineRow extends StatelessWidget {
  const _MedicineRow({required this.medicine});
  final MedicineCount medicine;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 10),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(child: Text(medicine.name, style: text.titleMedium)),
              const SizedBox(width: 8),
              Text(formatPercent(medicine.takenRate), style: text.titleMedium),
            ],
          ),
          const SizedBox(height: 6),
          ClipRRect(
            borderRadius: BorderRadius.circular(6),
            child: LinearProgressIndicator(
              value: medicine.takenRate ?? 0,
              minHeight: 8,
              color: ReportColors.taken,
              backgroundColor: AppTheme.border,
            ),
          ),
          const SizedBox(height: 6),
          Text(
            '${medicine.taken} of ${medicine.due} taken'
            '${medicine.skipped > 0 ? ' · ${medicine.skipped} skipped' : ''}'
            '${medicine.unconfirmed > 0 ? ' · ${medicine.unconfirmed} not confirmed' : ''}',
            style: text.bodySmall,
          ),
        ],
      ),
    );
  }
}

class _PressureCard extends StatelessWidget {
  const _PressureCard({required this.readings});
  final ReadingSummary readings;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final points = readings.pressure;
    final latest = points.last;
    return CareCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Blood pressure', style: text.titleMedium),
          const SizedBox(height: 8),
          Text(
            'Average ${formatReading(readings.averageSystolic!)}/${formatReading(readings.averageDiastolic!)} mmHg',
            style: text.headlineSmall,
          ),
          Text(
            '${points.length} ${points.length == 1 ? 'reading' : 'readings'} · latest '
            '${formatReading(latest.systolic)}/${formatReading(latest.diastolic)} mmHg, '
            '${CareFormat.stamp(latest.at.toIso8601String())}',
            style: text.bodySmall,
          ),
          if (points.length > 1) ...[
            const SizedBox(height: 14),
            TrendChart(
              series: [
                [for (final p in points) p.systolic],
                [for (final p in points) p.diastolic],
              ],
              colors: const [ReportColors.systolic, ReportColors.diastolic],
              semanticLabel: 'Blood pressure from ${formatReading(points.first.systolic)}/${formatReading(points.first.diastolic)} to ${formatReading(latest.systolic)}/${formatReading(latest.diastolic)} mmHg',
            ),
            const SizedBox(height: 10),
            const ChartLegend([
              (ReportColors.systolic, 'Systolic (top number)'),
              (ReportColors.diastolic, 'Diastolic (bottom number)'),
            ]),
          ],
        ],
      ),
    );
  }
}

class _GlucoseCard extends StatelessWidget {
  const _GlucoseCard({required this.readings});
  final ReadingSummary readings;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final points = readings.glucose;
    final unit = readings.glucoseUnit;
    final latest = points.last;
    return CareCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Blood glucose', style: text.titleMedium),
          const SizedBox(height: 8),
          Text(
            'Average ${formatReading(readings.averageGlucose!, unit: unit)} $unit',
            style: text.headlineSmall,
          ),
          Text(
            '${points.length} ${points.length == 1 ? 'reading' : 'readings'} · latest '
            '${formatReading(latest.value, unit: unit)} $unit, '
            '${CareFormat.stamp(latest.at.toIso8601String())}',
            style: text.bodySmall,
          ),
          if (readings.otherGlucoseUnits > 0) ...[
            const SizedBox(height: 6),
            Text(
              'Readings saved in another unit are not included here.',
              style: text.bodySmall,
            ),
          ],
          if (points.length > 1) ...[
            const SizedBox(height: 14),
            TrendChart(
              series: [
                [for (final p in points) p.value],
              ],
              colors: const [ReportColors.taken],
              decimals: unit == 'mmol/L' ? 1 : 0,
              semanticLabel: 'Blood glucose from ${formatReading(points.first.value, unit: unit)} to ${formatReading(latest.value, unit: unit)} $unit',
            ),
          ],
        ],
      ),
    );
  }
}
