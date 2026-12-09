import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/account_store.dart';
import '../data/api_client.dart';
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import '../widgets/care_save_bar.dart';

/// Add a medicine: name, how much, when (tap Morning / Afternoon /
/// Evening / Night or add another time), with food, dates and whether it
/// is important. CareLink never chooses doses; it records what was prescribed.
class ScheduleForm extends StatefulWidget {
  const ScheduleForm({super.key, required this.api});
  final ApiClient api;
  @override
  State<ScheduleForm> createState() => _ScheduleFormState();
}

class _Slot {
  const _Slot(this.label, this.icon, this.time);
  final String label;
  final IconData icon;
  final String time;
}

const _slots = [
  _Slot('Morning', Icons.wb_twilight_rounded, '08:00'),
  _Slot('Afternoon', Icons.wb_sunny_outlined, '14:00'),
  _Slot('Evening', Icons.wb_cloudy_outlined, '18:00'),
  _Slot('Night', Icons.nightlight_outlined, '22:00'),
];

class _ScheduleFormState extends State<ScheduleForm> {
  final _form = GlobalKey<FormState>();
  final _name = TextEditingController(), _amount = TextEditingController();
  static const _zone = 'Asia/Karachi';
  final Set<String> _times = {};
  String? _food;
  DateTime _start = DateTime.now();
  DateTime? _end;
  bool _busy = false, _important = false;
  String? _error;

  @override
  void dispose() {
    _name.dispose();
    _amount.dispose();
    super.dispose();
  }

  List<String> get _sorted => _times.toList()..sort();

  Future<void> _otherTime() async {
    final picked = await showTimePicker(
      context: context,
      initialTime: const TimeOfDay(hour: 12, minute: 0),
      helpText: 'Add another time',
    );
    if (picked == null || !mounted) return;
    final time = '${picked.hour.toString().padLeft(2, '0')}:${picked.minute.toString().padLeft(2, '0')}';
    setState(() {
      if (_times.length < 8) _times.add(time);
      _error = null;
    });
  }

