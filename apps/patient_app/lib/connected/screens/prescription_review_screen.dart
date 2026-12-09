import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/account_store.dart';
import '../data/api_client.dart';
import '../models/prescription_draft.dart';
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import '../widgets/care_save_bar.dart';

/// Step 2 of 2: the patient checks every medicine read from the photo.
///
/// Nothing is pre-confirmed. Only medicines the patient confirms are added,
/// and each one becomes an ordinary schedule they can end later.
class PrescriptionReviewScreen extends StatefulWidget {
  const PrescriptionReviewScreen({
    super.key,
    required this.api,
    required this.result,
    this.photo,
    this.timezone = 'Asia/Karachi',
  });
  final ApiClient api;
  final Map<String, dynamic> result;
  final Uint8List? photo;
  final String timezone;

  @override
  State<PrescriptionReviewScreen> createState() =>
      _PrescriptionReviewScreenState();
}

class _PrescriptionReviewScreenState extends State<PrescriptionReviewScreen> {
  late final List<PrescriptionDraft> _drafts;
  final Map<String, Map<String, TextEditingController>> _fields = {};
  bool _saving = false;
  String? _error;

  /// The one medicine that is open for checking; the rest stay one line each.
  String? _open;

  @override
  void initState() {
    super.initState();
    _drafts = [
      for (final item in (widget.result['items'] as List? ?? const []))
        PrescriptionDraft.fromJson(Map<String, dynamic>.from(item as Map)),
    ];
    for (final draft in _drafts) {
      _fields[draft.id] = {
        'name': TextEditingController(text: draft.name),
        'strength': TextEditingController(text: draft.strength),
        'instructions': TextEditingController(text: draft.instructions),
      };
    }
    _open = (_drafts.where((d) => !d.clinic).firstOrNull ?? _drafts.firstOrNull)?.id;
  }

  /// Regular medicines first, then injections and one-time doses.
  List<PrescriptionDraft> get _ordered => [
    ..._drafts.where((d) => !d.clinic),
    ..._drafts.where((d) => d.clinic),
  ];

  void _confirm(PrescriptionDraft draft, bool value) {
    setState(() {
      draft.confirmed = value;
      if (value) {
        // Close this one and open the next regular medicine still to check.
        _open = _ordered
            .where((d) => !d.confirmed && !d.saved && !d.clinic)
            .firstOrNull
            ?.id;
      }
    });
  }

  @override
  void dispose() {
    for (final group in _fields.values) {
      for (final controller in group.values) {
        controller.dispose();
      }
    }
    super.dispose();
  }

  List<PrescriptionDraft> get _ready =>
      _drafts.where((d) => d.confirmed && !d.saved).toList();

  Future<void> _addTime(PrescriptionDraft draft) async {
    final picked = await showTimePicker(
      context: context,
      helpText: 'Choose a daily time',
      initialTime: const TimeOfDay(hour: 8, minute: 0),
    );
    if (picked == null) return;
    final value =
        '${picked.hour.toString().padLeft(2, '0')}:${picked.minute.toString().padLeft(2, '0')}';
    setState(() {
      if (!draft.times.contains(value)) draft.times.add(value);
      draft.times.sort();
      draft.confirmed = false; // A change needs a fresh confirmation.
    });
  }

  void _changed(PrescriptionDraft draft) {
    final fields = _fields[draft.id]!;
    draft.name = fields['name']!.text;
    draft.strength = fields['strength']!.text;
    draft.instructions = fields['instructions']!.text;
    if (draft.confirmed && draft.problem != null) draft.confirmed = false;
    setState(() {});
  }

