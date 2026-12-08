import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../widgets/care_card.dart';

/// Which number on a home blood-pressure monitor a field is about.
enum BpPart { sys, dia, pul }

/// A drawn home blood-pressure monitor that lights up the number the
/// patient is typing, with a tip saying where to find it on their machine.
///
/// Every upper-arm monitor shows SYS on top, DIA in the middle and PUL at
/// the bottom, so the drawing is generic rather than one brand.
class BpMonitorGuide extends StatelessWidget {
  const BpMonitorGuide({
    super.key,
    this.focus,
    this.systolic = '',
    this.diastolic = '',
    this.pulse = '',
  });

  final BpPart? focus;
  final String systolic, diastolic, pulse;

  static const highlight = Color(0xFFF59E0B);
  static const _lit = Color(0xFFFDE68A);
  static const _labelColor = Color(0xFFB45309);

  static const _tips = <BpPart?, (String, String, String)>{
    null: (
      'HOW TO READ IT',
      'Use the numbers on your machine',
      'Tap a box below. The matching number on the screen lights up.',
    ),
    BpPart.sys: (
      'SYSTOLIC',
      'The TOP big number',
      'Next to SYS on your machine. It is the biggest number, like 120.',
    ),
    BpPart.dia: (
      'DIASTOLIC',
      'The MIDDLE big number',
      'Next to DIA on your machine, under the top one, like 80.',
    ),
    BpPart.pul: (
      'PULSE',
      'The BOTTOM small number',
      'Next to PUL or a heart sign. Your heartbeats per minute, like 72.',
    ),
  };

  Widget _row(BpPart part, String label, String value, String example, double size) {
    final on = focus == part;
    return AnimatedOpacity(
      duration: const Duration(milliseconds: 200),
      opacity: focus != null && !on ? 0.3 : 1,
      child: AnimatedContainer(
        key: ValueKey('bp-row-${part.name}${on ? '-lit' : ''}'),
        duration: const Duration(milliseconds: 200),
        padding: const EdgeInsets.symmetric(horizontal: 4),
        decoration: BoxDecoration(
          color: on ? _lit : Colors.transparent,
          borderRadius: BorderRadius.circular(6),
          border: Border.all(color: on ? highlight : Colors.transparent, width: 2.5),
        ),
        child: Row(
          children: [
            SizedBox(
              width: 28,
              child: Text(
                label,
                style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: Color(0xFF26332B)),
              ),
            ),
            Expanded(
              child: Text(
                value.isEmpty ? example : value,
                textAlign: TextAlign.right,
                maxLines: 1,
                style: TextStyle(
                  fontFamily: 'monospace',
                  fontSize: size,
                  height: 1.1,
                  fontWeight: FontWeight.w600,
                  color: const Color(0xFF1B2620),
                  fontFeatures: const [FontFeature.tabularFigures()],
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
    final text = Theme.of(context).textTheme;
    final (label, title, tip) = _tips[focus]!;
    final monitor = Semantics(
      image: true,
      label: 'Blood pressure monitor screen: SYS on top, DIA in the middle, PUL at the bottom',
      child: ExcludeSemantics(
        child: Container(
          width: 168,
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(color: const Color(0xFF2F3E46), borderRadius: BorderRadius.circular(18)),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 6),
                decoration: BoxDecoration(color: const Color(0xFFC9D6C3), borderRadius: BorderRadius.circular(10)),
                child: Column(
                  children: [
                    _row(BpPart.sys, 'SYS', systolic, '120', 32),
                    const SizedBox(height: 3),
                    _row(BpPart.dia, 'DIA', diastolic, '80', 32),
                    const SizedBox(height: 3),
                    _row(BpPart.pul, 'PUL', pulse, '72', 22),
                  ],
                ),
              ),
              const SizedBox(height: 8),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceEvenly,
                children: [
                  for (final filled in const [false, true, false])
                    Container(
                      width: 26,
                      height: 26,
                      decoration: BoxDecoration(
                        shape: BoxShape.circle,
                        color: filled ? const Color(0xFF3C4E57) : null,
                        border: Border.all(color: const Color(0xFF8FA3A8), width: 2),
                      ),
                    ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
    return CareCard(
      key: const ValueKey('bp-monitor-guide'),
      padding: const EdgeInsets.all(12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          monitor,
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
                  Text(title, key: const ValueKey('bp-tip-title'), style: text.titleSmall),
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
