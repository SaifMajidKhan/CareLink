import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import 'bp_monitor_guide.dart';
import 'care_card.dart';

/// A drawn home sugar meter (glucometer). While the patient types, the
/// screen lights up yellow and shows their number, like the blood-pressure
/// monitor drawing.
class SugarMeterGuide extends StatelessWidget {
  const SugarMeterGuide({
    super.key,
    this.focused = false,
    this.value = '',
    this.unit = 'mg/dL',
  });

  final bool focused;
  final String value, unit;

  static const _lit = Color(0xFFFDE68A);
  static const _labelColor = Color(0xFFB45309);

  bool get _mmol => unit == 'mmol/L';

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final example = _mmol ? '6.5' : '118';
    final (label, title, tip) = focused
        ? (
            'SUGAR',
            'The big number on the screen',
            'Type it exactly as your meter shows it, like $example.',
          )
        : (
            'HOW TO READ IT',
            'The big number on your sugar meter',
            'Most meters show mg/dL, like 118. If yours shows a number with a dot, like 6.5, choose mmol/L.',
          );
    final meter = Semantics(
      image: true,
      label: 'Sugar meter screen showing the reading and its unit',
      child: ExcludeSemantics(
        child: Container(
          width: 128,
          padding: const EdgeInsets.fromLTRB(10, 12, 10, 12),
          decoration: const BoxDecoration(
            color: Color(0xFF3F4A52),
            borderRadius: BorderRadius.vertical(
              top: Radius.circular(22),
              bottom: Radius.circular(30),
            ),
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              AnimatedContainer(
                key: ValueKey(focused ? 'sugar-screen-lit' : 'sugar-screen'),
                duration: const Duration(milliseconds: 200),
                width: double.infinity,
                padding: const EdgeInsets.fromLTRB(8, 6, 8, 6),
                decoration: BoxDecoration(
                  color: focused ? _lit : const Color(0xFFC9D6C3),
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(
                    color: focused ? BpMonitorGuide.highlight : Colors.transparent,
                    width: 2.5,
                  ),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    FittedBox(
                      fit: BoxFit.scaleDown,
                      child: Text(
                        value.isEmpty ? example : value,
                        maxLines: 1,
                        style: const TextStyle(
                          fontFamily: 'monospace',
                          fontSize: 34,
                          height: 1.1,
                          fontWeight: FontWeight.w700,
                          color: Color(0xFF1B2620),
                          fontFeatures: [FontFeature.tabularFigures()],
                        ),
                      ),
                    ),
                    Text(
                      unit,
                      style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: Color(0xFF26332B)),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 8),
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  for (var i = 0; i < 2; i++)
                    Container(
                      width: 20,
                      height: 20,
                      margin: const EdgeInsets.symmetric(horizontal: 5),
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        border: Border.all(color: const Color(0xFF8FA3A8), width: 2),
                      ),
                    ),
                ],
              ),
              const SizedBox(height: 8),
              // The test-strip slot.
              Container(
                width: 30,
                height: 9,
                decoration: BoxDecoration(
                  color: const Color(0xFFE8D9A8),
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
            ],
          ),
        ),
      ),
    );
    return CareCard(
      key: const ValueKey('sugar-meter-guide'),
      padding: const EdgeInsets.all(12),
      child: Row(
        children: [
          meter,
          const SizedBox(width: 12),
          Expanded(
            child: Semantics(
              liveRegion: true,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    label,
                    style: text.labelSmall?.copyWith(color: _labelColor, fontWeight: FontWeight.w700, letterSpacing: .3),
                  ),
                  const SizedBox(height: 4),
                  Text(title, key: const ValueKey('sugar-tip-title'), style: text.titleSmall),
                  const SizedBox(height: 4),
                  Text(tip, style: text.bodySmall?.copyWith(color: AppTheme.muted)),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
