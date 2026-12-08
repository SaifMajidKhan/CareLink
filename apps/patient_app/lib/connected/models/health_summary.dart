import '../data/health_source.dart';
import 'care_report.dart';

class DailySteps {
  const DailySteps(this.date, this.steps);
  final DateTime date;
  final int steps;
}

/// Friendly names for apps that commonly share data through Health Connect.
String healthSourceName(String source) {
  const names = {
    'com.sec.android.app.shealth': 'Samsung Health',
    'com.mi.health': 'Mi Fitness',
    'com.xiaomi.wearable': 'Mi Fitness',
    'com.xiaomi.hm.health': 'Zepp Life',
    'com.huami.watch.hmwatchmanager': 'Zepp',
    'com.google.android.apps.fitness': 'Google Fit',
    'com.fitbit.FitbitMobile': 'Fitbit',
    'com.huawei.health': 'Huawei Health',
    'com.google.android.apps.healthdata': 'Health Connect',
    'com.carelinkteam.patient': 'CareLink',
  };
  final trimmed = source.trim();
  if (trimmed.isEmpty) return 'Another health app';
  return names[trimmed] ?? trimmed;
}

/// Steps and vitals read from the phone. Nothing here leaves the phone.
class HealthSummary {
  HealthSummary({required this.steps, required List<HealthSample> samples}) {
    final systolic = <DateTime, HealthSample>{};
    final diastolic = <DateTime, HealthSample>{};
    for (final sample in samples) {
      switch (sample.kind) {
        case 'heart_rate':
          heartRate.add(sample);
        case 'systolic':
          systolic[sample.at] = sample;
        case 'diastolic':
          diastolic[sample.at] = sample;
        case 'glucose':
          glucose.add(GlucosePoint(sample.at, sample.value));
        default:
          continue;
      }
      sources.add(healthSourceName(sample.source));
    }
    // Health Connect stores one blood-pressure record as two values with the
    // same time; pair them back together.
    for (final entry in systolic.entries) {
      final low = diastolic[entry.key];
      if (low != null) {
        pressure.add(PressurePoint(entry.key, entry.value.value, low.value));
      }
    }
    heartRate.sort((a, b) => a.at.compareTo(b.at));
    pressure.sort((a, b) => a.at.compareTo(b.at));
    glucose.sort((a, b) => a.at.compareTo(b.at));
  }

  final List<DailySteps> steps;
  final heartRate = <HealthSample>[];
  final pressure = <PressurePoint>[];
  final glucose = <GlucosePoint>[];
  final sources = <String>{};

  int get todaySteps => steps.isEmpty ? 0 : steps.last.steps;
  int get totalSteps => steps.fold(0, (sum, day) => sum + day.steps);

  /// Average over days that have any steps, so days without a phone or
  /// watch do not pull the average down.
  int? get averageSteps {
    final counted = steps.where((day) => day.steps > 0).toList();
    if (counted.isEmpty) return null;
    return (counted.fold(0, (sum, day) => sum + day.steps) / counted.length).round();
  }

  double? get averageHeartRate => heartRate.isEmpty
      ? null
      : heartRate.map((s) => s.value).reduce((a, b) => a + b) / heartRate.length;
  double? get lowestHeartRate =>
      heartRate.isEmpty ? null : heartRate.map((s) => s.value).reduce((a, b) => a < b ? a : b);
  double? get highestHeartRate =>
      heartRate.isEmpty ? null : heartRate.map((s) => s.value).reduce((a, b) => a > b ? a : b);

  bool get isEmpty =>
      totalSteps == 0 && heartRate.isEmpty && pressure.isEmpty && glucose.isEmpty;
}

/// Formats 12345 as 12,345.
String formatCount(int value) {
  final digits = value.toString();
  final out = StringBuffer();
  for (var i = 0; i < digits.length; i++) {
    if (i > 0 && (digits.length - i) % 3 == 0) out.write(',');
    out.write(digits[i]);
  }
  return out.toString();
}
