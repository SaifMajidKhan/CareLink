/// One medicine read from a prescription photo.
///
/// A draft is never saved by itself: the patient edits it, confirms it, and
/// only then is it turned into a schedule request.
class PrescriptionDraft {
  PrescriptionDraft({
    required this.id,
    required this.readName,
    required this.name,
    required this.match,
    required this.suggestions,
    required this.strength,
    required this.frequencyText,
    required this.times,
    required this.asNeeded,
    required this.durationText,
    required this.durationDays,
    required this.instructions,
    required this.lineText,
    required this.confidence,
    required this.notes,
    this.injection = false,
    this.clinic = false,
  });

  factory PrescriptionDraft.fromJson(Map<String, dynamic> json) {
    List<String> strings(Object? value) =>
        value is List ? value.map((item) => '$item').toList() : <String>[];
    return PrescriptionDraft(
      id: '${json['id']}',
      readName: '${json['read_name'] ?? ''}',
      name: '${json['name'] ?? ''}',
      match: '${json['match'] ?? 'unknown'}',
      suggestions: strings(json['suggestions']),
      strength: '${json['strength'] ?? ''}',
      frequencyText: '${json['frequency_text'] ?? ''}',
      times: strings(json['times'])..sort(),
      asNeeded: json['as_needed'] == true,
      durationText: '${json['duration_text'] ?? ''}',
      durationDays: json['duration_days'] is int ? json['duration_days'] : null,
      instructions: '${json['instructions'] ?? ''}',
      lineText: '${json['line_text'] ?? ''}',
      confidence: (json['confidence'] as num?)?.toDouble() ?? 0,
      notes: strings(json['notes']),
      injection: json['injection'] == true,
      clinic: json['clinic'] == true,
    );
  }

  final String id;
  final String readName;
  String name;
  final String match; // matched | check | unknown
  final List<String> suggestions;
  String strength;
  final String frequencyText;
  final List<String> times;
  final bool asNeeded;
  final String durationText;
  int? durationDays;
  String instructions;
  final String lineText;
  final double confidence;
  final List<String> notes;

  /// Read as an injection ("Inj.").
  final bool injection;

  /// Usually given at a hospital or clinic (most injections, "stat" doses).
  /// Shown separately and only added if the patient chooses.
  final bool clinic;

  /// The patient has checked this medicine against the paper prescription.
  bool confirmed = false;

  /// Set after the schedule has been created, so a retry never adds it twice.
  bool saved = false;

  bool get needsAttention => match != 'matched' || notes.isNotEmpty;

  /// Text shown as the schedule's dose and instructions.
  String get doseText => [
    strength.trim(),
    instructions.trim(),
    if (frequencyText.trim().isNotEmpty) '(${frequencyText.trim()})',
  ].where((part) => part.isNotEmpty).join(' · ');

  /// Why this draft cannot be added yet, or null when it is ready.
  String? get problem {
    if (name.trim().isEmpty) return 'Enter the medicine name.';
    if (times.isEmpty) return 'Add at least one daily time.';
    if (doseText.isEmpty) return 'Enter the dose from your prescription.';
    return null;
  }

  Map<String, dynamic> toSchedule({
    required DateTime start,
    required String timezone,
    required String Function(DateTime) dayKey,
  }) {
    final days = durationDays;
    return {
      'name': name.trim(),
      'instructions': doseText,
      'times': [...times]..sort(),
      'start': dayKey(start),
      'end': days == null || days < 1
          ? null
          : dayKey(start.add(Duration(days: days - 1))),
      'timezone': timezone,
    };
  }
}
