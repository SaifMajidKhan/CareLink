import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../models/health_guide.dart';
import 'care_card.dart';

/// Short, numbered setup steps for the patient's phone brand, with a way to
/// switch to another brand if the detection is wrong.
class HealthSetupGuide extends StatefulWidget {
  const HealthSetupGuide({super.key, required this.initial});
  final HealthGuide initial;

  @override
  State<HealthSetupGuide> createState() => _HealthSetupGuideState();
}

class _HealthSetupGuideState extends State<HealthSetupGuide> {
  late HealthGuide _guide = widget.initial;
  bool _choosing = false;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return CareCard(
      key: ValueKey('guide-${_guide.key}'),
      padding: const EdgeInsets.fromLTRB(16, 16, 16, 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Set up on your ${_guide.phone} phone', style: text.titleMedium),
          Text('Share from ${_guide.app} once', style: text.bodySmall),
          const SizedBox(height: 12),
          for (var i = 0; i < _guide.steps.length; i++)
            _StepRow(number: i + 1, step: _guide.steps[i]),
          if (_guide.tip != null)
            Padding(
              padding: const EdgeInsets.only(top: 4, bottom: 4),
              child: Text(_guide.tip!, style: text.bodySmall),
            ),
          TextButton(
            onPressed: () => setState(() => _choosing = !_choosing),
            child: const Text('Using a different phone?'),
          ),
          if (_choosing)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  for (final guide in allGuides)
                    ChoiceChip(
                      label: Text(guide.phone),
                      selected: guide.key == _guide.key,
                      onSelected: (_) => setState(() {
                        _guide = guide;
                        _choosing = false;
                      }),
                    ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

class _StepRow extends StatelessWidget {
  const _StepRow({required this.number, required this.step});
  final int number;
  final GuideStep step;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: 10),
    child: Row(
      children: [
        CircleAvatar(
          radius: 13,
          backgroundColor: AppTheme.teal,
          child: Text(
            '$number',
            style: const TextStyle(
              color: Colors.white,
              fontWeight: FontWeight.w700,
              fontSize: 13,
            ),
          ),
        ),
        const SizedBox(width: 10),
        Container(
          padding: const EdgeInsets.all(6),
          decoration: BoxDecoration(
            color: AppTheme.tealSoft,
            borderRadius: BorderRadius.circular(10),
          ),
          child: Icon(step.icon, size: 20, color: AppTheme.teal),
        ),
        const SizedBox(width: 10),
        Expanded(
          child: Text(step.text, style: Theme.of(context).textTheme.bodyMedium),
        ),
      ],
    ),
  );
}
