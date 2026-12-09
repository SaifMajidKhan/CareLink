import 'dart:io';

import 'package:carelink_patient/connected/models/care_report.dart';
import 'package:carelink_patient/connected/utils/report_pdf.dart';
import 'package:flutter_test/flutter_test.dart';

/// Builds a sample report with a full week of fictional data and saves it to
/// build/carelink_sample_report.pdf, so the layout can be checked by eye:
///   flutter test test/report_pdf_sample_test.dart
void main() {
  test('a full week of data makes a complete PDF', () async {
    final now = DateTime(2026, 12, 9, 21);
    String key(DateTime d) =>
        '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
    const medicines = [
      ('Amlodipine 5 mg', [8]),
      ('Metformin 500 mg', [8, 20]),
      ('Losartan 50 mg', [21]),
      ('Atorvastatin 10 mg', [21]),
    ];
    final doses = <Map<String, dynamic>>[];
    var n = 0;
    for (var d = 6; d >= 0; d--) {
      final day = DateTime(now.year, now.month, now.day - d);
      for (final (name, hours) in medicines) {
        for (final hour in hours) {
          n++;
          final at = DateTime(day.year, day.month, day.day, hour);
          // Mostly taken; a few skipped or not confirmed, like real life.
          final outcome = n % 11 == 0
              ? 'skipped'
              : n % 7 == 0
              ? 'not_confirmed'
              : 'taken';
          doses.add({
            'key': '$name-$n',
            'day': key(day),
            'name': name,
            'scheduled_at': at.toIso8601String(),
            'status': outcome,
            'report': null,
          });
        }
      }
    }
    final readings = <Map<String, dynamic>>[];
    const sys = [142, 138, 135, 140, 131, 128, 133, 136, 129, 127, 134, 130, 126, 132];
    const dia = [92, 88, 86, 90, 84, 82, 85, 87, 83, 80, 86, 82, 79, 84];
    const pulse = [78, 74, 72, 76, 71, 70, 73, 75, 69, 68, 72, 70, 67, 71];
    const sugar = [148, 136, 129, 141, 122, 118, 115];
    for (var d = 6; d >= 0; d--) {
      final day = DateTime(now.year, now.month, now.day - d);
      for (var t = 0; t < 2; t++) {
        final i = (6 - d) * 2 + t;
        readings.add({
          'kind': 'blood_pressure',
          'value': sys[i],
          'secondary': dia[i],
          'pulse': pulse[i],
          'unit': 'mmHg',
          'measured_at': DateTime(day.year, day.month, day.day, t == 0 ? 8 : 20, 15).toIso8601String(),
        });
      }
      readings.add({
        'kind': 'glucose',
        'value': sugar[6 - d],
        'unit': 'mg/dL',
        'measured_at': DateTime(day.year, day.month, day.day, 7, 30).toIso8601String(),
      });
    }
    final report = AdherenceReport(doses, today: now, days: 7);
    final summary = ReadingSummary(readings, today: now, days: 7);
    final bytes = await buildReportPdf(
      report: report,
      readings: summary,
      periodLabel: 'Last 7 days',
      patientName: 'Amina Khan',
      condition: 'Hypertension · Type 2 diabetes',
      doses: doses,
      created: now,
    );
    final file = File('build/carelink_sample_report.pdf');
    await file.parent.create(recursive: true);
    await file.writeAsBytes(bytes);
    expect(String.fromCharCodes(bytes.take(4)), '%PDF');
    // ignore: avoid_print
    print('Saved ${file.absolute.path}');
  });
}
