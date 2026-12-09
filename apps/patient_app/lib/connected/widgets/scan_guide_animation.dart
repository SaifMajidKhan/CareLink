import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';

/// A short guide played each time the scan screen opens: put the slip flat,
/// use good light, fit the page in the frame, hold steady, and CareLink
/// reads the medicines for you to check.
///
/// It plays once (about 7 seconds) and can be watched again. With "remove
/// animations" turned on in the phone settings it shows the finished picture
/// and all the steps at once.
class ScanGuideAnimation extends StatefulWidget {
  const ScanGuideAnimation({super.key});

  static const steps = [
    (Icons.description_outlined, 'Put the prescription flat on a table'),
    (Icons.wb_sunny_outlined, 'Use good light, with no shadows'),
    (Icons.crop_free_rounded, 'Fit the whole page inside the frame'),
    (Icons.photo_camera_outlined, 'Hold the phone steady and take the photo'),
    (Icons.fact_check_outlined, 'CareLink reads the medicines. You check them.'),
  ];

  /// When each step starts, as a fraction of the whole guide.
  static const starts = [0.0, 0.15, 0.32, 0.47, 0.72];

  @override
  State<ScanGuideAnimation> createState() => _ScanGuideAnimationState();
}

class _ScanGuideAnimationState extends State<ScanGuideAnimation>
    with SingleTickerProviderStateMixin {
  late final _controller = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 7000),
  );
  bool _still = false;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _still = MediaQuery.disableAnimationsOf(context);
    if (_still) {
      _controller.value = 1;
    } else if (!_controller.isAnimating && _controller.value == 0) {
      _controller.forward();
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  void _replay() => _controller.forward(from: 0);

  static double _part(double t, double from, double to) =>
      Curves.easeOut.transform(((t - from) / (to - from)).clamp(0.0, 1.0));

  int _step(double t) {
    var step = 0;
    for (var i = 0; i < ScanGuideAnimation.starts.length; i++) {
      if (t >= ScanGuideAnimation.starts[i]) step = i;
    }
    return step;
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Semantics(
      label: 'How to scan: ${ScanGuideAnimation.steps.map((s) => s.$2).join('. ')}.',
      child: AnimatedBuilder(
        animation: _controller,
        builder: (context, _) {
          final t = _controller.value;
          final step = _step(t);
          final paper = _part(t, 0.0, 0.10);
          final sun = _part(t, 0.15, 0.27);
          final frame = _part(t, 0.32, 0.44);
          final flash = t >= 0.47 && t < 0.52 ? 1 - (t - 0.47) / 0.05 : 0.0;
          final sweep = (t - 0.52) / 0.18;
          final chips = [for (var i = 0; i < 3; i++) _part(t, 0.74 + i * 0.06, 0.80 + i * 0.06)];
          return Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              ExcludeSemantics(
                child: Container(
                  key: const ValueKey('scan-guide'),
                  height: 290,
                  decoration: BoxDecoration(
                    color: Color.lerp(AppTheme.tealSoft, const Color(0xFFF2FAF8), sun),
                    borderRadius: BorderRadius.circular(24),
                  ),
                  clipBehavior: Clip.antiAlias,
                  child: Stack(
                    alignment: Alignment.topCenter,
                    children: [
                      // Good light: a sun that fades in.
                      Positioned(
                        top: 14,
                        left: 16,
                        child: Opacity(
                          opacity: sun,
                          child: Transform.scale(
                            scale: 0.7 + 0.3 * sun,
                            child: const Icon(Icons.wb_sunny_rounded, size: 34, color: Color(0xFFF59E0B)),
                          ),
                        ),
                      ),
                      // The prescription slip.
                      Positioned(
                        top: 22 + 24 * (1 - paper),
                        child: Opacity(
                          opacity: paper,
                          child: _Paper(sweep: sweep),
                        ),
                      ),
                      // The camera frame around the page.
                      Positioned(
                        top: 10,
                        child: Opacity(
                          opacity: frame,
                          child: Transform.scale(
                            scale: 1.15 - 0.15 * frame,
                            child: CustomPaint(
                              size: const Size(166, 176),
                              painter: _CornersPainter(),
                            ),
                          ),
                        ),
                      ),
                      // The photo flash.
                      if (flash > 0)
                        Positioned.fill(
                          child: ColoredBox(color: Colors.white.withValues(alpha: 0.8 * flash)),
                        ),
                      // The medicines found, popping in one by one.
                      Positioned(
                        left: 24,
                        right: 24,
                        bottom: 12,
                        child: MediaQuery.withClampedTextScaling(
                          maxScaleFactor: 1.2,
                          child: Column(
                          children: [
                            for (final (i, name) in const [
                              'Amlodipine 5 mg · morning',
                              'Metformin 500 mg · twice a day',
                              'Losartan 50 mg · at night',
                            ].indexed)
                              Opacity(
                                opacity: chips[i],
                                child: Transform.translate(
                                  offset: Offset(0, 8 * (1 - chips[i])),
                                  child: _Chip(name),
                                ),
                              ),
                          ],
                        ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 12),
              if (_still)
                for (final (icon, label) in ScanGuideAnimation.steps)
                  _StepLine(icon: icon, label: label)
              else ...[
                AnimatedSwitcher(
                  duration: const Duration(milliseconds: 250),
                  child: _StepLine(
                    key: ValueKey('scan-step-$step'),
                    icon: ScanGuideAnimation.steps[step].$1,
                    label: '${step + 1}. ${ScanGuideAnimation.steps[step].$2}',
                    big: true,
                  ),
                ),
                const SizedBox(height: 6),
                Row(
                  children: [
                    for (var i = 0; i < ScanGuideAnimation.steps.length; i++)
                      AnimatedContainer(
                        duration: const Duration(milliseconds: 250),
                        margin: const EdgeInsets.only(right: 6),
                        width: i == step ? 22 : 8,
                        height: 8,
                        decoration: BoxDecoration(
                          color: i <= step ? AppTheme.tealDark : const Color(0xFFC8D3D1),
                          borderRadius: BorderRadius.circular(4),
                        ),
                      ),
                    const Spacer(),
                    if (t >= 1)
                      TextButton.icon(
                        key: const ValueKey('scan-guide-replay'),
                        onPressed: _replay,
                        icon: const Icon(Icons.replay_rounded, size: 18),
                        label: Text('Watch again', style: text.labelLarge),
                      ),
                  ],
                ),
              ],
            ],
          );
        },
      ),
    );
  }
}

class _Paper extends StatelessWidget {
  const _Paper({required this.sweep});

  /// 0 to 1 while the scan line moves down the page.
  final double sweep;

  @override
  Widget build(BuildContext context) {
    Widget line(double width, {bool dark = false}) => Container(
      width: width,
      height: 6,
      margin: const EdgeInsets.only(top: 8),
      decoration: BoxDecoration(
        color: dark ? const Color(0xFFC4D0CE) : const Color(0xFFD9E2E0),
        borderRadius: BorderRadius.circular(3),
      ),
    );
    return Container(
      width: 140,
      height: 150,
      padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        boxShadow: const [BoxShadow(color: Color(0x24115E59), blurRadius: 16, offset: Offset(0, 6))],
      ),
      child: Stack(
        clipBehavior: Clip.none,
        children: [
          Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text(
                'Rx',
                style: TextStyle(fontSize: 20, fontWeight: FontWeight.w700, fontStyle: FontStyle.italic, color: AppTheme.tealDark),
              ),
              line(100, dark: true),
              line(80),
              line(108, dark: true),
              line(66),
              line(92, dark: true),
            ],
          ),
          if (sweep > 0 && sweep < 1)
            Positioned(
              left: -14,
              right: -14,
              top: -10 + 150 * sweep,
              child: Container(
                height: 3,
                decoration: const BoxDecoration(
                  color: Color(0xFF14B8A6),
                  boxShadow: [BoxShadow(color: Color(0x7314B8A6), blurRadius: 12, spreadRadius: 3)],
                ),
              ),
            ),
        ],
      ),
    );
  }
}

/// Four L-shaped corners, like a camera's document frame.
class _CornersPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = AppTheme.tealDark
      ..strokeWidth = 4
      ..strokeCap = StrokeCap.round
      ..style = PaintingStyle.stroke;
    const l = 22.0;
    final w = size.width, h = size.height;
    for (final (x, y, dx, dy) in [(0.0, 0.0, 1.0, 1.0), (w, 0.0, -1.0, 1.0), (0.0, h, 1.0, -1.0), (w, h, -1.0, -1.0)]) {
      canvas.drawLine(Offset(x, y), Offset(x + l * dx, y), paint);
      canvas.drawLine(Offset(x, y), Offset(x, y + l * dy), paint);
    }
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

class _Chip extends StatelessWidget {
  const _Chip(this.label);
  final String label;

  @override
  Widget build(BuildContext context) => Container(
    margin: const EdgeInsets.only(top: 5),
    padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
    decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(10)),
    child: Row(
      children: [
        const Icon(Icons.check_rounded, size: 16, color: AppTheme.teal),
        const SizedBox(width: 6),
        Expanded(
          child: Text(
            label,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600),
          ),
        ),
      ],
    ),
  );
}

class _StepLine extends StatelessWidget {
  const _StepLine({super.key, required this.icon, required this.label, this.big = false});
  final IconData icon;
  final String label;
  final bool big;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          Container(
            width: 36,
            height: 36,
            decoration: BoxDecoration(color: AppTheme.tealSoft, borderRadius: BorderRadius.circular(11)),
            child: Icon(icon, size: 20, color: AppTheme.tealDark),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Text(
              label,
              style: big
                  ? text.titleMedium?.copyWith(fontWeight: FontWeight.w600)
                  : text.bodyLarge,
            ),
          ),
        ],
      ),
    );
  }
}
