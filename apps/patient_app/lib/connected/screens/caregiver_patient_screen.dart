import 'dart:async';

import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/account_store.dart';
import '../data/api_client.dart';
import '../data/patient_labels.dart';
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import '../widgets/health_colors.dart';
import '../widgets/patient_label.dart';
import '../widgets/risk_card.dart';
import '../widgets/skeleton.dart';
import '../widgets/heart_refresh.dart';

/// Approved caregiver view of one person: today's medicines in compact rows,
/// the experimental risk line, and their latest BP and sugar.
/// Shared records are fetched online and not cached. Read-only.
class CaregiverPatientScreen extends StatefulWidget {
  const CaregiverPatientScreen({
    super.key,
    required this.api,
    required this.patientId,
    required this.name,
    this.connectionId,
    this.labels,
  });

  final ApiClient api;
  final String patientId, name;

  /// Needed for care notes; without it the notes section is hidden.
  final String? connectionId;

  /// The caregiver's private labels; without it the label editor is hidden.
  final PatientLabels? labels;

  @override
  State<CaregiverPatientScreen> createState() => _CaregiverPatientScreenState();
}

class _CaregiverPatientScreenState extends State<CaregiverPatientScreen>
    with WidgetsBindingObserver {
  List<Map<String, dynamic>> _doses = [];
  List<Map<String, dynamic>> _readings = [];
  List<Map<String, dynamic>> _notes = [];
  final _note = TextEditingController();
  bool _sending = false;
  String? _noteError;
  String? _error;
  bool _loading = false;
  int _loadNumber = 0;
  DateTime? _updated;
  PatientLabel _label = const PatientLabel();

  String get _first => widget.name.trim().split(' ').first;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _load();
    widget.labels?.load().then((labels) {
      if (mounted) setState(() => _label = labels[widget.patientId] ?? const PatientLabel());
    });
  }

  Future<void> _editLabel() async {
    final store = widget.labels;
    if (store == null) return;
    final label = await showPatientLabelSheet(context, name: widget.name, current: _label);
    if (label == null || !mounted) return;
    await store.save(widget.patientId, label);
    if (mounted) setState(() => _label = label);
  }

  /// Deep green card, like the patient's own next-dose card: who it is,
  /// their label, and today's doses as a ring.
  Widget _header(TextTheme text, int taken, int total) {
    const mint = Color(0xFFCCFBF1);
    return Container(
      key: const ValueKey('caregiver-patient-header'),
      padding: const EdgeInsets.fromLTRB(16, 16, 8, 16),
      decoration: BoxDecoration(color: AppTheme.tealDark, borderRadius: BorderRadius.circular(22)),
      child: Row(
        children: [
          Semantics(
            label: '$taken of $total taken today',
            child: SizedBox(
              width: 64,
              height: 64,
              child: Stack(
                alignment: Alignment.center,
                children: [
                  SizedBox.expand(
                    child: CircularProgressIndicator(
                      value: total == 0 ? 0 : taken / total,
                      strokeWidth: 7,
                      strokeCap: StrokeCap.round,
                      backgroundColor: const Color(0xFF2C7A74),
                      color: const Color(0xFF99F6E4),
                    ),
                  ),
                  ExcludeSemantics(
                    child: Padding(
                      padding: const EdgeInsets.all(12),
                      child: FittedBox(
                        child: Text(
                          '$taken/$total',
                          style: const TextStyle(color: Colors.white, fontSize: 16, fontWeight: FontWeight.w700),
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(width: 14),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  widget.name,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: text.titleLarge?.copyWith(color: Colors.white, fontWeight: FontWeight.w700),
                ),
                if (_label.relation.isNotEmpty || _label.note.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  LabelTags(label: _label, onDark: true),
                ],
                const SizedBox(height: 4),
                Text(
                  [
                    CareFormat.longDate(DateTime.now()),
                    if (_updated != null) 'updated ${CareFormat.time(_updated!)}',
                  ].join(' · '),
                  style: text.bodySmall?.copyWith(color: mint),
                ),
              ],
            ),
          ),
          if (widget.labels != null)
            IconButton(
              key: const ValueKey('patient-label-edit'),
              tooltip: _label.isEmpty ? 'Add a label' : 'Edit label',
              onPressed: _editLabel,
              icon: Icon(_label.isEmpty ? Icons.sell_outlined : Icons.sell_rounded, color: mint),
            ),
        ],
      ),
    );
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _note.dispose();
    super.dispose();
  }

  Future<void> _loadNotes() async {
    final link = widget.connectionId;
    if (link == null) return;
    try {
      final rows = await widget.api.call('GET', '/connections/${Uri.encodeComponent(link)}/notes');
      if (rows is List && mounted) {
        setState(() => _notes = rows.whereType<Map<String, dynamic>>().toList());
      }
    } catch (_) {
      // Notes are optional.
    }
  }

  Future<void> _sendNote() async {
    final link = widget.connectionId;
    final text = _note.text.trim();
    if (link == null || text.isEmpty || _sending) return;
    setState(() {
      _sending = true;
      _noteError = null;
    });
    try {
      await widget.api.call('POST', '/connections/${Uri.encodeComponent(link)}/notes', {'text': text});
      _note.clear();
      FocusManager.instance.primaryFocus?.unfocus();
      await _loadNotes();
    } on ApiFailure catch (error) {
      if (mounted) setState(() => _noteError = error.message);
    } catch (_) {
      if (mounted) setState(() => _noteError = 'The note could not be sent. Check your internet and try again.');
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _load();
  }

  Future<void> _load() async {
    final load = ++_loadNumber;
    setState(() {
      _loading = true;
      _error = null;
      _doses = [];
    });
    final day = dayKey(DateTime.now());
    final id = Uri.encodeComponent(widget.patientId);
    try {
      final result = await widget.api.call('GET', '/patients/$id/doses?start=$day&end=$day');
      if (result is! List) throw ApiFailure('Could not load shared updates.');
      if (mounted && load == _loadNumber) {
        setState(() {
          _doses = result.whereType<Map<String, dynamic>>().toList();
          _updated = DateTime.now();
        });
      }
    } on ApiFailure catch (error) {
      if (mounted && load == _loadNumber) {
        setState(() {
          _error = error.status == 403
              ? 'This patient has not approved access, or the connection has ended.'
              : error.message;
          _readings = [];
        });
      }
    } finally {
      if (mounted && load == _loadNumber) setState(() => _loading = false);
    }
    if (_error != null) return;
    unawaited(_loadNotes());
    // Readings are optional: hide them if they cannot be loaded.
    try {
      final rows = await widget.api.call('GET', '/patients/$id/readings');
      if (rows is List && mounted && load == _loadNumber) {
        setState(() => _readings = rows.whereType<Map<String, dynamic>>().toList());
      }
    } catch (_) {
      if (mounted && load == _loadNumber) setState(() => _readings = []);
    }
  }

  Map<String, dynamic>? _latest(String kind) {
    final rows = _readings.where((r) => r['kind'] == kind).toList()
      ..sort((a, b) => '${b['measured_at']}'.compareTo('${a['measured_at']}'));
    return rows.isEmpty ? null : rows.first;
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final taken = _doses.where((d) {
      final report = d['report'];
      return (report is Map ? report['outcome'] : d['status']) == 'taken';
    }).length;
    final doses = [..._doses]
      ..sort((a, b) => '${a['scheduled_at']}'.compareTo('${b['scheduled_at']}'));
    final bp = _latest('blood_pressure'), sugar = _latest('glucose');
    return Scaffold(
      appBar: AppBar(title: Text(_first)),
      body: HeartRefresh(
        onRefresh: _load,
        child: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(16, 4, 16, 28),
          children: [
            _header(text, taken, _doses.length),
            const SizedBox(height: 12),
            if (_loading && _doses.isEmpty && _error == null)
              const CardSkeleton(rows: 4, title: false)
            else if (_error != null)
              Semantics(liveRegion: true, child: CareNotice(_error!, error: true))
            else ...[
              RiskLine(
                key: ValueKey('risk-$_loadNumber'),
                api: widget.api,
                patientId: widget.patientId,
              ),
              const SizedBox(height: 8),
              CareCard(
                key: const ValueKey('caregiver-today'),
                padding: EdgeInsets.zero,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Padding(
                      padding: const EdgeInsets.fromLTRB(14, 12, 14, 8),
                      child: Row(
                        children: [
                          Expanded(
                            child: Text("Today's medicines", style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
                          ),
                          if (doses.isNotEmpty)
                            Text('$taken of ${doses.length} taken', style: text.labelLarge?.copyWith(color: AppTheme.tealDark, fontWeight: FontWeight.w700)),
                        ],
                      ),
                    ),
                    if (doses.isEmpty && !_loading)
                      Padding(
                        padding: const EdgeInsets.fromLTRB(14, 0, 14, 14),
                        child: Text(
                          'No medicines are scheduled for today.',
                          style: text.bodyMedium?.copyWith(color: AppTheme.muted),
                        ),
                      ),
                    for (final dose in doses)
                      DecoratedBox(
                        decoration: const BoxDecoration(border: Border(top: BorderSide(color: Color(0xFFEEF2F1)))),
                        child: _DoseRow(dose: dose),
                      ),
                  ],
                ),
              ),
              const SizedBox(height: 12),
              IntrinsicHeight(
                child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Expanded(
                    child: _ReadingTile(
                      color: HealthColors.pressure,
                      icon: Icons.monitor_heart_outlined,
                      label: 'Blood pressure',
                      reading: bp,
                      value: bp == null
                          ? '—'
                          : '${CareFormat.number(bp['value'])}/${CareFormat.number(bp['secondary'])}',
                      unit: 'mmHg',
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: _ReadingTile(
                      color: HealthColors.sugar,
                      icon: Icons.water_drop_outlined,
                      label: 'Sugar',
                      reading: sugar,
                      value: sugar == null ? '—' : CareFormat.number(sugar['value']),
                      unit: '${sugar?['unit'] ?? 'mg/dL'}',
                    ),
                  ),
                ],
                ),
              ),
              if (widget.connectionId != null) ...[
                const SizedBox(height: 12),
                CareCard(
                  key: const ValueKey('caregiver-notes'),
                  padding: const EdgeInsets.all(14),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(
                        children: [
                          const Icon(Icons.chat_bubble_outline_rounded, size: 18, color: AppTheme.tealDark),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text('Notes for $_first', style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
                          ),
                        ],
                      ),
                      const SizedBox(height: 4),
                      Text(
                        '$_first sees these in My care team › Care notes.',
                        style: text.bodySmall?.copyWith(color: AppTheme.muted),
                      ),
                      if (_notes.isEmpty) ...[
                        const SizedBox(height: 10),
                        Text(
                          'No notes yet. A short reminder helps, like “Please check your BP after lunch.”',
                          style: text.bodySmall?.copyWith(color: AppTheme.muted, fontStyle: FontStyle.italic),
                        ),
                      ],
                      for (final note in _notes.take(5).toList().reversed) ...[
                        const SizedBox(height: 10),
                        Align(
                          alignment: Alignment.centerRight,
                          child: ConstrainedBox(
                            constraints: const BoxConstraints(maxWidth: 300),
                            child: Container(
                              padding: const EdgeInsets.fromLTRB(12, 9, 12, 8),
                              decoration: const BoxDecoration(
                                color: AppTheme.tealSoft,
                                borderRadius: BorderRadius.only(
                                  topLeft: Radius.circular(14),
                                  topRight: Radius.circular(14),
                                  bottomLeft: Radius.circular(14),
                                  bottomRight: Radius.circular(4),
                                ),
                              ),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.end,
                                children: [
                                  Align(
                                    alignment: Alignment.centerLeft,
                                    child: Text('${note['text'] ?? ''}', style: text.bodyMedium?.copyWith(color: AppTheme.ink)),
                                  ),
                                  if (note['received_at'] != null) ...[
                                    const SizedBox(height: 3),
                                    Text(
                                      CareFormat.stamp('${note['received_at']}'),
                                      style: text.labelSmall?.copyWith(color: AppTheme.muted),
                                    ),
                                  ],
                                ],
                              ),
                            ),
                          ),
                        ),
                      ],
                      const SizedBox(height: 12),
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          Expanded(
                            child: TextField(
                              key: const ValueKey('caregiver-note-field'),
                              controller: _note,
                              minLines: 1,
                              maxLines: 4,
                              maxLength: 500,
                              textCapitalization: TextCapitalization.sentences,
                              decoration: InputDecoration(
                                hintText: 'Write a note…',
                                counterText: '',
                                isDense: true,
                                filled: true,
                                fillColor: const Color(0xFFF8FAFC),
                                contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
                                border: OutlineInputBorder(
                                  borderRadius: BorderRadius.circular(24),
                                  borderSide: const BorderSide(color: AppTheme.border),
                                ),
                                enabledBorder: OutlineInputBorder(
                                  borderRadius: BorderRadius.circular(24),
                                  borderSide: const BorderSide(color: AppTheme.border),
                                ),
                              ),
                            ),
                          ),
                          const SizedBox(width: 8),
                          IconButton.filled(
                            key: const ValueKey('caregiver-note-send'),
                            tooltip: 'Send note',
                            onPressed: _sending ? null : _sendNote,
                            icon: _sending
                                ? const SizedBox(
                                    width: 18,
                                    height: 18,
                                    child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
                                  )
                                : const Icon(Icons.send_rounded),
                          ),
                        ],
                      ),
                      if (_noteError != null) ...[
                        const SizedBox(height: 8),
                        Text(_noteError!, style: text.bodySmall?.copyWith(color: AppTheme.danger)),
                      ],
                    ],
                  ),
                ),
              ],
              const SizedBox(height: 14),
              Row(
                children: [
                  const Icon(Icons.visibility_outlined, size: 16, color: AppTheme.muted),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      "You can see but not change $_first's medicines or records.",
                      style: text.bodySmall?.copyWith(color: AppTheme.muted),
                    ),
                  ),
                ],
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _DoseRow extends StatelessWidget {
  const _DoseRow({required this.dose});
  final Map<String, dynamic> dose;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final report = dose['report'];
    final outcome = report is Map ? report['outcome'] : dose['status'];
    final scheduled = DateTime.tryParse('${dose['scheduled_at']}')?.toLocal();
    final takenAt = report is Map ? DateTime.tryParse('${report['taken_at'] ?? ''}')?.toLocal() : null;
    const amber = Color(0xFFB45309), grey = Color(0xFF94A3B8);
    final (String status, Color color, IconData icon, bool filled) = outcome == 'taken'
        ? ('Taken', AppTheme.teal, Icons.check_rounded, true)
        : outcome == 'skipped'
        ? ('Skipped', amber, Icons.remove_rounded, false)
        : scheduled != null && scheduled.isAfter(DateTime.now())
        ? ('Upcoming', AppTheme.muted, Icons.schedule_rounded, false)
        : ('Not confirmed yet', grey, Icons.more_horiz_rounded, false);
    final time = takenAt ?? scheduled;
    return Semantics(
      label: '${dose['name']}, $status${time == null ? '' : ', ${CareFormat.time(time)}'}',
      child: ExcludeSemantics(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 9, 14, 9),
          child: Row(
            children: [
              Container(
                width: 28,
                height: 28,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: filled ? AppTheme.teal : Colors.white,
                  border: Border.all(color: filled ? AppTheme.teal : color, width: 2),
                ),
                child: Icon(icon, size: 15, color: filled ? Colors.white : color),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '${dose['name']}${dose['important'] == true ? ' ★' : ''}',
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: text.bodyLarge?.copyWith(fontWeight: FontWeight.w600),
                    ),
                    Text(status, style: text.bodySmall?.copyWith(color: color, fontWeight: FontWeight.w600)),
                  ],
                ),
              ),
              if (time != null) Text(CareFormat.time(time), style: text.bodySmall?.copyWith(color: AppTheme.muted)),
            ],
          ),
        ),
      ),
    );
  }
}

