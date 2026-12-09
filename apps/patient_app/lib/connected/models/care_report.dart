import '../utils/care_format.dart';

/// Reporting summaries for the Reports screen.
///
/// Everything here counts what the patient recorded in CareLink. A dose with
/// no report is "not confirmed"; it is never counted as skipped or missed.
/// Doses that are still upcoming are left out.

String _key(DateTime date) =>
    '${date.year}-${date.month.toString().padLeft(2, '0')}-${date.day.toString().padLeft(2, '0')}';

String _outcome(Map<String, dynamic> dose) {
  final report = dose['report'];
  final status = report is Map ? report['outcome'] ?? dose['status'] : dose['status'];
  return '$status';
}

/// Whole-number percentage, or a dash when nothing was due.
String formatPercent(double? rate) => rate == null ? '–' : '${(rate * 100).round()}%';

class DoseCount {
  int taken = 0, skipped = 0, unconfirmed = 0;
  int get due => taken + skipped + unconfirmed;
  double? get takenRate => due == 0 ? null : taken / due;

  void add(String outcome) {
    switch (outcome) {
      case 'taken':
        taken++;
      case 'skipped':
        skipped++;
      default:
        unconfirmed++;
    }
  }
}

class DayCount extends DoseCount {
  DayCount(this.date);
  final DateTime date;
  bool get allTaken => due > 0 && taken == due;
}

class MedicineCount extends DoseCount {
  MedicineCount(this.name);
  final String name;
}

/// A report period, like YouTube Studio's: the last 24 hours or N days.
class ReportPeriod {
  const ReportPeriod(this.days, this.label, {this.hours24 = false});
  final int days;
  final String label;

  /// Count doses scheduled in the 24 hours before now, not whole days.
  final bool hours24;

  static const all = [
    ReportPeriod(2, 'Last 24 hours', hours24: true),
    ReportPeriod(3, 'Last 3 days'),
    ReportPeriod(7, 'Last 7 days'),
    ReportPeriod(14, 'Last 14 days'),
    ReportPeriod(30, 'Last 30 days'),
  ];
}

class AdherenceReport extends DoseCount {
  AdherenceReport(
    Iterable<Map<String, dynamic>> doses, {
    required DateTime today,
    required this.days,
    this.hours24 = false,
  }) {
    end = DateTime(today.year, today.month, today.day);
    start = DateTime(end.year, end.month, end.day - days + 1);
    since = hours24 ? today.subtract(const Duration(hours: 24)) : start;
    final byDay = <String, DayCount>{};
    for (var i = 0; i < days; i++) {
      final date = DateTime(start.year, start.month, start.day + i);
      final count = DayCount(date);
      daily.add(count);
      byDay[_key(date)] = count;
    }
    final medicines = <String, MedicineCount>{};
    for (final dose in doses) {
      final day = byDay['${dose['day']}'];
      if (day == null) continue;
      if (hours24) {
        // Only doses scheduled within the last 24 hours.
        final at = DateTime.tryParse('${dose['scheduled_at']}')?.toLocal();
        if (at == null || at.isBefore(since) || at.isAfter(today)) continue;
      }
      final outcome = _outcome(dose);
      if (outcome == 'upcoming') continue;
      final name = '${dose['name'] ?? 'Medicine'}'.trim();
      final medicine = medicines.putIfAbsent(
        name.toLowerCase(),
        () => MedicineCount(name.isEmpty ? 'Medicine' : name),
      );
      day.add(outcome);
      medicine.add(outcome);
      add(outcome);
    }
    byMedicine = medicines.values.toList()
      ..sort((a, b) => a.name.toLowerCase().compareTo(b.name.toLowerCase()));
  }

  final int days;
  final bool hours24;
  late final DateTime start, end, since;
  final daily = <DayCount>[];
  late final List<MedicineCount> byMedicine;

  /// Days in a row (ending today) on which every due dose was reported taken.
  /// Today does not break the run while its doses are only unconfirmed.
  int get streak {
    var count = 0;
    for (var i = daily.length - 1; i >= 0; i--) {
      final day = daily[i];
      if (day.due == 0) continue;
      if (day.allTaken) {
        count++;
        continue;
      }
      if (i == daily.length - 1 && day.skipped == 0) continue;
      break;
    }
    return count;
  }
}

class PressurePoint {
  PressurePoint(this.at, this.systolic, this.diastolic, [this.pulse]);
  final DateTime at;
  final double systolic, diastolic;
  final double? pulse;
}

class GlucosePoint {
  GlucosePoint(this.at, this.value);
  final DateTime at;
  final double value;
}

