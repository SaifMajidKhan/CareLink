import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/patient_labels.dart';
import 'profile_photo.dart';
import '../utils/care_format.dart';

const _avatarColors = [
  (Color(0xFFE0F2F1), Color(0xFF0F766E)),
  (Color(0xFFE0E7FF), Color(0xFF4338CA)),
  (Color(0xFFFCE7F3), Color(0xFFBE185D)),
  (Color(0xFFFEF3C7), Color(0xFFB45309)),
  (Color(0xFFE0F2FE), Color(0xFF0369A1)),
  (Color(0xFFEDE9FE), Color(0xFF6D28D9)),
];

/// Round initials avatar. The ring shows the caregiver's colour mark.
class PatientAvatar extends StatelessWidget {
  const PatientAvatar({
    super.key,
    required this.name,
    this.label = const PatientLabel(),
    this.size = 44,
    this.waiting = false,
    this.photo,
  });

  final String name;

  /// The patient's photo, shown inside the ring when they have one.
  final PhotoRef? photo;
  final PatientLabel label;
  final double size;
  final bool waiting;

  @override
  Widget build(BuildContext context) {
    final seed = name.trim().toLowerCase().codeUnits.fold<int>(0, (a, b) => a + b);
    final (bg, fg) = _avatarColors[seed % _avatarColors.length];
    final ring = waiting
        ? const Color(0xFFD97706)
        : label.mark == 0
        ? Colors.transparent
        : Color(PatientLabel.marks[label.mark]);
    return Container(
      width: size,
      height: size,
      padding: const EdgeInsets.all(2.5),
      decoration: BoxDecoration(shape: BoxShape.circle, border: Border.all(color: ring, width: 2.5)),
      child: _withPhoto(DecoratedBox(
        decoration: BoxDecoration(shape: BoxShape.circle, color: waiting ? const Color(0xFFFEF3C7) : bg),
        child: Center(
          child: waiting
              ? Icon(Icons.hourglass_top_rounded, size: size * 0.4, color: const Color(0xFFB45309))
              : FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Padding(
                    padding: const EdgeInsets.all(4),
                    child: ExcludeSemantics(
                      child: Text(
                        CareFormat.initials(name),
                        style: TextStyle(color: fg, fontWeight: FontWeight.w800, fontSize: size * 0.34),
                      ),
                    ),
                  ),
                ),
        ),
      )),
    );
  }

  Widget _withPhoto(Widget initials) {
    final ref = photo;
    if (ref == null || waiting) return initials;
    return PhotoAvatar(api: ref.api, userId: ref.userId, version: ref.version, size: size - 10, fallback: initials);
  }
}

/// Small tags for a label: the relation as a filled chip, the note as text.
class LabelTags extends StatelessWidget {
  const LabelTags({super.key, required this.label, this.onDark = false});
  final PatientLabel label;

  /// Light colours for use on the deep green card.
  final bool onDark;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final mark = onDark
        ? Colors.white
        : label.mark == 0
        ? AppTheme.tealDark
        : Color(PatientLabel.marks[label.mark]);
    final faint = onDark ? const Color(0xFFCCFBF1) : AppTheme.muted;
    return Wrap(
      spacing: 6,
      runSpacing: 4,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        if (label.relation.isNotEmpty)
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
            decoration: BoxDecoration(
              color: mark.withValues(alpha: onDark ? 0.18 : 0.10),
              borderRadius: BorderRadius.circular(99),
            ),
            child: Text(
              label.relation,
              style: text.labelMedium?.copyWith(color: mark, fontWeight: FontWeight.w700),
            ),
          ),
        if (label.note.isNotEmpty)
          Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.sell_outlined, size: 13, color: faint),
              const SizedBox(width: 3),
              Flexible(
                child: Text(
                  label.note,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: text.labelMedium?.copyWith(color: faint),
                ),
              ),
            ],
          ),
      ],
    );
  }
}

/// Opens the label editor. Returns the new label, or null when cancelled.
Future<PatientLabel?> showPatientLabelSheet(
  BuildContext context, {
  required String name,
  required PatientLabel current,
}) => showModalBottomSheet<PatientLabel>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  backgroundColor: Colors.white,
  builder: (_) => _LabelSheet(name: name, current: current),
);

class _LabelSheet extends StatefulWidget {
  const _LabelSheet({required this.name, required this.current});
  final String name;
  final PatientLabel current;

  @override
  State<_LabelSheet> createState() => _LabelSheetState();
}

class _LabelSheetState extends State<_LabelSheet> {
  late String _relation = widget.current.relation;
  late int _mark = widget.current.mark;
  late final _note = TextEditingController(text: widget.current.note);

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final first = widget.name.trim().split(' ').first;
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Label for $first', style: text.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
            const SizedBox(height: 4),
            Row(
              children: [
                const Icon(Icons.lock_outline_rounded, size: 15, color: AppTheme.muted),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    'Only you see this. $first is not told.',
                    style: text.bodySmall?.copyWith(color: AppTheme.muted),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 18),
            Text('Who are they to you?', style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 8,
              children: [
                for (final relation in PatientLabel.relations)
                  ChoiceChip(
                    key: ValueKey('label-relation-$relation'),
                    label: Text(relation),
                    selected: _relation == relation,
                    showCheckmark: false,
                    onSelected: (on) => setState(() => _relation = on ? relation : ''),
                  ),
              ],
            ),
            const SizedBox(height: 18),
            Text('Your tag', style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            TextField(
              key: const ValueKey('label-note'),
              controller: _note,
              maxLength: 40,
              textCapitalization: TextCapitalization.sentences,
              decoration: const InputDecoration(
                hintText: 'e.g. Abbu, Bed 4 Ward B, Diabetes clinic',
                prefixIcon: Icon(Icons.sell_outlined),
              ),
            ),
            const SizedBox(height: 6),
            Text('Colour mark', style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            Wrap(
              spacing: 10,
              runSpacing: 8,
              children: [
                for (var i = 0; i < PatientLabel.marks.length; i++)
                  Semantics(
                    button: true,
                    selected: _mark == i,
                    label: '${PatientLabel.markNames[i]} mark',
                    child: InkWell(
                      key: ValueKey('label-mark-$i'),
                      customBorder: const CircleBorder(),
                      onTap: () => setState(() => _mark = i),
                      child: Container(
                        width: 36,
                        height: 36,
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: i == 0 ? Colors.white : Color(PatientLabel.marks[i]),
                          border: Border.all(
                            color: _mark == i ? AppTheme.ink : AppTheme.border,
                            width: _mark == i ? 3 : 1.5,
                          ),
                        ),
                        child: i == 0
                            ? const Icon(Icons.block_rounded, size: 18, color: AppTheme.muted)
                            : _mark == i
                            ? const Icon(Icons.check_rounded, size: 18, color: Colors.white)
                            : null,
                      ),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 22),
            FilledButton(
              key: const ValueKey('label-save'),
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
              onPressed: () => Navigator.pop(
                context,
                PatientLabel(relation: _relation, note: _note.text.trim(), mark: _mark),
              ),
              child: const Text('Save label'),
            ),
            if (!widget.current.isEmpty)
              TextButton(
                key: const ValueKey('label-clear'),
                onPressed: () => Navigator.pop(context, const PatientLabel()),
                child: const Text('Remove label'),
              ),
          ],
        ),
      ),
    );
  }
}
