import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';

/// Loading placeholders: grey shapes where the real content will appear,
/// with a soft light sweeping across them.
///
/// The sweep runs for about 20 seconds at most, then stays still, so a page
/// that is stuck loading does not animate forever (and tests can settle).
class Shimmer extends StatefulWidget {
  const Shimmer({super.key, required this.child});
  final Widget child;

  @override
  State<Shimmer> createState() => _ShimmerState();
}

class _ShimmerState extends State<Shimmer> with SingleTickerProviderStateMixin {
  late final AnimationController _sweep = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 1300),
  );
  int _rounds = 0;

  @override
  void initState() {
    super.initState();
    _sweep.addStatusListener((status) {
      if (status == AnimationStatus.completed && ++_rounds < 15 && mounted) {
        _sweep.forward(from: 0);
      }
    });
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (!MediaQuery.disableAnimationsOf(context) && !_sweep.isAnimating && _rounds == 0) {
      _sweep.forward();
    }
  }

  @override
  void dispose() {
    _sweep.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Semantics(
    label: 'Loading',
    liveRegion: true,
    child: ExcludeSemantics(
      child: AnimatedBuilder(
        animation: _sweep,
        child: widget.child,
        builder: (context, child) => ShaderMask(
          blendMode: BlendMode.srcATop,
          shaderCallback: (bounds) => LinearGradient(
            colors: const [Color(0x00FFFFFF), Color(0x8CFFFFFF), Color(0x00FFFFFF)],
            stops: const [0.35, 0.5, 0.65],
            transform: _Slide(_sweep.isAnimating ? _sweep.value : -1),
          ).createShader(bounds),
          child: child,
        ),
      ),
    ),
  );
}

class _Slide extends GradientTransform {
  const _Slide(this.t);
  final double t;

  @override
  Matrix4 transform(Rect bounds, {TextDirection? textDirection}) =>
      Matrix4.translationValues(bounds.width * (t * 2 - 1), 0, 0);
}

/// One grey shape. [dark] is for shapes on the teal card.
class SkeletonBox extends StatelessWidget {
  const SkeletonBox({super.key, this.width, required this.height, this.radius = 8, this.dark = false});
  final double? width;
  final double height, radius;
  final bool dark;

  @override
  Widget build(BuildContext context) => Container(
    width: width,
    height: height,
    decoration: BoxDecoration(
      color: dark ? const Color(0xFF1D6E68) : const Color(0xFFE3E9E8),
      borderRadius: BorderRadius.circular(radius),
    ),
  );
}

Widget _card({required Widget child, EdgeInsetsGeometry padding = const EdgeInsets.all(14)}) => Container(
  padding: padding,
  decoration: BoxDecoration(
    color: Colors.white,
    borderRadius: BorderRadius.circular(22),
    border: Border.all(color: AppTheme.border),
  ),
  child: child,
);

Widget _lines(double first, [double second = 90]) => Column(
  crossAxisAlignment: CrossAxisAlignment.start,
  children: [
    SkeletonBox(width: first, height: 14, radius: 7),
    const SizedBox(height: 7),
    SkeletonBox(width: second, height: 10, radius: 5),
  ],
);

/// A card of list rows: a round shape, two lines and a small trailing circle.
class CardSkeleton extends StatelessWidget {
  const CardSkeleton({super.key, this.rows = 4, this.title = true, this.leading = true});
  final int rows;
  final bool title, leading;

  static const _widths = [150.0, 120.0, 170.0, 135.0, 160.0, 110.0];

  @override
  Widget build(BuildContext context) => Shimmer(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (title) ...[
          const Padding(
            padding: EdgeInsets.fromLTRB(4, 8, 4, 10),
            child: Align(alignment: Alignment.centerLeft, child: SkeletonBox(width: 160, height: 16)),
          ),
        ],
        _card(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
          child: Column(
            children: [
              for (var i = 0; i < rows; i++) ...[
                if (i > 0) const Divider(height: 1),
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 12),
                  child: Row(
                    children: [
                      if (leading) ...[
                        const SkeletonBox(width: 40, height: 40, radius: 20),
                        const SizedBox(width: 12),
                      ],
                      Expanded(
                        child: Align(
                          alignment: Alignment.centerLeft,
                          child: _lines(_widths[i % _widths.length]),
                        ),
                      ),
                      const SkeletonBox(width: 28, height: 28, radius: 14),
                    ],
                  ),
                ),
              ],
            ],
          ),
        ),
      ],
    ),
  );
}

