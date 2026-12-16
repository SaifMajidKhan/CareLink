import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';

/// The CareLink mark: a heart with a pulse line, the same drawing as the
/// app icon (android/app/src/main/res/mipmap-*), so the app and its icon match.
class CareLinkHeart extends StatelessWidget {
  const CareLinkHeart({
    super.key,
    this.size = 24,
    this.heart = Colors.white,
    this.pulse = AppTheme.teal,
  });

  final double size;
  final Color heart, pulse;

  @override
  Widget build(BuildContext context) => ExcludeSemantics(
    child: CustomPaint(size: Size.square(size), painter: _HeartPainter(heart, pulse)),
  );
}

/// The app icon in a rounded square: white heart, green pulse on CareLink green.
class CareLinkMark extends StatelessWidget {
  const CareLinkMark({super.key, this.size = 40});
  final double size;

  @override
  Widget build(BuildContext context) => Container(
    width: size,
    height: size,
    alignment: Alignment.center,
    decoration: BoxDecoration(color: AppTheme.teal, borderRadius: BorderRadius.circular(size * 0.3)),
    child: CareLinkHeart(size: size * 0.62),
  );
}

class _HeartPainter extends CustomPainter {
  const _HeartPainter(this.heart, this.pulse);
  final Color heart, pulse;

  @override
  void paint(Canvas canvas, Size size) {
    // Drawn in a 100 × 100 box, like the icon.
    final k = size.shortestSide / 100;
    Offset p(double x, double y) => Offset(x * k, (y + 3) * k);
    final shape = Path()
      ..moveTo(p(50, 90).dx, p(50, 90).dy)
      ..cubicTo(p(18, 67).dx, p(18, 67).dy, p(4, 50).dx, p(4, 50).dy, p(4, 32).dx, p(4, 32).dy)
      ..cubicTo(p(4, 17).dx, p(4, 17).dy, p(15, 7).dx, p(15, 7).dy, p(29, 7).dx, p(29, 7).dy)
      ..cubicTo(p(38, 7).dx, p(38, 7).dy, p(45, 12).dx, p(45, 12).dy, p(50, 19).dx, p(50, 19).dy)
      ..cubicTo(p(55, 12).dx, p(55, 12).dy, p(62, 7).dx, p(62, 7).dy, p(71, 7).dx, p(71, 7).dy)
      ..cubicTo(p(85, 7).dx, p(85, 7).dy, p(96, 17).dx, p(96, 17).dy, p(96, 32).dx, p(96, 32).dy)
      ..cubicTo(p(96, 50).dx, p(96, 50).dy, p(82, 67).dx, p(82, 67).dy, p(50, 90).dx, p(50, 90).dy)
      ..close();
    canvas.drawPath(shape, Paint()..color = heart..isAntiAlias = true);
    const points = [(14.0, 47.0), (34.0, 47.0), (41.0, 35.0), (50.0, 63.0), (59.0, 27.0), (65.0, 47.0), (86.0, 47.0)];
    final line = Path()..moveTo(p(points.first.$1, points.first.$2).dx, p(points.first.$1, points.first.$2).dy);
    for (final (x, y) in points.skip(1)) {
      final o = p(x, y);
      line.lineTo(o.dx, o.dy);
    }
    canvas.drawPath(
      line,
      Paint()
        ..color = pulse
        ..style = PaintingStyle.stroke
        ..strokeWidth = 7.5 * k
        ..strokeCap = StrokeCap.round
        ..strokeJoin = StrokeJoin.round
        ..isAntiAlias = true,
    );
  }

  @override
  bool shouldRepaint(_HeartPainter old) => old.heart != heart || old.pulse != pulse;
}
