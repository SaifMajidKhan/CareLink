import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:printing/printing.dart';

import '../../core/theme/app_theme.dart';
import '../data/account_store.dart';
import '../models/care_report.dart';
import '../utils/care_format.dart';
import '../utils/report_pdf.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import '../widgets/health_colors.dart';
import '../widgets/report_charts.dart';
import '../widgets/risk_card.dart';
import '../widgets/skeleton.dart';

/// Opens the phone's share sheet (WhatsApp, Gmail, Drive…) for a PDF.
typedef PdfSharer = Future<void> Function(Uint8List bytes, String filename);

Future<void> sharePdfWithApps(Uint8List bytes, String filename) =>
    Printing.sharePdf(bytes: bytes, filename: filename);

/// Adherence and reading trends for a chosen period (24 hours to 30 days),
/// shareable as a PDF for a doctor.
///
/// Built from the doses and readings already downloaded to the phone, so it
/// also works offline. Nothing here is a diagnosis.
class ReportsScreen extends StatefulWidget {
  const ReportsScreen({
    super.key,
    required this.store,
    required this.doses,
    this.today,
    this.patientName = '',
    this.condition = '',
    this.share = sharePdfWithApps,
  });
  final AccountStore store;
  final List<Map<String, dynamic>> doses;
  final DateTime? today;
  final String patientName, condition;
  final PdfSharer share;

  @override
  State<ReportsScreen> createState() => _ReportsScreenState();
}

class _ReportsScreenState extends State<ReportsScreen> {
  ReportPeriod _period = ReportPeriod.all[2];
  List<dynamic> _readings = [];
  bool _loading = true, _sharing = false;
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

  String _range(AdherenceReport report) => report.hours24
      ? '${CareFormat.time(report.since)} yesterday – ${CareFormat.time(_today)} today'
      : '${CareFormat.date(report.start)} – ${CareFormat.date(report.end, year: true)}';