class _ReadingTile extends StatelessWidget {
  const _ReadingTile({
    required this.color,
    required this.icon,
    required this.label,
    required this.reading,
    required this.value,
    required this.unit,
  });
  final HealthColor color;
  final IconData icon;
  final String label, value, unit;
  final Map<String, dynamic>? reading;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final at = DateTime.tryParse('${reading?['measured_at']}');
    return CareCard(
      padding: const EdgeInsets.all(12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 26,
                height: 26,
                decoration: BoxDecoration(color: color.tint, borderRadius: BorderRadius.circular(8)),
                child: Icon(icon, size: 15, color: color.main),
              ),
              const SizedBox(width: 8),
              Expanded(
                child: Text(label, maxLines: 1, overflow: TextOverflow.ellipsis, style: text.labelLarge?.copyWith(fontWeight: FontWeight.w700)),
              ),
            ],
          ),
          const SizedBox(height: 8),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(value, style: text.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
          ),
          Text(
            reading == null
                ? 'No reading yet'
                : at == null
                ? unit
                : '$unit · ${CareFormat.stamp(at.toIso8601String())}',
            maxLines: 2,
            overflow: TextOverflow.ellipsis,
            style: text.bodySmall?.copyWith(color: AppTheme.muted),
          ),
        ],
      ),
    );
  }
}
