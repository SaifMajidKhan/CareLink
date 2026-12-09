import 'package:flutter/material.dart';

import '../data/api_client.dart';
import '../../core/theme/app_theme.dart';
import '../utils/care_format.dart';
import '../widgets/bp_monitor_guide.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import '../widgets/care_save_bar.dart';
import '../widgets/sugar_meter_guide.dart';

class ReadingForm extends StatefulWidget {
  const ReadingForm({super.key, required this.api, this.initialKind = 'blood_pressure'});
  final ApiClient api;

  /// 'blood_pressure' or 'glucose': which reading the form opens with.
  final String initialKind;
  @override
  State<ReadingForm> createState() => _ReadingFormState();
}

class _ReadingFormState extends State<ReadingForm> {
  final _form = GlobalKey<FormState>();
  final _value = TextEditingController(),
      _second = TextEditingController(),
      _pulse = TextEditingController();
  final _focus = {for (final part in BpPart.values) part: FocusNode()};
  final _sugarFocus = FocusNode();
  BpPart? _active;
  String _kind = 'blood_pressure', _unit = 'mmHg';
  DateTime _at = DateTime.now();
  bool _busy = false;
  String? _error;
  @override
  void initState() {
    super.initState();
    if (widget.initialKind == 'glucose') {
      _kind = 'glucose';
      _unit = 'mg/dL';
    }
    // The drawn monitor lights up the number being typed and shows it live.
    for (final entry in _focus.entries) {
      entry.value.addListener(() {
        if (!mounted) return;
        if (entry.value.hasFocus) {
          setState(() => _active = entry.key);
        } else if (_active == entry.key) {
          setState(() => _active = null);
        }
      });
    }
    // The drawn sugar meter lights up while the sugar box is in use.
    _sugarFocus.addListener(() {
      if (mounted) setState(() {});
    });
    for (final controller in [_value, _second, _pulse]) {
      controller.addListener(() {
        if (mounted) setState(() {});
      });
    }
  }

  @override
  void dispose() {
    _value.dispose();
    _second.dispose();
    _pulse.dispose();
    for (final node in _focus.values) {
      node.dispose();
    }
    _sugarFocus.dispose();
    super.dispose();
  }

  /// The patient typed both numbers and the middle one is not smaller.
  bool get _looksSwapped {
    final top = double.tryParse(_value.text), middle = double.tryParse(_second.text);
    return _kind == 'blood_pressure' &&
        top != null &&
        middle != null &&
        _second.text.length >= 2 &&
        middle >= top;
  }

  /// The typed sugar reading in mg/dL (mmol/L × 18), or null.
  double? get _sugarMg {
    final value = double.tryParse(_value.text);
    if (_kind != 'glucose' || value == null || value <= 0) return null;
    return _unit == 'mmol/L' ? value * 18 : value;
  }