  Future<void> _copy(AdherenceReport report, ReadingSummary readings) async {
    await Clipboard.setData(ClipboardData(text: reportText(report, readings)));
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        const SnackBar(content: Text('Report copied. Paste it into a message to your doctor.')),
      );
  }

  Future<void> _sharePdf(AdherenceReport report, ReadingSummary readings) async {
    if (_sharing) return;
    setState(() => _sharing = true);
    try {
      final bytes = await buildReportPdf(
        report: report,
        readings: readings,
        periodLabel: _period.label,
        doses: widget.doses,
        patientName: widget.patientName.trim().isEmpty ? 'CareLink patient' : widget.patientName.trim(),
        condition: widget.condition.isEmpty ? '' : CareFormat.condition(widget.condition),
        created: _today,
      );
      final day = report.end;
      await widget.share(
        bytes,
        'CareLink-report-${day.year}-${day.month.toString().padLeft(2, '0')}-${day.day.toString().padLeft(2, '0')}.pdf',
      );
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(const SnackBar(content: Text('The PDF could not be shared. Please try again.')));
      }
    } finally {
      if (mounted) setState(() => _sharing = false);
    }
  }

  Future<void> _pickPeriod() async {
    final picked = await showModalBottomSheet<ReportPeriod>(
      context: context,
      showDragHandle: true,
      builder: (sheet) => SafeArea(
        child: SingleChildScrollView(
          child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
              child: Text('Show the report for', style: Theme.of(sheet).textTheme.titleMedium),
            ),
            for (final period in ReportPeriod.all)
              ListTile(
                key: ValueKey('period-${period.label}'),
                title: Text(period.label),
                subtitle: Text(_range(AdherenceReport(const [], today: _today, days: period.days, hours24: period.hours24))),
                trailing: period.label == _period.label
                    ? const Icon(Icons.check_rounded, color: AppTheme.tealDark)
                    : null,
                onTap: () => Navigator.pop(sheet, period),
              ),
            const SizedBox(height: 8),
          ],
          ),
        ),
      ),
    );
    if (picked != null && mounted) setState(() => _period = picked);
  }

  @override
  Widget build(BuildContext context) {
    final report = AdherenceReport(widget.doses, today: _today, days: _period.days, hours24: _period.hours24);
    final readings = ReadingSummary(_readings, today: _today, days: _period.days, hours24: _period.hours24);
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Reports'),
        actions: [
          IconButton(
            tooltip: 'Share PDF',
            onPressed: _sharing ? null : () => _sharePdf(report, readings),
            icon: const Icon(Icons.ios_share_rounded),
          ),
        ],
      ),
      body: ListView(
        key: const PageStorageKey('patient-reports'),
        padding: const EdgeInsets.fromLTRB(16, 6, 16, 32),
        children: [
          // Period picker, like YouTube Studio.
          Material(
            color: Colors.white,
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(14),
              side: const BorderSide(color: AppTheme.border),
            ),
            child: InkWell(
              key: const ValueKey('report-period'),
              borderRadius: BorderRadius.circular(14),
              onTap: _pickPeriod,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(14, 10, 10, 10),
                child: Row(
                  children: [
                    const Icon(Icons.date_range_rounded, color: AppTheme.tealDark),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(_period.label, style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
                          Text(_range(report), style: text.bodySmall?.copyWith(color: AppTheme.muted)),
                        ],
                      ),
                    ),
                    const Icon(Icons.expand_more_rounded, color: AppTheme.muted),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(height: 12),
          _Summary(report: report),
          const SizedBox(height: 12),
          RiskCard(api: widget.store.api, patientId: widget.store.userId),
          if (report.due > 0) ...[
            const SizedBox(height: 4),
            _Section(
              title: 'Day by day',
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  DailyDoseChart(
                    days: report.hours24 ? report.daily.sublist(report.daily.length - 2) : report.daily,
                  ),
                  const SizedBox(height: 10),
                  const ChartLegend([
                    (ReportColors.taken, 'Taken'),
                    (ReportColors.skipped, 'Skipped'),
                    (ReportColors.unconfirmed, 'Not confirmed'),
                  ]),
                ],
              ),
            ),
            _Section(
              title: 'By medicine',
              padding: const EdgeInsets.fromLTRB(16, 4, 16, 4),
              child: Column(
                children: [
                  for (var i = 0; i < report.byMedicine.length; i++) ...[
                    if (i > 0) const Divider(height: 1),
                    _MedicineRow(medicine: report.byMedicine[i]),
                  ],
                ],
              ),
            ),
          ],
          const CareSectionHeading('Health readings'),
          if (_loading && _readings.isEmpty) const CardSkeleton(rows: 2, title: false, leading: false),
          if (_readingsError != null) ...[
            CareNotice(_readingsError!, warning: true),
            const SizedBox(height: 10),
          ],
          if (!_loading && readings.isEmpty && _readingsError == null)
            const CareNotice('No blood pressure or sugar readings in this period.'),
          if (readings.pressure.isNotEmpty) _PressureCard(readings: readings),
          if (readings.pressure.isNotEmpty && readings.glucose.isNotEmpty) const SizedBox(height: 12),
          if (readings.glucose.isNotEmpty) _GlucoseCard(readings: readings),
          const SizedBox(height: 16),
          FilledButton(
            key: const ValueKey('share-pdf'),
            onPressed: _sharing ? null : () => _sharePdf(report, readings),
            style: FilledButton.styleFrom(
              minimumSize: const Size.fromHeight(52),
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            ),
            // The label wraps onto two lines with very large text.
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                _sharing
                    ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                    : const Icon(Icons.picture_as_pdf_outlined),
                const SizedBox(width: 8),
                Flexible(
                  child: Text(
                    _sharing ? 'Making PDF…' : 'Share PDF with my doctor',
                    textAlign: TextAlign.center,
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 4),
          TextButton.icon(
            onPressed: () => _copy(report, readings),
            icon: const Icon(Icons.copy_rounded, size: 18),
            label: const Text('Copy as text'),
          ),
          const SizedBox(height: 8),
          const CareNotice(
            'These figures count what was recorded in CareLink. A dose with no report is “not confirmed”, not missed. They are not a diagnosis.',
          ),
        ],
      ),
    );
  }
}

class _Section extends StatelessWidget {
  const _Section({required this.title, required this.child, this.padding = const EdgeInsets.fromLTRB(14, 14, 14, 14)});
  final String title;
  final Widget child;
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      CareSectionHeading(title),
      CareCard(padding: padding, child: child),
    ],
  );
}

class _Summary extends StatelessWidget {
  const _Summary({required this.report});
  final AdherenceReport report;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    if (report.due == 0) {
      return const CareCard(
        child: Text('No doses were due in this period. Reports appear once you have medicines with past doses.'),
      );
    }
    Widget stat(Color color, String label, int count) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 3),
      child: Row(
        children: [
          Container(width: 9, height: 9, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
          const SizedBox(width: 8),
          Expanded(child: Text(label, style: text.bodyMedium?.copyWith(color: AppTheme.muted))),
          Text('$count', style: text.bodyMedium?.copyWith(fontWeight: FontWeight.w700)),
        ],
      ),
    );
    return CareCard(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              SizedBox(
                width: 92,
                height: 92,
                child: Stack(
                  alignment: Alignment.center,
                  children: [
                    SizedBox.expand(
                      child: CircularProgressIndicator(
                        value: report.takenRate ?? 0,
                        strokeWidth: 9,
                        strokeCap: StrokeCap.round,
                        backgroundColor: const Color(0xFFE6EEED),
                        color: ReportColors.taken,
                      ),
                    ),
                    Padding(
                      padding: const EdgeInsets.all(16),
                      child: FittedBox(
                        child: Text(
                          formatPercent(report.takenRate),
                          key: const ValueKey('report-taken-rate'),
                          style: text.headlineSmall?.copyWith(fontWeight: FontWeight.w800, color: AppTheme.tealDark),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${report.taken} of ${report.due} due doses reported taken',
                      style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700),
                    ),
                    const SizedBox(height: 6),
                    stat(ReportColors.taken, 'Taken', report.taken),
                    stat(ReportColors.skipped, 'Skipped', report.skipped),
                    stat(ReportColors.unconfirmed, 'Not confirmed', report.unconfirmed),
                  ],
                ),
              ),
            ],
          ),
          if (report.streak > 0) ...[
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              decoration: BoxDecoration(color: const Color(0xFFF3F7F6), borderRadius: BorderRadius.circular(10)),
              child: Row(
                children: [
                  const Icon(Icons.local_fire_department_rounded, color: AppTheme.tealDark, size: 20),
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
            ),
          ],
        ],
      ),
    );
  }
}

