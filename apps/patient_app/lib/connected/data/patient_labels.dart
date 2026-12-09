import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

/// A caregiver's private label for one person, such as "Father" or
/// "Bed 4, Ward B". It is kept only on the caregiver's phone; the patient
/// never sees it.
class PatientLabel {
  const PatientLabel({this.relation = '', this.note = '', this.mark = 0});

  /// A chosen relation or role, e.g. Father, Son, Patient.
  final String relation;

  /// A short free-text tag, e.g. "Abbu" or "Bed 4, Ward B".
  final String note;

  /// Colour mark index into [PatientLabel.marks]; 0 means none.
  final int mark;

  static const relations = [
    'Father',
    'Mother',
    'Husband',
    'Wife',
    'Son',
    'Daughter',
    'Brother',
    'Sister',
    'Grandparent',
    'Relative',
    'Friend',
    'Patient',
  ];

  /// 0 is "no mark".
  static const marks = [
    0x00000000,
    0xFFDC2626,
    0xFFD97706,
    0xFF16A34A,
    0xFF2563EB,
    0xFF7C3AED,
  ];
  static const markNames = ['None', 'Red', 'Amber', 'Green', 'Blue', 'Purple'];

  bool get isEmpty => relation.trim().isEmpty && note.trim().isEmpty && mark == 0;

  Map<String, Object> toJson() => {'relation': relation, 'note': note, 'mark': mark};

  factory PatientLabel.fromJson(Object? json) {
    if (json is! Map) return const PatientLabel();
    final mark = json['mark'];
    return PatientLabel(
      relation: '${json['relation'] ?? ''}',
      note: '${json['note'] ?? ''}',
      mark: mark is int && mark >= 0 && mark < marks.length ? mark : 0,
    );
  }
}

/// Stores labels per caregiver account on this phone.
class PatientLabels {
  PatientLabels(String accountId, {FlutterSecureStorage? storage})
    : _key = 'carelink_patient_labels_$accountId',
      _storage = storage ?? const FlutterSecureStorage(),
      _persist = true;

  /// Keeps labels in memory only (used in tests and previews).
  PatientLabels.memory() : _key = '', _storage = null, _persist = false;

  final String _key;
  final FlutterSecureStorage? _storage;
  final bool _persist;
  Map<String, PatientLabel>? _cache;

  Future<Map<String, PatientLabel>> load() async {
    if (_cache != null) return Map.of(_cache!);
    final labels = <String, PatientLabel>{};
    if (_persist) {
      try {
        final raw = await _storage!.read(key: _key);
        final data = raw == null ? null : jsonDecode(raw);
        if (data is Map) {
          data.forEach((id, value) => labels['$id'] = PatientLabel.fromJson(value));
        }
      } catch (_) {
        // Labels are a convenience; the list still works without them.
      }
    }
    _cache = labels;
    return Map.of(labels);
  }

  Future<void> save(String patientId, PatientLabel label) async {
    final labels = await load();
    if (label.isEmpty) {
      labels.remove(patientId);
    } else {
      labels[patientId] = label;
    }
    _cache = labels;
    if (!_persist) return;
    try {
      await _storage!.write(
        key: _key,
        value: jsonEncode(labels.map((id, value) => MapEntry(id, value.toJson()))),
      );
    } catch (_) {
      // Kept in memory for this session if the phone storage is unavailable.
    }
  }
}
