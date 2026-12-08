import 'dart:io' show Platform;

import 'package:device_info_plus/device_info_plus.dart';
import 'package:health/health.dart';

/// One reading from the phone's health store (Health Connect).
class HealthSample {
  const HealthSample(this.kind, this.value, this.at, this.source);

  /// `heart_rate`, `systolic`, `diastolic` or `glucose` (mg/dL).
  final String kind;
  final double value;
  final DateTime at;

  /// The app that wrote the reading, for example `com.sec.android.app.shealth`.
  final String source;
}

enum HealthAvailability { available, needsUpdate, unavailable }

/// Read-only access to the phone's health data.
///
/// The screens use this interface instead of the plugin, so they can be tested
/// with a fake and the plugin can be replaced later without touching the UI.
abstract class HealthSource {
  Future<HealthAvailability> availability();
  Future<void> install();

  /// Shows the system permission screen. True when anything was allowed.
  Future<bool> connect();
  Future<bool> isConnected();

  /// Total steps between [from] and [to], counted once even when a phone and
  /// a watch both record them.
  Future<int> steps(DateTime from, DateTime to);
  Future<List<HealthSample>> samples(DateTime from, DateTime to);

  /// Phone maker and brand (for example "samsung", "Xiaomi Redmi"), used to
  /// show setup steps for that phone.
  Future<String> deviceMaker();
}

/// Google Health Connect (Android). Samsung Health, Mi Fitness, Fitbit and
/// most watches share their data through it once the patient allows it.
class HealthConnectSource implements HealthSource {
  final _health = Health();
  bool _configured = false;

  static const _vitals = {
    HealthDataType.HEART_RATE: 'heart_rate',
    HealthDataType.BLOOD_PRESSURE_SYSTOLIC: 'systolic',
    HealthDataType.BLOOD_PRESSURE_DIASTOLIC: 'diastolic',
    HealthDataType.BLOOD_GLUCOSE: 'glucose',
  };
  static final _types = [HealthDataType.STEPS, ..._vitals.keys];
  static List<HealthDataAccess> _read(int count) =>
      List.filled(count, HealthDataAccess.READ);

  Future<void> _ready() async {
    if (_configured) return;
    await _health.configure();
    _configured = true;
  }

  @override
  Future<String> deviceMaker() async {
    if (!Platform.isAndroid) return '';
    try {
      final info = await DeviceInfoPlugin().androidInfo;
      return '${info.manufacturer} ${info.brand}';
    } catch (_) {
      return '';
    }
  }

  @override
  Future<HealthAvailability> availability() async {
    if (!Platform.isAndroid) return HealthAvailability.unavailable;
    try {
      await _ready();
      final Object? status = await _health.getHealthConnectSdkStatus();
      if (status == HealthConnectSdkStatus.sdkAvailable) {
        return HealthAvailability.available;
      }
      if (status == HealthConnectSdkStatus.sdkUnavailableProviderUpdateRequired) {
        return HealthAvailability.needsUpdate;
      }
    } catch (_) {
      // Treated as unavailable below.
    }
    return HealthAvailability.unavailable;
  }

  @override
  Future<void> install() async {
    await _ready();
    await _health.installHealthConnect();
  }

  @override
  Future<bool> connect() async {
    await _ready();
    return _health.requestAuthorization(
      _types,
      permissions: _read(_types.length),
    );
  }

  @override
  Future<bool> isConnected() async {
    await _ready();
    for (final type in _types) {
      try {
        final Object? granted = await _health.hasPermissions(
          [type],
          permissions: _read(1),
        );
        if (granted == true) return true;
      } catch (_) {
        // Check the next type.
      }
    }
    return false;
  }

  @override
  Future<int> steps(DateTime from, DateTime to) async {
    await _ready();
    // Errors are passed on so the screen can say what went wrong
    // (for example, the Steps permission is off) instead of showing 0.
    return _health.getTotalStepsInInterval(from, to);
  }

  @override
  Future<List<HealthSample>> samples(DateTime from, DateTime to) async {
    await _ready();
    final result = <HealthSample>[];
    // One type at a time, so a type the patient did not allow does not hide
    // the others.
    for (final entry in _vitals.entries) {
      try {
        final points = _health.removeDuplicates(
          await _health.getHealthDataFromTypes(
            types: [entry.key],
            startTime: from,
            endTime: to,
          ),
        );
        for (final point in points) {
          final value = point.value;
          if (value is! NumericHealthValue) continue;
          result.add(
            HealthSample(
              entry.value,
              value.numericValue.toDouble(),
              point.dateFrom,
              point.sourceName,
            ),
          );
        }
      } catch (_) {
        // Not allowed or not available: leave this type out.
      }
    }
    return result;
  }
}