class _MedicineRow extends StatelessWidget {
  const _MedicineRow({required this.medicine});
  final MedicineCount medicine;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final rate = medicine.takenRate ?? 0;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(child: Text(medicine.name, style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700))),
              const SizedBox(width: 8),
              Text(
                formatPercent(medicine.takenRate),
                style: text.titleSmall?.copyWith(
                  fontWeight: FontWeight.w700,
                  color: rate >= 0.8 ? AppTheme.tealDark : const Color(0xFFB45309),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: LinearProgressIndicator(
              value: rate,
              minHeight: 6,
              color: ReportColors.taken,
              backgroundColor: const Color(0xFFE6EEED),
            ),
          ),
          const SizedBox(height: 6),
          Text(
            '${medicine.taken} of ${medicine.due} taken'
            '${medicine.skipped > 0 ? ' · ${medicine.skipped} skipped' : ''}'
            '${medicine.unconfirmed > 0 ? ' · ${medicine.unconfirmed} not confirmed' : ''}',
            style: text.bodySmall?.copyWith(color: AppTheme.muted),
          ),
        ],
      ),
    );
  }
}

class _ReadingHeader extends StatelessWidget {
  const _ReadingHeader({required this.color, required this.icon, required this.title, required this.value, required this.detail});
  final HealthColor color;
  final IconData icon;
  final String title, value, detail;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Container(
              width: 30,
              height: 30,
              decoration: BoxDecoration(color: color.tint, borderRadius: BorderRadius.circular(9)),
              child: Icon(icon, size: 17, color: color.main),
            ),
            const SizedBox(width: 10),
            Expanded(child: Text(title, style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700))),
          ],
        ),
        const SizedBox(height: 10),
        Text(value, style: text.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
        Text(detail, style: text.bodySmall?.copyWith(color: AppTheme.muted)),
      ],
    );
  }
}

class _PressureCard extends StatelessWidget {
  const _PressureCard({required this.readings});
  final ReadingSummary readings;

  @override
  Widget build(BuildContext context) {
    final points = readings.pressure;
    final latest = points.last;
    return CareCard(
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _ReadingHeader(
            color: HealthColors.pressure,
            icon: Icons.monitor_heart_outlined,
            title: 'Blood pressure',
            value: 'Average ${formatReading(readings.averageSystolic!)}/${formatReading(readings.averageDiastolic!)} mmHg',
            detail:
                '${points.length} ${points.length == 1 ? 'reading' : 'readings'} · latest '
                '${formatReading(latest.systolic)}/${formatReading(latest.diastolic)} mmHg, '
                '${CareFormat.stamp(latest.at.toIso8601String())}',
          ),
          if (points.length > 1) ...[
            const SizedBox(height: 14),
            TrendChart(
              series: [
                [for (final p in points) p.systolic],
                [for (final p in points) p.diastolic],
              ],
              colors: const [ReportColors.systolic, ReportColors.diastolic],
              labels: (CareFormat.date(points.first.at), CareFormat.date(latest.at)),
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
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _ReadingHeader(
            color: HealthColors.sugar,
            icon: Icons.water_drop_outlined,
            title: 'Blood sugar',
            value: 'Average ${formatReading(readings.averageGlucose!, unit: unit)} $unit',
            detail:
                '${points.length} ${points.length == 1 ? 'reading' : 'readings'} · latest '
                '${formatReading(latest.value, unit: unit)} $unit, '
                '${CareFormat.stamp(latest.at.toIso8601String())}',
          ),
          if (readings.otherGlucoseUnits > 0) ...[
            const SizedBox(height: 6),
            Text('Readings saved in another unit are not included here.', style: text.bodySmall),
          ],
          if (points.length > 1) ...[
            const SizedBox(height: 14),
            TrendChart(
              series: [
                [for (final p in points) p.value],
              ],
              colors: const [ReportColors.taken],
              decimals: unit == 'mmol/L' ? 1 : 0,
              labels: (CareFormat.date(points.first.at), CareFormat.date(latest.at)),
              semanticLabel: 'Blood sugar from ${formatReading(points.first.value, unit: unit)} to ${formatReading(latest.value, unit: unit)} $unit',
            ),
          ],
        ],
      ),
    );
  }
}