class ReadingSummary {
  ReadingSummary(
    Iterable<dynamic> rows, {
    required DateTime today,
    required int days,
    bool hours24 = false,
  }) {
    final from = hours24
        ? today.subtract(const Duration(hours: 24))
        : DateTime(today.year, today.month, today.day - days + 1);
    final until = DateTime(today.year, today.month, today.day + 1);
    final glucoseByUnit = <String, List<GlucosePoint>>{};
    for (final row in rows) {
      if (row is! Map) continue;
      final at = DateTime.tryParse('${row['measured_at']}')?.toLocal();
      final value = row['value'];
      if (at == null || value is! num) continue;
      if (at.isBefore(from) || !at.isBefore(until)) continue;
      if (row['kind'] == 'blood_pressure' && row['secondary'] is num) {
        pressure.add(
          PressurePoint(
            at,
            value.toDouble(),
            (row['secondary'] as num).toDouble(),
            row['pulse'] is num ? (row['pulse'] as num).toDouble() : null,
          ),
        );
      } else if (row['kind'] == 'glucose') {
        glucoseByUnit
            .putIfAbsent('${row['unit']}', () => [])
            .add(GlucosePoint(at, value.toDouble()));
      }
    }
    pressure.sort((a, b) => a.at.compareTo(b.at));
    // Mixed glucose units are not converted: the most-used unit is shown.
    if (glucoseByUnit.isNotEmpty) {
      final unit = glucoseByUnit.entries.reduce(
        (a, b) => b.value.length > a.value.length ? b : a,
      );
      glucoseUnit = unit.key;
      glucose.addAll(unit.value..sort((a, b) => a.at.compareTo(b.at)));
      otherGlucoseUnits = glucoseByUnit.length - 1;
    }
  }

  final pressure = <PressurePoint>[];
  final glucose = <GlucosePoint>[];
  String glucoseUnit = 'mg/dL';
  int otherGlucoseUnits = 0;

  bool get isEmpty => pressure.isEmpty && glucose.isEmpty;
  double? get averageSystolic => _average(pressure.map((p) => p.systolic));
  double? get averageDiastolic => _average(pressure.map((p) => p.diastolic));
  double? get averageGlucose => _average(glucose.map((g) => g.value));

  static double? _average(Iterable<double> values) =>
      values.isEmpty ? null : values.reduce((a, b) => a + b) / values.length;
}

/// Rounds a reading for display: whole numbers for mmHg and mg/dL,
/// one decimal place for mmol/L.
String formatReading(double value, {String unit = ''}) =>
    unit == 'mmol/L' ? value.toStringAsFixed(1) : value.round().toString();

/// A plain-text summary the patient can paste into a message to a doctor.
String reportText(AdherenceReport report, ReadingSummary readings) {
  final lines = <String>[
    'CareLink report: ${report.hours24 ? 'last 24 hours' : 'last ${report.days} days'} '
        '(${CareFormat.date(report.start)} – ${CareFormat.date(report.end, year: true)})',
    '',
    report.due == 0
        ? 'No doses were due in this period.'
        : 'Doses reported taken: ${report.taken} of ${report.due} (${formatPercent(report.takenRate)})',
  ];
  if (report.due > 0) {
    lines.add('Skipped: ${report.skipped} · Not confirmed: ${report.unconfirmed}');
    lines.add('');
    lines.add('By medicine:');
    for (final medicine in report.byMedicine) {
      lines.add(
        '- ${medicine.name}: ${medicine.taken} of ${medicine.due} taken (${formatPercent(medicine.takenRate)})',
      );
    }
  }
  if (readings.pressure.isNotEmpty) {
    lines.add('');
    lines.add(
      'Blood pressure: average ${formatReading(readings.averageSystolic!)}/${formatReading(readings.averageDiastolic!)} mmHg '
      '(${readings.pressure.length} ${readings.pressure.length == 1 ? 'reading' : 'readings'})',
    );
  }
  if (readings.glucose.isNotEmpty) {
    lines.add(
      '${readings.pressure.isEmpty ? '\n' : ''}Blood glucose: average '
      '${formatReading(readings.averageGlucose!, unit: readings.glucoseUnit)} ${readings.glucoseUnit} '
      '(${readings.glucose.length} ${readings.glucose.length == 1 ? 'reading' : 'readings'})',
    );
  }
  lines.add('');
  lines.add(
    'Recorded by the patient in CareLink. A dose with no report is "not confirmed", not missed. This is not a diagnosis.',
  );
  return lines.join('\n');
}
