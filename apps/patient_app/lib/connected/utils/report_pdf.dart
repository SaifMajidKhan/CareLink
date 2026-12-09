import 'dart:math' as math;
import 'dart:typed_data';

import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;

import '../models/care_report.dart';
import 'care_format.dart';

const _teal = PdfColor.fromInt(0xFF115E59);
const _tealSoft = PdfColor.fromInt(0xFFE3F1EF);
const _ink = PdfColor.fromInt(0xFF12201F);
const _muted = PdfColor.fromInt(0xFF5B6B69);
const _line = PdfColor.fromInt(0xFFDCE5E4);
const _zebra = PdfColor.fromInt(0xFFF6F9F9);
const _amber = PdfColor.fromInt(0xFFE0A33B);
const _grey = PdfColor.fromInt(0xFFCBD5DD);
const _violet = PdfColor.fromInt(0xFF6B72D6);
const _sugar = PdfColor.fromInt(0xFFB45309);

String _key(DateTime d) =>
    '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

String _outcome(Map<String, dynamic> dose) {
  final report = dose['report'];
  return '${report is Map ? report['outcome'] ?? dose['status'] : dose['status']}';
}

/// An A4 report a doctor can read in a minute:
/// 1. who and which period, and the key numbers at a glance;
/// 2. a dose grid: each medicine by day (taken, skipped, not confirmed);
/// 3. blood pressure and sugar: trend chart, summary and every reading.
Future<Uint8List> buildReportPdf({
  required AdherenceReport report,
  required ReadingSummary readings,
  required String periodLabel,
  required String patientName,
  Iterable<Map<String, dynamic>> doses = const [],
  String condition = '',
  DateTime? created,
}) async {
  final now = created ?? DateTime.now();
  final doc = pw.Document(
    title: 'CareLink report - $patientName',
    author: 'CareLink',
    subject: 'Medicine and health readings report',
  );
  final range = report.hours24
      ? '${CareFormat.date(report.since)} ${CareFormat.time(report.since)} - ${CareFormat.date(now)} ${CareFormat.time(now)}'
      : '${CareFormat.date(report.start)} - ${CareFormat.date(report.end, year: true)}';
  final days = report.daily;

  // Each medicine's outcomes per day, for the dose grid.
  final grid = <String, Map<String, List<String>>>{};
  final names = <String, String>{};
  final dayKeys = {for (final d in days) _key(d.date)};
  for (final dose in doses) {
    final day = '${dose['day']}';
    if (!dayKeys.contains(day)) continue;
    if (report.hours24) {
      final at = DateTime.tryParse('${dose['scheduled_at']}')?.toLocal();
      if (at == null || at.isBefore(report.since) || at.isAfter(now)) continue;
    }
    final outcome = _outcome(dose);
    if (outcome == 'upcoming') continue;
    final name = '${dose['name'] ?? 'Medicine'}'.trim();
    names.putIfAbsent(name.toLowerCase(), () => name);
    grid.putIfAbsent(name.toLowerCase(), () => {}).putIfAbsent(day, () => []).add(outcome);
  }

  // ---------- Small building blocks ----------
  pw.Widget heading(String text, {String? note}) => pw.Padding(
    padding: const pw.EdgeInsets.only(top: 14, bottom: 6),
    child: pw.Row(
      crossAxisAlignment: pw.CrossAxisAlignment.end,
      children: [
        pw.Text(text, style: pw.TextStyle(fontSize: 12.5, fontWeight: pw.FontWeight.bold, color: _ink)),
        if (note != null) ...[
          pw.SizedBox(width: 8),
          pw.Text(note, style: const pw.TextStyle(fontSize: 8.5, color: _muted)),
        ],
      ],
    ),
  );

  pw.Widget tile(String label, String value, {String? sub, PdfColor accent = _teal}) => pw.Expanded(
    child: pw.Container(
      margin: const pw.EdgeInsets.symmetric(horizontal: 3),
      padding: const pw.EdgeInsets.fromLTRB(10, 8, 10, 8),
      decoration: pw.BoxDecoration(
        color: PdfColors.white,
        border: pw.Border(
          left: pw.BorderSide(color: accent, width: 3),
          top: const pw.BorderSide(color: _line, width: .6),
          right: const pw.BorderSide(color: _line, width: .6),
          bottom: const pw.BorderSide(color: _line, width: .6),
        ),
      ),
      child: pw.Column(
        crossAxisAlignment: pw.CrossAxisAlignment.start,
        children: [
          pw.Text(label, style: const pw.TextStyle(fontSize: 8, color: _muted)),
          pw.SizedBox(height: 3),
          pw.Text(value, style: pw.TextStyle(fontSize: 15, fontWeight: pw.FontWeight.bold, color: _ink)),
          if (sub != null) ...[
            pw.SizedBox(height: 2),
            pw.Text(sub, style: const pw.TextStyle(fontSize: 7.5, color: _muted)),
          ],
        ],
      ),
    ),
  );

  pw.Widget dot(PdfColor color) =>
      pw.Container(width: 7, height: 7, decoration: pw.BoxDecoration(color: color, shape: pw.BoxShape.circle));

  pw.Widget legend(List<(PdfColor, String)> items) => pw.Row(
    children: [
      for (final (color, label) in items) ...[
        dot(color),
        pw.SizedBox(width: 3),
        pw.Text(label, style: const pw.TextStyle(fontSize: 7.5, color: _muted)),
        pw.SizedBox(width: 10),
      ],
    ],
  );

  String stamp(DateTime at) => '${CareFormat.weekday(at)} ${CareFormat.date(at)}, ${CareFormat.time(at)}';
  String reading(double v, [String unit = '']) => formatReading(v, unit: unit);

  // ---------- Dose grid: medicine x day ----------
  pw.Widget doseGrid() {
    final few = days.length <= 14;
    final cellWidth = few ? 26.0 : 11.0;
    pw.Widget cell(List<String>? outcomes) {
      if (outcomes == null || outcomes.isEmpty) return pw.SizedBox(width: cellWidth, height: 16);
      final taken = outcomes.where((o) => o == 'taken').length;
      final skipped = outcomes.where((o) => o == 'skipped').length;
      final color = taken == outcomes.length
          ? _teal
          : skipped > 0
          ? _amber
          : _grey;
      return pw.Container(
        width: cellWidth - 4,
        height: 14,
        alignment: pw.Alignment.center,
        decoration: pw.BoxDecoration(color: color, borderRadius: pw.BorderRadius.circular(2)),
        child: few
            ? pw.Text(
                '$taken/${outcomes.length}',
                style: pw.TextStyle(fontSize: 7, fontWeight: pw.FontWeight.bold, color: color == _grey ? _ink : PdfColors.white),
              )
            : null,
      );
    }

    final medicines = grid.keys.toList()..sort();
    final rows = <pw.TableRow>[
      pw.TableRow(
        decoration: const pw.BoxDecoration(color: _tealSoft),
        verticalAlignment: pw.TableCellVerticalAlignment.middle,
        children: [
          pw.Padding(
            padding: const pw.EdgeInsets.fromLTRB(6, 5, 4, 5),
            child: pw.Text('Medicine', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold, color: _teal)),
          ),
          for (var i = 0; i < days.length; i++)
            pw.Padding(
              padding: const pw.EdgeInsets.symmetric(vertical: 3),
              child: pw.Text(
                few
                    ? '${CareFormat.weekday(days[i].date)}\n${days[i].date.day}'
                    : (i % 5 == 0 || i == days.length - 1)
                    ? '${days[i].date.day}'
                    : '',
                textAlign: pw.TextAlign.center,
                style: pw.TextStyle(fontSize: 6.5, fontWeight: pw.FontWeight.bold, color: _teal),
              ),
            ),
          pw.Padding(
            padding: const pw.EdgeInsets.fromLTRB(4, 5, 6, 5),
            child: pw.Text('Taken', textAlign: pw.TextAlign.right, style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold, color: _teal)),
          ),
        ],
      ),
    ];
    for (var m = 0; m < medicines.length; m++) {
      final key = medicines[m];
      final byDay = grid[key]!;
      final all = byDay.values.expand((o) => o).toList();
      final taken = all.where((o) => o == 'taken').length;
      rows.add(
        pw.TableRow(
          verticalAlignment: pw.TableCellVerticalAlignment.middle,
          decoration: pw.BoxDecoration(color: m.isOdd ? _zebra : PdfColors.white),
          children: [
            pw.Padding(
              padding: const pw.EdgeInsets.fromLTRB(6, 4, 4, 4),
              child: pw.Text(names[key]!, style: const pw.TextStyle(fontSize: 8.5, color: _ink)),
            ),
            for (final d in days) pw.Center(child: cell(byDay[_key(d.date)])),
            pw.Padding(
              padding: const pw.EdgeInsets.fromLTRB(4, 4, 6, 4),
              child: pw.Text(
                '$taken/${all.length}  ${formatPercent(all.isEmpty ? null : taken / all.length)}',
                textAlign: pw.TextAlign.right,
                style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold, color: _ink),
              ),
            ),
          ],
        ),
      );
    }
    // Totals per day.
    rows.add(
      pw.TableRow(
        verticalAlignment: pw.TableCellVerticalAlignment.middle,
        decoration: const pw.BoxDecoration(border: pw.Border(top: pw.BorderSide(color: _teal, width: .8))),
        children: [
          pw.Padding(
            padding: const pw.EdgeInsets.fromLTRB(6, 4, 4, 4),
            child: pw.Text('All medicines', style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold, color: _ink)),
          ),
          for (final d in days)
            pw.Center(
              child: pw.Text(
                d.due == 0 ? '' : few ? '${d.taken}/${d.due}' : '${d.taken}',
                style: const pw.TextStyle(fontSize: 7, color: _muted),
              ),
            ),
          pw.Padding(
            padding: const pw.EdgeInsets.fromLTRB(4, 4, 6, 4),
            child: pw.Text(
              '${report.taken}/${report.due}  ${formatPercent(report.takenRate)}',
              textAlign: pw.TextAlign.right,
              style: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold, color: _teal),
            ),
          ),
        ],
      ),
    );
    return pw.Table(
      columnWidths: {
        0: const pw.FlexColumnWidth(),
        for (var i = 0; i < days.length; i++) i + 1: pw.FixedColumnWidth(cellWidth),
        days.length + 1: const pw.FixedColumnWidth(62),
      },
      border: const pw.TableBorder(bottom: pw.BorderSide(color: _line, width: .6)),
      children: rows,
    );
  }

  // ---------- Line chart drawn by hand ----------
  pw.Widget lineChart(List<List<double>> series, List<PdfColor> colors, {int decimals = 0, double height = 120}) {
    final values = series.expand((s) => s).toList();
    var low = values.reduce(math.min), high = values.reduce(math.max);
    final pad = math.max((high - low) * 0.15, 5).toDouble();
    low -= pad;
    high += pad;
    final ticks = [for (var i = 0; i < 4; i++) low + pad + (high - low - 2 * pad) * i / 3];
    return pw.SizedBox(
      height: height,
      child: pw.Row(
        crossAxisAlignment: pw.CrossAxisAlignment.stretch,
        children: [
          pw.SizedBox(
            width: 24,
            child: pw.Stack(
              children: [
                for (final t in ticks)
                  pw.Positioned(
                    right: 3,
                    top: (height - 8) * (1 - (t - low) / (high - low)) - 4 + 4,
                    child: pw.Text(t.toStringAsFixed(decimals), style: const pw.TextStyle(fontSize: 6.5, color: _muted)),
                  ),
              ],
            ),
          ),
          pw.Expanded(
            child: pw.CustomPaint(
              size: PdfPoint(double.infinity, height),
              painter: (canvas, size) {
                // PDF coordinates start at the bottom left.
                double y(double v) => 4 + (size.y - 8) * (v - low) / (high - low);
                canvas
                  ..setStrokeColor(_line)
                  ..setLineWidth(.5);
                for (final t in ticks) {
                  canvas
                    ..moveTo(0, y(t))
                    ..lineTo(size.x, y(t));
                }
                canvas.strokePath();
                for (var s = 0; s < series.length; s++) {
                  final points = series[s];
                  if (points.isEmpty) continue;
                  double x(int i) => points.length == 1 ? size.x / 2 : 6 + (size.x - 12) * i / (points.length - 1);
                  canvas
                    ..setStrokeColor(colors[s])
                    ..setLineWidth(1.6)
                    ..moveTo(x(0), y(points[0]));
                  for (var i = 1; i < points.length; i++) {
                    canvas.lineTo(x(i), y(points[i]));
                  }
                  canvas.strokePath();
                  canvas.setFillColor(colors[s]);
                  for (var i = 0; i < points.length; i++) {
                    canvas.drawEllipse(x(i), y(points[i]), 2, 2);
                  }
                  canvas.fillPath();
                }
              },
            ),
          ),
        ],
      ),
    );
  }

  pw.Widget statLine(String label, String value) => pw.Padding(
    padding: const pw.EdgeInsets.symmetric(vertical: 3),
    child: pw.Row(
      children: [
        pw.Expanded(child: pw.Text(label, style: const pw.TextStyle(fontSize: 8.5, color: _muted))),
        pw.Text(value, style: pw.TextStyle(fontSize: 9.5, fontWeight: pw.FontWeight.bold, color: _ink)),
      ],
    ),
  );

  pw.Widget readingsTable(List<String> header, List<List<String>> rows) => pw.TableHelper.fromTextArray(
    headers: header,
    data: rows,
    border: null,
    headerStyle: pw.TextStyle(fontSize: 8, fontWeight: pw.FontWeight.bold, color: _teal),
    headerDecoration: const pw.BoxDecoration(color: _tealSoft),
    cellStyle: const pw.TextStyle(fontSize: 8, color: _ink),
    cellPadding: const pw.EdgeInsets.symmetric(horizontal: 6, vertical: 3.5),
    oddRowDecoration: const pw.BoxDecoration(color: _zebra),
    cellAlignments: {for (var i = 1; i < header.length; i++) i: pw.Alignment.center},
    headerAlignments: {for (var i = 1; i < header.length; i++) i: pw.Alignment.center},
  );

  // A reading section: chart and summary side by side, then the table.
  List<pw.Widget> readingSection({
    required String title,
    required pw.Widget chart,
    required pw.Widget chartLegend,
    required List<pw.Widget> stats,
    required pw.Widget table,
  }) => [
    heading(title),
    pw.Row(
      crossAxisAlignment: pw.CrossAxisAlignment.start,
      children: [
        pw.Expanded(
          flex: 3,
          child: pw.Column(
            crossAxisAlignment: pw.CrossAxisAlignment.start,
            children: [chart, pw.SizedBox(height: 4), chartLegend],
          ),
        ),
        pw.SizedBox(width: 14),
        pw.Expanded(
          flex: 2,
          child: pw.Container(
            padding: const pw.EdgeInsets.all(8),
            decoration: pw.BoxDecoration(border: pw.Border.all(color: _line, width: .6)),
            child: pw.Column(children: stats),
          ),
        ),
      ],
    ),
    pw.SizedBox(height: 8),
    table,
  ];

  final pressure = readings.pressure, glucose = readings.glucose;
  final unit = readings.glucoseUnit;

  doc.addPage(
    pw.MultiPage(
      pageFormat: PdfPageFormat.a4,
      margin: const pw.EdgeInsets.fromLTRB(32, 28, 32, 30),
      theme: pw.ThemeData.withFont(base: pw.Font.helvetica(), bold: pw.Font.helveticaBold()),
      header: (context) => context.pageNumber == 1
          ? pw.SizedBox()
          : pw.Padding(
              padding: const pw.EdgeInsets.only(bottom: 8),
              child: pw.Text('CareLink report · $patientName · $range', style: const pw.TextStyle(fontSize: 7.5, color: _muted)),
            ),
      footer: (context) => pw.Container(
        margin: const pw.EdgeInsets.only(top: 8),
        padding: const pw.EdgeInsets.only(top: 6),
        decoration: const pw.BoxDecoration(border: pw.Border(top: pw.BorderSide(color: _line, width: .6))),
        child: pw.Row(
          children: [
            pw.Expanded(
              child: pw.Text(
                'Recorded by the patient in CareLink. "Not confirmed" means no report was made, not that the dose was missed. This is not a diagnosis.',
                style: const pw.TextStyle(fontSize: 6.5, color: _muted),
              ),
            ),
            pw.Text('Page ${context.pageNumber} of ${context.pagesCount}', style: const pw.TextStyle(fontSize: 6.5, color: _muted)),
          ],
        ),
      ),
      build: (context) => [
        // ---------- 1. Who, when, and the key numbers ----------
        pw.Container(
          padding: const pw.EdgeInsets.fromLTRB(14, 12, 14, 12),
          decoration: pw.BoxDecoration(color: _teal, borderRadius: pw.BorderRadius.circular(6)),
          child: pw.Row(
            crossAxisAlignment: pw.CrossAxisAlignment.start,
            children: [
              pw.Expanded(
                child: pw.Column(
                  crossAxisAlignment: pw.CrossAxisAlignment.start,
                  children: [
                    pw.Text('CARELINK', style: pw.TextStyle(fontSize: 8, letterSpacing: 1, color: PdfColors.white, fontWeight: pw.FontWeight.bold)),
                    pw.SizedBox(height: 2),
                    pw.Text('Medicine and health report', style: pw.TextStyle(fontSize: 17, color: PdfColors.white, fontWeight: pw.FontWeight.bold)),
                    pw.SizedBox(height: 3),
                    pw.Text('$periodLabel · $range', style: const pw.TextStyle(fontSize: 9.5, color: PdfColors.white)),
                  ],
                ),
              ),
              pw.Column(
                crossAxisAlignment: pw.CrossAxisAlignment.end,
                children: [
                  pw.Text('PATIENT', style: pw.TextStyle(fontSize: 7, letterSpacing: 1, color: PdfColors.white, fontWeight: pw.FontWeight.bold)),
                  pw.Text(patientName, style: pw.TextStyle(fontSize: 12, color: PdfColors.white, fontWeight: pw.FontWeight.bold)),
                  if (condition.isNotEmpty)
                    pw.Text(condition, style: const pw.TextStyle(fontSize: 8.5, color: PdfColors.white)),
                  pw.SizedBox(height: 3),
                  pw.Text('Created ${CareFormat.date(now, year: true)}, ${CareFormat.time(now)}', style: const pw.TextStyle(fontSize: 7.5, color: PdfColors.white)),
                ],
              ),
            ],
          ),
        ),
        heading('At a glance'),
        pw.Row(
          children: [
            tile(
              'Doses taken',
              report.due == 0 ? '-' : formatPercent(report.takenRate),
              sub: report.due == 0 ? 'No doses due' : '${report.taken} of ${report.due} · ${report.skipped} skipped · ${report.unconfirmed} not confirmed',
            ),
            tile(
              'Blood pressure (average)',
              pressure.isEmpty ? '-' : '${reading(readings.averageSystolic!)}/${reading(readings.averageDiastolic!)}',
              sub: pressure.isEmpty ? 'No readings' : 'mmHg · ${pressure.length} readings',
              accent: _violet,
            ),
            tile(
              'Sugar (average)',
              glucose.isEmpty ? '-' : reading(readings.averageGlucose!, unit),
              sub: glucose.isEmpty ? 'No readings' : '$unit · ${glucose.length} readings',
              accent: _sugar,
            ),
            tile(
              'Best run',
              report.streak == 0 ? '-' : '${report.streak} ${report.streak == 1 ? 'day' : 'days'}',
              sub: 'in a row with every dose taken',
              accent: _grey,
            ),
          ],
        ),

        // ---------- 2. Doses: medicine by day ----------
        if (grid.isNotEmpty) ...[
          heading('Doses by day', note: 'Each box: doses taken / due that day'),
          doseGrid(),
          pw.SizedBox(height: 5),
          legend([(_teal, 'All taken'), (_amber, 'One or more skipped'), (_grey, 'Not confirmed')]),
        ] else if (report.due > 0) ...[
          heading('Doses'),
          pw.Text('${report.taken} of ${report.due} doses reported taken.', style: const pw.TextStyle(fontSize: 9, color: _ink)),
        ],

        // ---------- 3. Readings ----------
        if (pressure.isNotEmpty)
          ...readingSection(
            title: 'Blood pressure',
            chart: pressure.length > 1
                ? lineChart(
                    [
                      [for (final p in pressure) p.systolic],
                      [for (final p in pressure) p.diastolic],
                    ],
                    [_teal, _violet],
                  )
                : pw.Text('One reading in this period.', style: const pw.TextStyle(fontSize: 8.5, color: _muted)),
            chartLegend: legend([(_teal, 'Systolic (top)'), (_violet, 'Diastolic (bottom)')]),
            stats: [
              statLine('Average', '${reading(readings.averageSystolic!)}/${reading(readings.averageDiastolic!)} mmHg'),
              statLine('Highest', _bp(pressure.reduce((a, b) => b.systolic > a.systolic ? b : a))),
              statLine('Lowest', _bp(pressure.reduce((a, b) => b.systolic < a.systolic ? b : a))),
              statLine('Latest', _bp(pressure.last)),
              statLine('Readings', '${pressure.length}'),
            ],
            table: readingsTable(
              ['Date and time', 'Systolic', 'Diastolic', 'Pulse'],
              [
                for (final p in pressure.reversed)
                  [stamp(p.at), reading(p.systolic), reading(p.diastolic), p.pulse == null ? '-' : reading(p.pulse!)],
              ],
            ),
          ),
        if (glucose.isNotEmpty)
          ...readingSection(
            title: 'Blood sugar',
            chart: glucose.length > 1
                ? lineChart(
                    [
                      [for (final g in glucose) g.value],
                    ],
                    [_sugar],
                    decimals: unit == 'mmol/L' ? 1 : 0,
                  )
                : pw.Text('One reading in this period.', style: const pw.TextStyle(fontSize: 8.5, color: _muted)),
            chartLegend: legend([(_sugar, 'Sugar ($unit)')]),
            stats: [
              statLine('Average', '${reading(readings.averageGlucose!, unit)} $unit'),
              statLine('Highest', reading(glucose.map((g) => g.value).reduce(math.max), unit)),
              statLine('Lowest', reading(glucose.map((g) => g.value).reduce(math.min), unit)),
              statLine('Latest', reading(glucose.last.value, unit)),
              statLine('Readings', '${glucose.length}'),
            ],
            table: readingsTable(
              ['Date and time', 'Sugar ($unit)'],
              [
                for (final g in glucose.reversed) [stamp(g.at), reading(g.value, unit)],
              ],
            ),
          ),
        if (readings.isEmpty) ...[
          heading('Blood pressure and sugar'),
          pw.Text('No readings in this period.', style: const pw.TextStyle(fontSize: 9, color: _muted)),
        ],
      ],
    ),
  );
  return doc.save();
}

String _bp(PressurePoint p) => '${formatReading(p.systolic)}/${formatReading(p.diastolic)}';
