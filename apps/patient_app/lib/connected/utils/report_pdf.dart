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
const _amber = PdfColor.fromInt(0xFFE0A33B);
const _grey = PdfColor.fromInt(0xFFD5DEE6);

/// A one- or two-page A4 report a doctor can read at a glance:
/// patient and period, adherence summary, day-by-day chart, each medicine,
/// and blood pressure and sugar readings with a table of values.
Future<Uint8List> buildReportPdf({
  required AdherenceReport report,
  required ReadingSummary readings,
  required String periodLabel,
  required String patientName,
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
      ? '${CareFormat.stamp(report.since.toIso8601String(), now: now)} - ${CareFormat.stamp(now.toIso8601String(), now: now)}'
      : '${CareFormat.date(report.start)} - ${CareFormat.date(report.end, year: true)}';

  pw.Widget heading(String text) => pw.Padding(
    padding: const pw.EdgeInsets.only(top: 16, bottom: 6),
    child: pw.Text(text, style: pw.TextStyle(fontSize: 13, fontWeight: pw.FontWeight.bold, color: _ink)),
  );

  pw.Widget stat(String label, String value, {PdfColor? dot}) => pw.Expanded(
    child: pw.Container(
      padding: const pw.EdgeInsets.all(10),
      margin: const pw.EdgeInsets.only(right: 8),
      decoration: pw.BoxDecoration(
        border: pw.Border.all(color: _line),
        borderRadius: pw.BorderRadius.circular(6),
      ),
      child: pw.Column(
        crossAxisAlignment: pw.CrossAxisAlignment.start,
        children: [
          pw.Row(
            children: [
              if (dot != null) ...[
                pw.Container(width: 7, height: 7, decoration: pw.BoxDecoration(color: dot, shape: pw.BoxShape.circle)),
                pw.SizedBox(width: 4),
              ],
              pw.Text(label, style: const pw.TextStyle(fontSize: 8.5, color: _muted)),
            ],
          ),
          pw.SizedBox(height: 3),
          pw.Text(value, style: pw.TextStyle(fontSize: 15, fontWeight: pw.FontWeight.bold, color: _ink)),
        ],
      ),
    ),
  );

  pw.Widget table(List<String> header, List<List<String>> rows, {Map<int, pw.Alignment>? align}) => pw.TableHelper.fromTextArray(
    headers: header,
    data: rows,
    border: null,
    headerStyle: pw.TextStyle(fontSize: 9, fontWeight: pw.FontWeight.bold, color: _teal),
    headerDecoration: const pw.BoxDecoration(color: _tealSoft),
    cellStyle: const pw.TextStyle(fontSize: 9, color: _ink),
    cellPadding: const pw.EdgeInsets.symmetric(horizontal: 6, vertical: 5),
    rowDecoration: const pw.BoxDecoration(border: pw.Border(bottom: pw.BorderSide(color: _line, width: .6))),
    cellAlignments: align ?? const {},
    headerAlignments: align ?? const {},
  );

  // Day-by-day bars drawn with plain boxes.
  pw.Widget dayChart() {
    final days = report.hours24 ? report.daily.sublist(report.daily.length - 2) : report.daily;
    final most = days.fold<int>(1, (m, d) => d.due > m ? d.due : m);
    const chartHeight = 90.0;
    final few = days.length <= 14;
    return pw.Container(
      height: chartHeight + 34,
      child: pw.Row(
        crossAxisAlignment: pw.CrossAxisAlignment.end,
        children: [
          for (var i = 0; i < days.length; i++)
            pw.Expanded(
              child: pw.Column(
                mainAxisAlignment: pw.MainAxisAlignment.end,
                children: [
                  if (few && days[i].due > 0)
                    pw.Text('${days[i].taken}/${days[i].due}', style: const pw.TextStyle(fontSize: 7, color: _muted)),
                  pw.SizedBox(height: 2),
                  pw.Container(
                    width: few ? 18 : 7,
                    child: pw.Column(
                      children: [
                        if (days[i].unconfirmed > 0)
                          pw.Container(height: chartHeight * days[i].unconfirmed / most, color: _grey),
                        if (days[i].skipped > 0)
                          pw.Container(height: chartHeight * days[i].skipped / most, color: _amber),
                        if (days[i].taken > 0)
                          pw.Container(height: chartHeight * days[i].taken / most, color: _teal),
                        if (days[i].due == 0) pw.Container(height: 1.5, color: _line),
                      ],
                    ),
                  ),
                  pw.SizedBox(height: 4),
                  pw.Text(
                    few
                        ? '${CareFormat.weekday(days[i].date)}\n${days[i].date.day}'
                        : (i % 5 == 0 || i == days.length - 1)
                        ? '${days[i].date.day}'
                        : '',
                    textAlign: pw.TextAlign.center,
                    style: const pw.TextStyle(fontSize: 6.5, color: _muted),
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }

  pw.Widget legend(List<(PdfColor, String)> items) => pw.Row(
    children: [
      for (final (color, label) in items) ...[
        pw.Container(width: 7, height: 7, decoration: pw.BoxDecoration(color: color, shape: pw.BoxShape.circle)),
        pw.SizedBox(width: 3),
        pw.Text(label, style: const pw.TextStyle(fontSize: 8, color: _muted)),
        pw.SizedBox(width: 12),
      ],
    ],
  );

  String stamp(DateTime at) => '${CareFormat.date(at)} ${CareFormat.time(at)}';
  String reading(double v, [String unit = '']) => formatReading(v, unit: unit);

  doc.addPage(
    pw.MultiPage(
      pageFormat: PdfPageFormat.a4,
      margin: const pw.EdgeInsets.fromLTRB(36, 32, 36, 36),
      theme: pw.ThemeData.withFont(base: pw.Font.helvetica(), bold: pw.Font.helveticaBold()),
      header: (context) => context.pageNumber == 1
          ? pw.SizedBox()
          : pw.Padding(
              padding: const pw.EdgeInsets.only(bottom: 10),
              child: pw.Text('CareLink report · $patientName · $range', style: const pw.TextStyle(fontSize: 8, color: _muted)),
            ),
      footer: (context) => pw.Container(
        padding: const pw.EdgeInsets.only(top: 8),
        decoration: const pw.BoxDecoration(border: pw.Border(top: pw.BorderSide(color: _line, width: .6))),
        child: pw.Row(
          children: [
            pw.Expanded(
              child: pw.Text(
                'Recorded by the patient in CareLink. A dose with no report is "not confirmed", not missed. Not a diagnosis.',
                style: const pw.TextStyle(fontSize: 7, color: _muted),
              ),
            ),
            pw.Text('Page ${context.pageNumber} of ${context.pagesCount}', style: const pw.TextStyle(fontSize: 7, color: _muted)),
          ],
        ),
      ),
      build: (context) => [
        // Title band.
        pw.Container(
          padding: const pw.EdgeInsets.all(14),
          decoration: pw.BoxDecoration(color: _teal, borderRadius: pw.BorderRadius.circular(8)),
          child: pw.Row(
            crossAxisAlignment: pw.CrossAxisAlignment.start,
            children: [
              pw.Expanded(
                child: pw.Column(
                  crossAxisAlignment: pw.CrossAxisAlignment.start,
                  children: [
                    pw.Text('CareLink', style: pw.TextStyle(fontSize: 10, color: PdfColors.white, fontWeight: pw.FontWeight.bold)),
                    pw.SizedBox(height: 2),
                    pw.Text('Medicine and health report', style: pw.TextStyle(fontSize: 18, color: PdfColors.white, fontWeight: pw.FontWeight.bold)),
                    pw.SizedBox(height: 4),
                    pw.Text('$periodLabel · $range', style: const pw.TextStyle(fontSize: 10, color: PdfColors.white)),
                  ],
                ),
              ),
              pw.Column(
                crossAxisAlignment: pw.CrossAxisAlignment.end,
                children: [
                  pw.Text(patientName, style: pw.TextStyle(fontSize: 12, color: PdfColors.white, fontWeight: pw.FontWeight.bold)),
                  if (condition.isNotEmpty)
                    pw.Text(condition, style: const pw.TextStyle(fontSize: 9, color: PdfColors.white)),
                  pw.SizedBox(height: 4),
                  pw.Text('Created ${stamp(now)}', style: const pw.TextStyle(fontSize: 8, color: PdfColors.white)),
                ],
              ),
            ],
          ),
        ),
        heading('Medicines'),
        if (report.due == 0)
          pw.Text('No doses were due in this period.', style: const pw.TextStyle(fontSize: 10, color: _muted))
        else ...[
          pw.Row(
            children: [
              stat('Doses taken', formatPercent(report.takenRate)),
              stat('Taken', '${report.taken} of ${report.due}', dot: _teal),
              stat('Skipped', '${report.skipped}', dot: _amber),
              stat('Not confirmed', '${report.unconfirmed}', dot: _grey),
            ],
          ),
          if (report.streak > 1) ...[
            pw.SizedBox(height: 6),
            pw.Text('${report.streak} days in a row with every dose taken.', style: const pw.TextStyle(fontSize: 9, color: _muted)),
          ],
          heading('Day by day'),
          dayChart(),
          pw.SizedBox(height: 4),
          legend([(_teal, 'Taken'), (_amber, 'Skipped'), (_grey, 'Not confirmed')]),
          heading('By medicine'),
          table(
            ['Medicine', 'Due', 'Taken', 'Skipped', 'Not confirmed', 'Taken %'],
            [
              for (final m in report.byMedicine)
                [m.name, '${m.due}', '${m.taken}', '${m.skipped}', '${m.unconfirmed}', formatPercent(m.takenRate)],
            ],
            align: const {
              1: pw.Alignment.center,
              2: pw.Alignment.center,
              3: pw.Alignment.center,
              4: pw.Alignment.center,
              5: pw.Alignment.centerRight,
            },
          ),
        ],
        if (readings.pressure.isNotEmpty) ...[
          heading('Blood pressure'),
          pw.Row(
            children: [
              stat('Average', '${reading(readings.averageSystolic!)}/${reading(readings.averageDiastolic!)} mmHg'),
              stat(
                'Highest top number',
                '${reading(readings.pressure.map((p) => p.systolic).reduce((a, b) => a > b ? a : b))} mmHg',
              ),
              stat('Readings', '${readings.pressure.length}'),
            ],
          ),
          pw.SizedBox(height: 8),
          table(
            ['Date and time', 'Systolic (top)', 'Diastolic (bottom)', 'Pulse'],
            [
              for (final p in readings.pressure.reversed)
                [stamp(p.at), reading(p.systolic), reading(p.diastolic), p.pulse == null ? '-' : reading(p.pulse!)],
            ],
            align: const {1: pw.Alignment.center, 2: pw.Alignment.center, 3: pw.Alignment.center},
          ),
        ],
        if (readings.glucose.isNotEmpty) ...[
          heading('Blood sugar'),
          pw.Row(
            children: [
              stat('Average', '${reading(readings.averageGlucose!, readings.glucoseUnit)} ${readings.glucoseUnit}'),
              stat(
                'Lowest',
                '${reading(readings.glucose.map((g) => g.value).reduce((a, b) => a < b ? a : b), readings.glucoseUnit)} ${readings.glucoseUnit}',
              ),
              stat(
                'Highest',
                '${reading(readings.glucose.map((g) => g.value).reduce((a, b) => a > b ? a : b), readings.glucoseUnit)} ${readings.glucoseUnit}',
              ),
            ],
          ),
          pw.SizedBox(height: 8),
          table(
            ['Date and time', 'Sugar (${readings.glucoseUnit})'],
            [
              for (final g in readings.glucose.reversed) [stamp(g.at), reading(g.value, readings.glucoseUnit)],
            ],
            align: const {1: pw.Alignment.center},
          ),
        ],
        if (readings.isEmpty) ...[
          heading('Health readings'),
          pw.Text('No blood pressure or sugar readings in this period.', style: const pw.TextStyle(fontSize: 10, color: _muted)),
        ],
      ],
    ),
  );
  return doc.save();
}