  Future<void> _dates() async {
    await showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (sheet) => StatefulBuilder(
        builder: (sheet, setSheet) => SafeArea(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('Start and end', style: Theme.of(sheet).textTheme.titleLarge),
                const SizedBox(height: 8),
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.play_circle_outline_rounded, color: AppTheme.tealDark),
                  title: const Text('First day'),
                  subtitle: Text(CareFormat.date(_start, year: true)),
                  trailing: const Text('Change'),
                  onTap: () async {
                    final picked = await showDatePicker(
                      context: sheet,
                      initialDate: _start,
                      firstDate: DateTime.now(),
                      lastDate: DateTime.now().add(const Duration(days: 365)),
                      helpText: 'First day',
                    );
                    if (picked == null) return;
                    setState(() {
                      _start = picked;
                      if (_end != null && _end!.isBefore(_start)) _end = null;
                    });
                    setSheet(() {});
                  },
                ),
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.event_available_outlined, color: AppTheme.tealDark),
                  title: const Text('Last day'),
                  subtitle: Text(_end == null ? 'No end date' : CareFormat.date(_end!, year: true)),
                  trailing: const Text('Change'),
                  onTap: () async {
                    final picked = await showDatePicker(
                      context: sheet,
                      initialDate: _end ?? _start,
                      firstDate: _start,
                      lastDate: _start.add(const Duration(days: 730)),
                      helpText: 'Last day',
                    );
                    if (picked == null) return;
                    setState(() => _end = picked);
                    setSheet(() {});
                  },
                ),
                if (_end != null)
                  TextButton(
                    onPressed: () {
                      setState(() => _end = null);
                      setSheet(() {});
                    },
                    child: const Text('No end date'),
                  ),
                const SizedBox(height: 8),
                FilledButton(onPressed: () => Navigator.pop(sheet), child: const Text('Done')),
              ],
            ),
          ),
        ),
      ),
    );
  }

  String get _dateLine {
    final today = DateUtils.isSameDay(_start, DateTime.now());
    final from = today ? 'From today' : 'From ${CareFormat.date(_start)}';
    return '$from · ${_end == null ? 'no end date' : 'until ${CareFormat.date(_end!)}'}';
  }

  String get _instructions => [
    _amount.text.trim(),
    if (_food != null) '$_food food',
  ].join(' ');

  Future<void> _save() async {
    final valid = _form.currentState!.validate();
    if (!valid || _times.isEmpty) {
      setState(() => _error = _times.isEmpty ? 'Choose when you take it.' : null);
      return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.api.call('POST', '/schedules', {
        'name': _name.text.trim(),
        'instructions': _instructions,
        'times': _sorted,
        'start': dayKey(_start),
        'end': _end == null ? null : dayKey(_end!),
        'timezone': _zone,
        'important': _important,
      });
      if (mounted) Navigator.pop(context, true);
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final custom = _sorted.where((t) => !_slots.any((s) => s.time == t)).toList();
    return PopScope(
      canPop: !_busy,
      child: Scaffold(
        appBar: AppBar(title: const Text('Add a medicine')),
        body: Form(
          key: _form,
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
            children: [
              CareCard(
                child: Column(
                  children: [
                    TextFormField(
                      key: const ValueKey('schedule-name'),
                      controller: _name,
                      readOnly: _busy,
                      textCapitalization: TextCapitalization.sentences,
                      textInputAction: TextInputAction.next,
                      decoration: const InputDecoration(
                        labelText: 'Medicine name',
                        hintText: 'For example, Amlodipine 5 mg',
                        prefixIcon: Icon(Icons.medication_outlined),
                      ),
                      validator: (value) => (value ?? '').trim().isEmpty
                          ? 'Enter the medicine name.'
                          : value!.trim().length > 100
                          ? 'Use 100 characters or fewer.'
                          : null,
                    ),
                    const SizedBox(height: 14),
                    TextFormField(
                      key: const ValueKey('schedule-instructions'),
                      controller: _amount,
                      readOnly: _busy,
                      textInputAction: TextInputAction.done,
                      decoration: const InputDecoration(
                        labelText: 'How much',
                        hintText: 'For example, 1 tablet',
                        prefixIcon: Icon(Icons.scale_outlined),
                      ),
                      validator: (value) => (value ?? '').trim().isEmpty
                          ? 'Enter how much you take, as prescribed.'
                          : value!.trim().length > 250
                          ? 'Use 250 characters or fewer.'
                          : null,
                    ),
                  ],
                ),
              ),
              const CareSectionHeading('When do you take it?'),
              // Two rows of two: Morning, Afternoon / Evening, Night.
              for (final row in [_slots.sublist(0, 2), _slots.sublist(2)]) ...[
                Row(
                  children: [
                    for (final slot in row) ...[
                      if (slot != row.first) const SizedBox(width: 10),
                      Expanded(
                        child: _SlotButton(
                          key: ValueKey('slot-${slot.label}'),
                          slot: slot,
                          selected: _times.contains(slot.time),
                          onTap: _busy
                              ? null
                              : () => setState(() {
                                  _times.contains(slot.time) ? _times.remove(slot.time) : _times.add(slot.time);
                                  _error = null;
                                }),
                        ),
                      ),
                    ],
                  ],
                ),
                if (row.first == _slots.first) const SizedBox(height: 10),
              ],
              if (custom.isNotEmpty) ...[
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  runSpacing: 8,
                  children: [
                    for (final time in custom)
                      InputChip(
                        label: Text(CareFormat.clock(time)),
                        deleteButtonTooltipMessage: 'Remove ${CareFormat.clock(time)}',
                        onDeleted: _busy ? null : () => setState(() => _times.remove(time)),
                      ),
                  ],
                ),
              ],
              if (_error != null && _times.isEmpty) ...[
                const SizedBox(height: 8),
                Text(_error!, style: text.bodyMedium?.copyWith(color: AppTheme.danger)),
              ],
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton.icon(
                  key: const ValueKey('schedule-other-time'),
                  onPressed: _busy || _times.length >= 8 ? null : _otherTime,
                  icon: const Icon(Icons.add_rounded),
                  label: const Text('Other time'),
                ),
              ),
              const CareSectionHeading('With food?'),
              Wrap(
                spacing: 8,
                children: [
                  for (final (value, label) in const [('before', 'Before'), ('with', 'With'), ('after', 'After')])
                    ChoiceChip(
                      key: ValueKey('food-$value'),
                      label: Text(label),
                      selected: _food == value,
                      showCheckmark: false,
                      onSelected: _busy ? null : (on) => setState(() => _food = on ? value : null),
                    ),
                ],
              ),
              const SizedBox(height: 16),
              CareCard(
                padding: EdgeInsets.zero,
                child: Column(
                  children: [
                    ListTile(
                      key: const ValueKey('schedule-dates'),
                      leading: const Icon(Icons.calendar_today_outlined, color: AppTheme.tealDark),
                      title: const Text('Start and end'),
                      subtitle: Text(_dateLine),
                      trailing: Text('Change', style: text.labelLarge?.copyWith(color: AppTheme.tealDark)),
                      onTap: _busy ? null : _dates,
                    ),
                    const Divider(height: 1),
                    SwitchListTile(
                      key: const ValueKey('schedule-important'),
                      value: _important,
                      onChanged: _busy ? null : (value) => setState(() => _important = value),
                      secondary: Icon(
                        _important ? Icons.star_rounded : Icons.star_outline_rounded,
                        color: _important ? const Color(0xFFD97706) : AppTheme.muted,
                      ),
                      title: const Text('Important medicine'),
                      subtitle: const Text('Your caregiver is alerted if a dose is missed'),
                    ),
                  ],
                ),
              ),
              if (_error != null && _times.isNotEmpty) ...[
                const SizedBox(height: 16),
                CareNotice(_error!, error: true),
              ],
              const SizedBox(height: 12),
              Text(
                'Use the dose and times you were prescribed. CareLink does not choose or change doses.',
                style: text.bodySmall?.copyWith(color: AppTheme.muted),
              ),
            ],
          ),
        ),
        bottomNavigationBar: CareSaveBar(label: 'Save medicine', busy: _busy, onSave: _save),
      ),
    );
  }
}

class _SlotButton extends StatelessWidget {
  const _SlotButton({super.key, required this.slot, required this.selected, this.onTap});
  final _Slot slot;
  final bool selected;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Semantics(
      selected: selected,
      button: true,
      child: Material(
        color: selected ? const Color(0xFFE3F1EF) : Colors.white,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(16),
          side: BorderSide(color: selected ? AppTheme.tealDark : AppTheme.border, width: selected ? 2 : 1),
        ),
        child: InkWell(
          borderRadius: BorderRadius.circular(16),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
            child: Row(
              children: [
                Icon(slot.icon, size: 20, color: selected ? AppTheme.tealDark : AppTheme.muted),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(slot.label, maxLines: 1, overflow: TextOverflow.ellipsis, style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700)),
                      Text(CareFormat.clock(slot.time), maxLines: 1, style: text.bodySmall?.copyWith(color: AppTheme.muted)),
                    ],
                  ),
                ),
                Icon(
                  selected ? Icons.check_circle_rounded : Icons.circle_outlined,
                  size: 20,
                  color: selected ? AppTheme.tealDark : const Color(0xFFC8D3D1),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