  /// The sugar box: a drop tag like the BP boxes, and an amber border while
  /// it is the number lit up on the drawn meter.
  Widget _sugarInput() {
    const amber = BpMonitorGuide.highlight;
    final mmol = _unit == 'mmol/L';
    return TextFormField(
      key: const ValueKey('reading-value'),
      controller: _value,
      focusNode: _sugarFocus,
      readOnly: _busy,
      keyboardType: const TextInputType.numberWithOptions(decimal: true),
      textInputAction: TextInputAction.done,
      maxLength: 5,
      style: const TextStyle(fontSize: 23, fontWeight: FontWeight.w600),
      decoration: InputDecoration(
        counterText: '',
        labelText: 'Blood glucose',
        hintText: mmol ? '6.5' : '118',
        suffixText: _unit,
        isDense: true,
        prefixIcon: Padding(
          padding: const EdgeInsets.all(10),
          child: Container(
            width: 40,
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: _sugarFocus.hasFocus ? const Color(0xFFFDE68A) : const Color(0xFFFFF4DF),
              borderRadius: BorderRadius.circular(8),
            ),
            child: const Icon(Icons.water_drop_outlined, size: 20, color: Color(0xFFB45309)),
          ),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: amber, width: 2),
        ),
        floatingLabelStyle: const TextStyle(color: Color(0xFFB45309)),
      ),
      validator: _positive,
    );
  }

  String? _optionalPulse(String? value) {
    if (value == null || value.trim().isEmpty) return null;
    final pulse = int.tryParse(value.trim());
    return pulse != null && pulse >= 20 && pulse <= 250
        ? null
        : 'Check the pulse: a whole number like 72.';
  }

  String? _positive(String? value) => (double.tryParse(value ?? '') ?? 0) > 0
      ? null
      : 'Enter a positive measured value.';

  Future<void> _pick() async {
    final day = await showDatePicker(
      context: context,
      firstDate: DateTime.now().subtract(const Duration(days: 365)),
      lastDate: DateTime.now(),
      initialDate: _at,
      helpText: 'Measurement date',
    );
    if (day == null || !mounted) return;
    final time = await showTimePicker(
      context: context,
      initialTime: TimeOfDay.fromDateTime(_at),
      helpText: 'Measurement time',
    );
    if (time != null && mounted) {
      setState(
        () => _at = DateTime(
          day.year,
          day.month,
          day.day,
          time.hour,
          time.minute,
        ),
      );
    }
  }

  /// Typing-mistake check only (for example 1200 instead of 120).
  /// It never says whether a value is healthy.
  String? _unusualValue() {
    final value = double.tryParse(_value.text) ?? 0;
    final second = double.tryParse(_second.text) ?? 0;
    if (_kind == 'blood_pressure') {
      if (value < 50 || value > 300 || second < 30 || second > 200) {
        return '${CareFormat.number(value)} / ${CareFormat.number(second)} mmHg';
      }
      return null;
    }
    final low = _unit == 'mmol/L' ? 1.0 : 20.0;
    final high = _unit == 'mmol/L' ? 35.0 : 600.0;
    return value < low || value > high
        ? '${CareFormat.number(value)} $_unit'
        : null;
  }

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;
    if (_at.isAfter(DateTime.now())) {
      setState(
        () => _error = 'Choose a measurement time that has already happened.',
      );
      return;
    }
    if (_kind == 'blood_pressure' &&
        (double.tryParse(_second.text) ?? 0) >=
            (double.tryParse(_value.text) ?? 0)) {
      setState(
        () => _error =
            'The top number (systolic) should be higher than the middle number (diastolic). Check the order.',
      );
      return;
    }
    final unusual = _unusualValue();
    if (unusual != null) {
      final keep = await showDialog<bool>(
        context: context,
        builder: (dialog) => AlertDialog(
          title: const Text('Check this value'),
          content: Text(
            '$unusual is outside the usual range for this kind of reading. It may be a typing mistake. If it is what the device showed, you can save it.',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(dialog, false),
              child: const Text('Change value'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(dialog, true),
              child: const Text('Save anyway'),
            ),
          ],
        ),
      );
      if (keep != true || !mounted) return;
    }
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.api.call('POST', '/readings', {
        'kind': _kind,
        'value': double.tryParse(_value.text),
        'secondary': _kind == 'blood_pressure'
            ? double.tryParse(_second.text)
            : null,
        if (_kind == 'blood_pressure' && _pulse.text.trim().isNotEmpty)
          'pulse': int.parse(_pulse.text.trim()),
        'unit': _unit,
        'measured_at': _at.toUtc().toIso8601String(),
      });
      if (mounted) Navigator.pop(context, true);
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// One blood-pressure box: a SYS/DIA/PUL tag like the monitor's label,
  /// and an amber border while it is the number lit up on the drawing.
  Widget _pressureInput(
    BpPart part,
    TextEditingController controller,
    String label,
    String hint,
    String unit,
    String key, {
    bool optional = false,
  }) {
    const amber = BpMonitorGuide.highlight;
    return TextFormField(
      key: ValueKey(key),
      controller: controller,
      focusNode: _focus[part],
      readOnly: _busy,
      keyboardType: TextInputType.number,
      textInputAction: part == BpPart.pul ? TextInputAction.done : TextInputAction.next,
      maxLength: 3,
      style: const TextStyle(fontSize: 23, fontWeight: FontWeight.w600),
      decoration: InputDecoration(
        counterText: '',
        labelText: optional ? '$label (optional)' : label,
        hintText: hint,
        suffixText: unit.isEmpty ? null : unit,
        isDense: true,
        prefixIcon: Padding(
          padding: const EdgeInsets.all(8),
          child: Container(
            width: 36,
            alignment: Alignment.center,
            decoration: BoxDecoration(
              color: _active == part ? const Color(0xFFFDE68A) : const Color(0xFFE7F2F1),
              borderRadius: BorderRadius.circular(8),
            ),
            child: Text(
              part.name.toUpperCase(),
              style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Color(0xFF115E59)),
            ),
          ),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: const BorderSide(color: amber, width: 2),
        ),
        floatingLabelStyle: const TextStyle(color: Color(0xFFB45309)),
      ),
      validator: optional ? _optionalPulse : _positive,
    );
  }

  void _switchKind(String kind) {
    if (_busy || kind == _kind) return;
    setState(() {
      _kind = kind;
      _unit = kind == 'glucose' ? 'mg/dL' : 'mmHg';
      _value.clear();
      _second.clear();
      _pulse.clear();
      _active = null;
      _error = null;
      FocusManager.instance.primaryFocus?.unfocus();
    });
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final pressure = _kind == 'blood_pressure';
    return PopScope(
      canPop: !_busy,
      child: Scaffold(
        appBar: AppBar(title: const Text('Add a reading')),
        body: Form(
          key: _form,
          // Laid out to fit one phone screen; it still scrolls with large text.
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 16),
            children: [
              SegmentedButton<String>(
                key: const ValueKey('reading-kind'),
                showSelectedIcon: false,
                segments: const [
                  ButtonSegment(
                    value: 'blood_pressure',
                    icon: Icon(Icons.monitor_heart_outlined),
                    label: Text('Blood pressure'),
                  ),
                  ButtonSegment(
                    value: 'glucose',
                    icon: Icon(Icons.water_drop_outlined),
                    label: Text('Sugar'),
                  ),
                ],
                selected: {_kind},
                onSelectionChanged: _busy ? null : (value) => _switchKind(value.first),
              ),
              const SizedBox(height: 10),
              if (pressure)
                BpMonitorGuide(
                  focus: _active,
                  systolic: _value.text,
                  diastolic: _second.text,
                  pulse: _pulse.text,
                )
              else
                SugarMeterGuide(
                  focused: _sugarFocus.hasFocus,
                  value: _value.text,
                  unit: _unit,
                ),
              const SizedBox(height: 10),
              CareCard(
                padding: const EdgeInsets.fromLTRB(12, 12, 12, 10),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    if (pressure) ...[
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Expanded(
                            child: _pressureInput(BpPart.sys, _value, 'Systolic', '120', '', 'reading-value'),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: _pressureInput(BpPart.dia, _second, 'Diastolic', '80', '', 'reading-secondary'),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      _pressureInput(BpPart.pul, _pulse, 'Pulse', '72', '/min', 'reading-pulse', optional: true),
                      if (_looksSwapped) ...[
                        const SizedBox(height: 10),
                        const CareNotice(
                          'The top number is usually bigger than the middle one. Did you swap them? Check your machine.',
                          key: ValueKey('bp-swapped'),
                          warning: true,
                        ),
                      ],
                    ] else ...[
                      _sugarInput(),
                      const SizedBox(height: 10),
                      SizedBox(
                        width: double.infinity,
                        child: SegmentedButton<String>(
                          key: const ValueKey('reading-unit'),
                          showSelectedIcon: true,
                          style: ButtonStyle(
                            minimumSize: const WidgetStatePropertyAll(Size(0, 48)),
                            textStyle: const WidgetStatePropertyAll(
                              TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                            ),
                            foregroundColor: WidgetStateProperty.resolveWith(
                              (states) => states.contains(WidgetState.selected) ? Colors.white : AppTheme.ink,
                            ),
                            backgroundColor: WidgetStateProperty.resolveWith(
                              (states) => states.contains(WidgetState.selected) ? AppTheme.tealDark : Colors.white,
                            ),
                            side: const WidgetStatePropertyAll(BorderSide(color: AppTheme.border, width: 1.5)),
                            shape: WidgetStatePropertyAll(
                              RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                            ),
                          ),
                          segments: const [
                            ButtonSegment(value: 'mg/dL', label: Text('mg/dL')),
                            ButtonSegment(value: 'mmol/L', label: Text('mmol/L')),
                          ],
                          selected: {_unit},
                          onSelectionChanged: _busy
                              ? null
                              : (value) => setState(() {
                                  _unit = value.first;
                                  _value.clear();
                                  _error = null;
                                }),
                        ),
                      ),
                      if (_unit == 'mmol/L' && _sugarMg != null) ...[
                        const SizedBox(height: 8),
                        Text(
                          '= ${CareFormat.number(_sugarMg!.round())} mg/dL',
                          key: const ValueKey('sugar-converted'),
                          style: text.bodyMedium,
                        ),
                      ],
                      // Safety messages only; the app never diagnoses.
                      if (_sugarMg != null && _sugarMg! < 70) ...[
                        const SizedBox(height: 10),
                        const CareNotice(
                          'Low sugar. If you feel shaky, sweaty or confused, follow the low-sugar plan your doctor gave you now.',
                          key: ValueKey('sugar-low'),
                          error: true,
                        ),
                      ] else if (_sugarMg != null && _sugarMg! >= 300) ...[
                        const SizedBox(height: 10),
                        const CareNotice(
                          'Very high sugar. Check again. If it stays high or you feel unwell, contact your doctor.',
                          key: ValueKey('sugar-high'),
                          warning: true,
                        ),
                      ],
                    ],
                    // When it was measured: one slim line, tap to change.
                    const SizedBox(height: 8),
                    const Divider(height: 1),
                    InkWell(
                      key: const ValueKey('reading-time'),
                      onTap: _busy ? null : _pick,
                      child: Padding(
                        padding: const EdgeInsets.only(top: 10),
                        child: Row(
                          children: [
                            const Icon(Icons.event_outlined, size: 20, color: AppTheme.tealDark),
                            const SizedBox(width: 10),
                            Text('Measured', style: text.bodyMedium?.copyWith(fontWeight: FontWeight.w600)),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                CareFormat.stamp(_at.toIso8601String()),
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: text.bodyMedium?.copyWith(color: AppTheme.muted),
                              ),
                            ),
                            Text(
                              'Change',
                              style: text.labelLarge?.copyWith(color: AppTheme.tealDark, fontWeight: FontWeight.w700),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              if (_error != null) ...[
                const SizedBox(height: 12),
                CareNotice(_error!, error: true),
              ],
              const SizedBox(height: 10),
              Row(
                children: [
                  const Icon(Icons.cloud_outlined, size: 16, color: AppTheme.muted),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      'Needs an internet connection to save.',
                      style: text.bodySmall?.copyWith(color: AppTheme.muted),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
        bottomNavigationBar: CareSaveBar(
          label: 'Save reading',
          busy: _busy,
          onSave: _save,
        ),
      ),
    );
  }
}