  void _remove(PrescriptionDraft draft) {
    final index = _drafts.indexOf(draft);
    setState(() => _drafts.remove(draft));
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          content: Text('${draft.name.isEmpty ? 'Medicine' : draft.name} will not be added'),
          action: SnackBarAction(
            label: 'Undo',
            onPressed: () => setState(() => _drafts.insert(index, draft)),
          ),
        ),
      );
  }

  Future<void> _save() async {
    final ready = _ready;
    if (ready.isEmpty) return;
    setState(() {
      _saving = true;
      _error = null;
    });
    var added = 0;
    final start = DateTime.now();
    for (final draft in ready) {
      try {
        await widget.api.call(
          'POST',
          '/schedules',
          draft.toSchedule(start: start, timezone: widget.timezone, dayKey: dayKey),
        );
        draft.saved = true;
        added++;
      } catch (error) {
        if (mounted) {
          setState(
            () => _error =
                '${draft.name} could not be added: $error. The medicines above it were added; you can try again.',
          );
        }
        break;
      }
    }
    if (!mounted) return;
    setState(() => _saving = false);
    if (_error == null) {
      final total = _drafts.where((d) => d.saved).length;
      Navigator.pop(context, total);
    } else if (added > 0) {
      setState(() {});
    }
  }

  void _showPhoto() {
    final photo = widget.photo;
    if (photo == null) return;
    showDialog<void>(
      context: context,
      builder: (dialog) => Dialog.fullscreen(
        backgroundColor: Colors.black,
        child: Stack(
          children: [
            Positioned.fill(
              child: InteractiveViewer(
                maxScale: 6,
                child: Image.memory(photo, fit: BoxFit.contain),
              ),
            ),
            SafeArea(
              child: Align(
                alignment: Alignment.topRight,
                child: IconButton.filled(
                  tooltip: 'Close photo',
                  onPressed: () => Navigator.pop(dialog),
                  icon: const Icon(Icons.close_rounded),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final warnings = [
      for (final w in (widget.result['warnings'] as List? ?? const [])) '$w',
    ];
    final attention = _drafts.where((d) => d.needsAttention && !d.saved).length;
    final ready = _ready.length;
    return Scaffold(
      appBar: AppBar(title: const Text('Check your medicines')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 24),
        children: [
          _Summary(
            count: _drafts.length,
            attention: attention,
            photo: widget.photo,
            onPhoto: _showPhoto,
          ),
          const SizedBox(height: 12),
          CareNotice(
            '${widget.result['notice'] ?? 'Check every medicine against your prescription before adding it.'}',
            icon: Icons.verified_user_outlined,
          ),
          for (final warning in warnings) ...[
            const SizedBox(height: 8),
            CareNotice(warning, warning: true, icon: Icons.warning_amber_rounded),
          ],
          if (_drafts.isNotEmpty) ...[
            const SizedBox(height: 10),
            Text(
              'Tap a medicine to check it. Tick the box when it matches your prescription.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
          for (final draft in _ordered) ...[
            if (draft.clinic && draft == _ordered.firstWhere((d) => d.clinic)) ...[
              const CareSectionHeading('Injections and one-time doses'),
              const CareNotice(
                'Usually given at a hospital or clinic. They are only added if you tick them, for example an injection you give yourself at home.',
                icon: Icons.vaccines_outlined,
              ),
            ],
            const SizedBox(height: 10),
            _DraftCard(
              key: ValueKey(draft.id),
              draft: draft,
              number: _ordered.indexOf(draft) + 1,
              expanded: _open == draft.id,
              onToggle: () => setState(() => _open = _open == draft.id ? null : draft.id),
              fields: _fields[draft.id]!,
              onChanged: () => _changed(draft),
              onSuggestion: (value) {
                _fields[draft.id]!['name']!.text = value;
                _changed(draft);
              },
              onAddTime: () => _addTime(draft),
              onRemoveTime: (time) => setState(() {
                draft.times.remove(time);
                draft.confirmed = false;
              }),
              onOngoing: () => setState(() {
                draft.durationDays = null;
                draft.confirmed = false;
              }),
              onConfirm: (value) => _confirm(draft, value),
              onRemove: () => _remove(draft),
            ),
          ],
          if (_drafts.isEmpty) ...[
            const SizedBox(height: 18),
            Text(
              'No medicines to add. Go back to take a clearer photo or enter the medicines manually.',
              style: Theme.of(context).textTheme.bodyLarge,
            ),
          ],
          if (_error != null) ...[
            const SizedBox(height: 14),
            CareNotice(_error!, error: true, icon: Icons.error_outline_rounded),
          ],
          const SizedBox(height: 16),
          Text(
            'CareLink reads the slip with AI. It can make mistakes, so always compare with the prescription.',
            style: Theme.of(context).textTheme.bodySmall?.copyWith(color: AppTheme.muted),
          ),
        ],
      ),
      bottomNavigationBar: CareSaveBar(
        label: ready == 0
            ? 'Confirm medicines to add them'
            : 'Add $ready ${ready == 1 ? 'medicine' : 'medicines'}',
        icon: Icons.playlist_add_check_rounded,
        busy: _saving,
        onSave: ready == 0 ? null : _save,
      ),
    );
  }
}

class _Summary extends StatelessWidget {
  const _Summary({
    required this.count,
    required this.attention,
    required this.photo,
    required this.onPhoto,
  });
  final int count, attention;
  final Uint8List? photo;
  final VoidCallback onPhoto;

  @override
  Widget build(BuildContext context) => Row(
    children: [
      if (photo != null) ...[
        Semantics(
          button: true,
          label: 'Open the prescription photo',
          child: InkWell(
            onTap: onPhoto,
            borderRadius: BorderRadius.circular(14),
            child: ClipRRect(
              borderRadius: BorderRadius.circular(14),
              child: Stack(
                children: [
                  Image.memory(photo!, width: 72, height: 88, fit: BoxFit.cover),
                  Positioned(
                    right: 4,
                    bottom: 4,
                    child: Container(
                      padding: const EdgeInsets.all(3),
                      decoration: BoxDecoration(
                        color: Colors.black54,
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: const Icon(Icons.zoom_in_rounded, size: 18, color: Colors.white),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
        const SizedBox(width: 14),
      ],
      Expanded(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const _StepBar(),
            const SizedBox(height: 8),
            Text(
              count == 1 ? '1 medicine found' : '$count medicines found',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            Text(
              attention == 0
                  ? 'Compare each one with the paper prescription.'
                  : '$attention ${attention == 1 ? 'needs' : 'need'} a closer look.',
              style: Theme.of(context).textTheme.bodyMedium,
            ),
          ],
        ),
      ),
    ],
  );
}

class _StepBar extends StatelessWidget {
  const _StepBar();

  @override
  Widget build(BuildContext context) => Semantics(
    label: 'Step 2 of 2',
    child: Row(
      children: [
        for (var i = 0; i < 2; i++) ...[
          Expanded(
            child: Container(
              height: 5,
              decoration: BoxDecoration(
                color: AppTheme.teal,
                borderRadius: BorderRadius.circular(4),
              ),
            ),
          ),
          if (i == 0) const SizedBox(width: 8),
        ],
      ],
    ),
  );
}

class _MatchBadge extends StatelessWidget {
  const _MatchBadge(this.match);
  final String match;

  @override
  Widget build(BuildContext context) {
    final (label, icon, fg, bg) = switch (match) {
      'matched' => (
        'Recognised',
        Icons.check_circle_rounded,
        AppTheme.tealDark,
        AppTheme.tealSoft,
      ),
      'check' => (
        'Check this',
        Icons.error_outline_rounded,
        AppTheme.amber,
        const Color(0xFFFEF3C7),
      ),
      _ => (
        'Not in drug list – please check',
        Icons.help_outline_rounded,
        AppTheme.amber,
        const Color(0xFFFEF3C7),
      ),
    };
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(color: bg, borderRadius: BorderRadius.circular(20)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 16, color: fg),
          const SizedBox(width: 5),
          Flexible(
            child: Text(label, style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: fg)),
          ),
        ],
      ),
    );
  }
}

class _DraftCard extends StatelessWidget {
  const _DraftCard({
    super.key,
    required this.draft,
    required this.number,
    required this.expanded,
    required this.onToggle,
    required this.fields,
    required this.onChanged,
    required this.onSuggestion,
    required this.onAddTime,
    required this.onRemoveTime,
    required this.onOngoing,
    required this.onConfirm,
    required this.onRemove,
  });
  final PrescriptionDraft draft;
  final int number;
  final bool expanded;
  final Map<String, TextEditingController> fields;
  final VoidCallback onToggle, onChanged, onAddTime, onOngoing, onRemove;
  final ValueChanged<String> onSuggestion, onRemoveTime;
  final ValueChanged<bool> onConfirm;

  /// One short line under the name: what is known, or what is missing.
  String _summary(String? problem) {
    final parts = [
      if (draft.strength.trim().isNotEmpty) draft.strength.trim(),
      if (draft.injection) 'Injection',
      if (draft.times.isNotEmpty) draft.times.map(CareFormat.clock).join(', '),
    ];
    final missing = switch (problem) {
      null => null,
      'Enter the medicine name.' => 'needs a name',
      'Add at least one daily time.' => 'needs a time',
      _ => 'needs the dose',
    };
    return [...parts, ?missing].join(' · ');
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    if (draft.saved) {
      return CareCard(
        padding: const EdgeInsets.all(14),
        child: Row(
          children: [
            const Icon(Icons.check_circle_rounded, color: AppTheme.teal),
            const SizedBox(width: 10),
            Expanded(child: Text('${draft.name} added', style: text.titleMedium)),
          ],
        ),
      );
    }
    final problem = draft.problem;
    final name = draft.name.trim().isEmpty ? 'Medicine $number' : draft.name.trim();
    final (IconData icon, Color color, String status) = draft.confirmed
        ? (Icons.check_circle_rounded, AppTheme.teal, 'Checked')
        : draft.clinic
        ? (Icons.vaccines_outlined, const Color(0xFF7C3AED), 'Usually given at a clinic')
        : draft.match == 'matched' && draft.notes.isEmpty
        ? (Icons.verified_outlined, AppTheme.teal, 'Recognised')
        : (Icons.error_outline_rounded, AppTheme.amber, 'Needs a closer look');
    return CareCard(
      padding: EdgeInsets.zero,
      borderColor: draft.confirmed ? AppTheme.teal : AppTheme.border,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          InkWell(
            onTap: onToggle,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(4, 6, 10, 6),
              child: Row(
                children: [
                  Checkbox(
                    key: ValueKey('${draft.id}-confirm'),
                    value: draft.confirmed,
                    semanticLabel: 'I checked $name against my prescription',
                    onChanged: problem == null ? (value) => onConfirm(value ?? false) : null,
                  ),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '$number. $name',
                          style: text.titleMedium,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                        Text(
                          _summary(problem),
                          style: text.bodySmall?.copyWith(
                            color: problem == null ? null : AppTheme.danger,
                          ),
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 6),
                  Tooltip(
                    message: status,
                    child: Icon(icon, color: color, size: 22, semanticLabel: status),
                  ),
                  Icon(
                    expanded ? Icons.expand_less_rounded : Icons.expand_more_rounded,
                    color: AppTheme.muted,
                    semanticLabel: expanded ? 'Close' : 'Open to check',
                  ),
                ],
              ),
            ),
          ),
          if (expanded) _body(context, problem),
        ],
      ),
    );
  }

  Widget _body(BuildContext context, String? problem) {
    final readAs = draft.lineText.isNotEmpty ? draft.lineText : draft.readName;
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          const Divider(height: 1),
          const SizedBox(height: 10),
          Align(alignment: Alignment.centerLeft, child: _MatchBadge(draft.match)),
          const SizedBox(height: 8),
          Text(
            'Read from photo: “$readAs”',
            style: const TextStyle(fontSize: 14, color: AppTheme.muted, fontStyle: FontStyle.italic),
          ),
          for (final note in draft.notes)
            Padding(
              padding: const EdgeInsets.only(top: 6),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.info_outline_rounded, size: 17, color: AppTheme.amber),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(note, style: const TextStyle(fontSize: 14, color: AppTheme.amber)),
                  ),
                ],
              ),
            ),
          if (draft.match != 'matched' && draft.suggestions.isNotEmpty) ...[
            const SizedBox(height: 10),
            const Text('Did you mean', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
            const SizedBox(height: 6),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final suggestion in draft.suggestions)
                  ActionChip(
                    label: Text(suggestion),
                    onPressed: () => onSuggestion(suggestion),
                  ),
              ],
            ),
          ],
          const SizedBox(height: 14),
          TextField(
            key: ValueKey('${draft.id}-name'),
            controller: fields['name'],
            onChanged: (_) => onChanged(),
            textCapitalization: TextCapitalization.words,
            decoration: const InputDecoration(
              labelText: 'Medicine name',
              prefixIcon: Icon(Icons.medication_outlined),
            ),
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: TextField(
                  key: ValueKey('${draft.id}-strength'),
                  controller: fields['strength'],
                  onChanged: (_) => onChanged(),
                  decoration: const InputDecoration(labelText: 'Dose', hintText: '5 mg'),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                flex: 2,
                child: TextField(
                  key: ValueKey('${draft.id}-instructions'),
                  controller: fields['instructions'],
                  onChanged: (_) => onChanged(),
                  decoration: const InputDecoration(labelText: 'Instructions', hintText: 'after meal'),
                ),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Text(
            draft.frequencyText.isEmpty
                ? 'Daily times'
                : 'Daily times · prescription says “${draft.frequencyText}”',
            style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              for (final time in draft.times)
                InputChip(
                  label: Text(CareFormat.clock(time)),
                  onDeleted: () => onRemoveTime(time),
                  deleteButtonTooltipMessage: 'Remove ${CareFormat.clock(time)}',
                ),
              ActionChip(
                avatar: const Icon(Icons.add_rounded, size: 18),
                label: const Text('Add time'),
                onPressed: onAddTime,
              ),
            ],
          ),
          if (draft.durationDays != null)
            Row(
              children: [
                Expanded(
                  child: Text(
                    'For ${draft.durationDays} days, then the schedule ends',
                    style: const TextStyle(fontSize: 15),
                  ),
                ),
                TextButton(onPressed: onOngoing, child: const Text('Make ongoing')),
              ],
            ),
          if (problem != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(
                '$problem Then tick the box above.',
                style: const TextStyle(color: AppTheme.danger),
              ),
            ),
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              onPressed: onRemove,
              icon: const Icon(Icons.remove_circle_outline_rounded),
              label: const Text('Don’t add this medicine'),
            ),
          ),
        ],
      ),
    );
  }
}
