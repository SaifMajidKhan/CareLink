import 'package:carelink_patient/connected/models/care_report.dart';
import 'package:flutter_test/flutter_test.dart';

final today = DateTime(2026, 12, 8, 21);

Map<String, dynamic> dose(String day, String status, {String name = 'Amlodipine', String? reported}) => {
  'key': '$name|$day|$status',
  'day': day,
  'name': name,
  'status': status,
  'report': reported == null ? null : {'outcome': reported},
};

void main() {
  test('counts reported outcomes; unanswered doses are not confirmed, never skipped', () {
    final report = AdherenceReport([
      dose('2026-12-06', 'taken'),
      dose('2026-12-07', 'skipped'),
      dose('2026-12-07', 'not_confirmed'),
      dose('2026-12-08', 'taken', name: 'Metformin'),
    ], today: today, days: 7);
    expect(report.due, 4);
    expect(report.taken, 2);
    expect(report.skipped, 1);
    expect(report.unconfirmed, 1);
    expect(formatPercent(report.takenRate), '50%');
    expect(report.daily, hasLength(7));
    expect(report.start, DateTime(2026, 12, 2));
    expect(report.daily.last.date, DateTime(2026, 12, 8));
  });

  test('upcoming doses and doses outside the period are left out', () {
    final report = AdherenceReport([
      dose('2026-12-08', 'upcoming'),
      dose('2026-12-01', 'taken'),
      dose('2026-12-09', 'not_confirmed'),
    ], today: today, days: 7);
    expect(report.due, 0);
    expect(formatPercent(report.takenRate), '–');
  });

  test('a report saved on the phone counts before it is uploaded', () {
    final report = AdherenceReport([
      dose('2026-12-08', 'not_confirmed', reported: 'taken'),
    ], today: today, days: 7);
    expect(report.taken, 1);
  });

  test('results are grouped by medicine', () {
    final report = AdherenceReport([
      dose('2026-12-07', 'taken', name: 'Metformin'),
      dose('2026-12-08', 'skipped', name: 'metformin '),
      dose('2026-12-08', 'taken', name: 'Amlodipine'),
    ], today: today, days: 7);
    expect(report.byMedicine.map((m) => m.name), ['Amlodipine', 'Metformin']);
    final metformin = report.byMedicine.last;
    expect(metformin.taken, 1);
    expect(metformin.due, 2);
    expect(formatPercent(metformin.takenRate), '50%');
  });

  test('streak counts full days and is not broken by an unfinished today', () {
    final report = AdherenceReport([
      dose('2026-12-05', 'skipped'),
      dose('2026-12-06', 'taken'),
      dose('2026-12-07', 'taken'),
      dose('2026-12-08', 'not_confirmed'),
    ], today: today, days: 7);
    expect(report.streak, 2);
    final broken = AdherenceReport([
      dose('2026-12-07', 'taken'),
      dose('2026-12-08', 'skipped'),
    ], today: today, days: 7);
    expect(broken.streak, 0);
  });

  test('readings are averaged within the period; glucose units are not mixed', () {
    final readings = ReadingSummary([
      {'kind': 'blood_pressure', 'value': 130, 'secondary': 80, 'unit': 'mmHg', 'measured_at': '2026-12-07T08:00:00'},
      {'kind': 'blood_pressure', 'value': 140, 'secondary': 90, 'unit': 'mmHg', 'measured_at': '2026-12-08T08:00:00'},
      {'kind': 'blood_pressure', 'value': 200, 'secondary': 120, 'unit': 'mmHg', 'measured_at': '2026-11-01T08:00:00'},
      {'kind': 'glucose', 'value': 110, 'unit': 'mg/dL', 'measured_at': '2026-12-07T09:00:00'},
      {'kind': 'glucose', 'value': 130, 'unit': 'mg/dL', 'measured_at': '2026-12-08T09:00:00'},
      {'kind': 'glucose', 'value': 6.1, 'unit': 'mmol/L', 'measured_at': '2026-12-08T10:00:00'},
    ], today: today, days: 7);
    expect(readings.pressure, hasLength(2));
    expect(readings.averageSystolic, 135);
    expect(readings.averageDiastolic, 85);
    expect(readings.glucoseUnit, 'mg/dL');
    expect(readings.averageGlucose, 120);
    expect(readings.otherGlucoseUnits, 1);
    expect(formatReading(6.14, unit: 'mmol/L'), '6.1');
  });

  test('the copied report states the figures and their limits', () {
    final text = reportText(
      AdherenceReport([
        dose('2026-12-07', 'taken'),
        dose('2026-12-08', 'not_confirmed'),
      ], today: today, days: 7),
      ReadingSummary([
        {'kind': 'blood_pressure', 'value': 128, 'secondary': 82, 'unit': 'mmHg', 'measured_at': '2026-12-08T08:00:00'},
      ], today: today, days: 7),
    );
    expect(text, contains('last 7 days (2 Dec – 8 Dec 2026)'));
    expect(text, contains('Doses reported taken: 1 of 2 (50%)'));
    expect(text, contains('- Amlodipine: 1 of 2 taken (50%)'));
    expect(text, contains('Blood pressure: average 128/82 mmHg (1 reading)'));
    expect(text, contains('not a diagnosis'));
  });
}