/// The Today screen while its first data loads: next-dose card, Scan,
/// the four shortcut tiles and today's medicines, each where it will appear.
class TodaySkeleton extends StatelessWidget {
  const TodaySkeleton({super.key});

  @override
  Widget build(BuildContext context) => Shimmer(
    key: const ValueKey('today-skeleton'),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(color: AppTheme.tealDark, borderRadius: BorderRadius.circular(22)),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Container(
                    width: 64,
                    height: 64,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      border: Border.all(color: const Color(0xFF2C7A74), width: 7),
                    ),
                  ),
                  const SizedBox(width: 14),
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        SkeletonBox(width: 70, height: 11, radius: 6, dark: true),
                        SizedBox(height: 8),
                        SkeletonBox(width: 170, height: 18, dark: true),
                        SizedBox(height: 8),
                        SkeletonBox(width: 120, height: 11, radius: 6, dark: true),
                      ],
                    ),
                  ),
                ],
              ),
              const SizedBox(height: 14),
              const Row(
                children: [
                  Expanded(child: SkeletonBox(height: 50, radius: 25, dark: true)),
                  SizedBox(width: 8),
                  SkeletonBox(width: 64, height: 50, radius: 25, dark: true),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        _card(
          child: Row(
            children: [
              const SkeletonBox(width: 48, height: 48, radius: 14),
              const SizedBox(width: 14),
              Expanded(child: Align(alignment: Alignment.centerLeft, child: _lines(150, 200))),
            ],
          ),
        ),
        const SizedBox(height: 16),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceAround,
          children: [
            for (var i = 0; i < 4; i++)
              const Column(
                children: [
                  SkeletonBox(width: 56, height: 56, radius: 18),
                  SizedBox(height: 8),
                  SkeletonBox(width: 50, height: 10, radius: 5),
                ],
              ),
          ],
        ),
        const SizedBox(height: 18),
        const Align(alignment: Alignment.centerLeft, child: SkeletonBox(width: 150, height: 16)),
        const SizedBox(height: 10),
        _card(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
          child: Column(
            children: [
              for (var i = 0; i < 4; i++) ...[
                if (i > 0) const Divider(height: 1),
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 12),
                  child: Row(
                    children: [
                      const SkeletonBox(width: 52, height: 12, radius: 6),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Align(
                          alignment: Alignment.centerLeft,
                          child: _lines(CardSkeleton._widths[i]),
                        ),
                      ),
                      const SkeletonBox(width: 32, height: 32, radius: 16),
                    ],
                  ),
                ),
              ],
            ],
          ),
        ),
      ],
    ),
  );
}

/// The Health tab while readings load: BP and sugar cards with their candle
/// rows, then the two small cards.
class HealthSkeleton extends StatelessWidget {
  const HealthSkeleton({super.key});

  Widget _big() => _card(
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Row(
          children: [
            SkeletonBox(width: 40, height: 40, radius: 13),
            SizedBox(width: 10),
            SkeletonBox(width: 120, height: 14, radius: 7),
          ],
        ),
        const SizedBox(height: 14),
        const SkeletonBox(width: 130, height: 26),
        const SizedBox(height: 8),
        const SkeletonBox(width: 170, height: 10, radius: 5),
        const SizedBox(height: 16),
        Row(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            for (final h in const [14.0, 22.0, 10.0, 26.0, 18.0, 12.0, 30.0])
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 3),
                  child: SkeletonBox(height: h, radius: 6),
                ),
              ),
          ],
        ),
      ],
    ),
  );

  Widget _small() => _card(
    child: const Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SkeletonBox(width: 32, height: 32, radius: 11),
        SizedBox(height: 12),
        SkeletonBox(width: 90, height: 20),
        SizedBox(height: 8),
        SkeletonBox(width: 110, height: 10, radius: 5),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) => Shimmer(
    key: const ValueKey('health-skeleton'),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        _big(),
        const SizedBox(height: 10),
        _big(),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(child: _small()),
            const SizedBox(width: 10),
            Expanded(child: _small()),
          ],
        ),
      ],
    ),
  );
}
