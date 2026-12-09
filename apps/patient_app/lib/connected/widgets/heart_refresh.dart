import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';

/// Pull to refresh with the CareLink heart.
///
/// Pulling down at the top of the list brings a heart down from above and
/// draws its outline as you pull. Let go past the line and a teal stroke runs
/// around the heart while [onRefresh] works; when it is done the heart fills,
/// beats once and slides back up. Used in place of [RefreshIndicator].
class HeartRefresh extends StatefulWidget {
  const HeartRefresh({super.key, required this.onRefresh, required this.child});

  final Future<void> Function() onRefresh;
  final Widget child;

  @override
  State<HeartRefresh> createState() => _HeartRefreshState();
}

class _HeartRefreshState extends State<HeartRefresh> with TickerProviderStateMixin {
  static const _trigger = 70.0, _rest = 76.0, _max = 120.0;

  /// How far the page is pulled down, in pixels.
  double _pull = 0;
  bool _armed = false, _refreshing = false, _done = false;

  late final AnimationController _snap = AnimationController(vsync: this, duration: const Duration(milliseconds: 260))
    ..addListener(() => setState(() => _pull = _snapFrom + (_snapTo - _snapFrom) * Curves.easeOutCubic.transform(_snap.value)));
  late final AnimationController _trace = AnimationController(vsync: this, duration: const Duration(milliseconds: 1100));
  late final AnimationController _beat = AnimationController(vsync: this, duration: const Duration(milliseconds: 420));
  double _snapFrom = 0, _snapTo = 0;

  @override
  void dispose() {
    _snap.dispose();
    _trace.dispose();
    _beat.dispose();
    super.dispose();
  }

  Future<void> _moveTo(double target) async {
    _snapFrom = _pull;
    _snapTo = target;
    await _snap.forward(from: 0);
  }

  Future<void> _start() async {
    setState(() {
      _refreshing = true;
      _done = false;
    });
    await _moveTo(_rest);
    _trace.repeat();
    try {
      // A short minimum so the heart is seen even when the update is instant.
      await Future.wait([widget.onRefresh(), Future<void>.delayed(const Duration(milliseconds: 900))]);
    } catch (_) {
      // The page shows its own error message.
    }
    if (!mounted) return;
    _trace.stop();
    setState(() => _done = true);
    await _beat.forward(from: 0);
    if (!mounted) return;
    await _moveTo(0);
    if (!mounted) return;
    setState(() {
      _refreshing = false;
      _done = false;
    });
  }

  bool _onScroll(ScrollNotification n) {
    if (n.depth != 0 || n.metrics.axis != Axis.vertical) return false;
    if (_refreshing) return false;
    if (n is ScrollStartNotification) {
      _armed = n.dragDetails != null && n.metrics.extentBefore == 0;
      if (_armed) _snap.stop();
    } else if (n is OverscrollNotification) {
      if (_armed && n.overscroll < 0 && n.dragDetails != null) {
        setState(() => _pull = math.min(_max, _pull - n.overscroll * 0.55));
      }
    } else if (n is ScrollUpdateNotification) {
      if (_armed && n.dragDetails != null) {
        if (n.metrics.pixels < n.metrics.minScrollExtent) {
          // Bouncing scroll (iOS-style): the list itself shows the pull.
          setState(() => _pull = math.min(_max, (n.metrics.minScrollExtent - n.metrics.pixels) * 0.55));
        } else if (_pull > 0 && (n.scrollDelta ?? 0) > 0) {
          setState(() => _pull = math.max(0, _pull - n.scrollDelta!));
        }
      }
    } else if (n is ScrollEndNotification || (n is UserScrollNotification && n.direction.name == 'idle')) {
      if (_armed) _release();
    }
    return false;
  }

  void _release() {
    _armed = false;
    if (_refreshing) return;
    if (_pull >= _trigger) {
      _start();
    } else if (_pull > 0) {
      _moveTo(0);
    }
  }

  @override
  Widget build(BuildContext context) {
    final reduce = MediaQuery.disableAnimationsOf(context);
    final shown = _pull > 0 || _refreshing;
    return NotificationListener<OverscrollIndicatorNotification>(
      onNotification: (n) {
        // No Android glow at the top: the heart is the pull feedback.
        if (n.leading && n.depth == 0) n.disallowIndicator();
        return false;
      },
      child: NotificationListener<ScrollNotification>(
        onNotification: _onScroll,
        child: Stack(
          fit: StackFit.expand,
          children: [
            Transform.translate(offset: Offset(0, _pull), child: widget.child),
            if (shown)
              Positioned(
                top: _pull - 66,
                left: 0,
                right: 0,
                child: Center(
                  child: Semantics(
                    liveRegion: true,
                    label: _refreshing ? 'Refreshing' : 'Pull down to refresh',
                    child: AnimatedBuilder(
                      animation: Listenable.merge([_trace, _beat]),
                      builder: (context, _) {
                        final beat = _done && !reduce ? 1 + 0.16 * math.sin(_beat.value * math.pi) : 1.0;
                        return Container(
                          key: const ValueKey('heart-refresh'),
                          width: 56,
                          height: 56,
                          decoration: const BoxDecoration(
                            color: Colors.white,
                            shape: BoxShape.circle,
                            boxShadow: [BoxShadow(color: Color(0x2E115E59), blurRadius: 14, offset: Offset(0, 4))],
                          ),
                          child: Transform.scale(
                            scale: beat,
                            child: CustomPaint(
                              painter: _HeartPainter(
                                drawn: _refreshing ? 1 : (_pull / _trigger).clamp(0.0, 1.0),
                                runner: _refreshing && !_done ? _trace.value : null,
                                filled: _done,
                              ),
                            ),
                          ),
                        );
                      },
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _HeartPainter extends CustomPainter {
  _HeartPainter({required this.drawn, required this.runner, required this.filled});

  /// How much of the outline is drawn while pulling (0 to 1).
  final double drawn;

  /// Position of the running stroke while refreshing, or null.
  final double? runner;
  final bool filled;

  static Path _heart(Size size) {
    // A symmetric heart in a 48 x 48 box, scaled into the badge.
    final s = math.min(size.width, size.height) / 48;
    final dx = (size.width - 48 * s) / 2, dy = (size.height - 48 * s) / 2 + 1 * s;
    Offset p(double x, double y) => Offset(dx + x * s, dy + y * s);
    final a = p(24, 38), b = p(14, 31), c = p(8.5, 24), d = p(10, 18.5);
    final e = p(11.5, 12), f = p(19.5, 10.5), g = p(24, 16.5);
    final h = p(28.5, 10.5), i = p(36.5, 12), j = p(38, 18.5);
    final k = p(39.5, 24), l = p(34, 31);
    return Path()
      ..moveTo(g.dx, g.dy)
      ..cubicTo(h.dx, h.dy, i.dx, i.dy, j.dx, j.dy)
      ..cubicTo(k.dx, k.dy, l.dx, l.dy, a.dx, a.dy)
      ..cubicTo(b.dx, b.dy, c.dx, c.dy, d.dx, d.dy)
      ..cubicTo(e.dx, e.dy, f.dx, f.dy, g.dx, g.dy)
      ..close();
  }

  @override
  void paint(Canvas canvas, Size size) {
    final heart = _heart(size);
    final stroke = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 2.6
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round;
    canvas.drawPath(heart, Paint()..color = filled ? AppTheme.tealDark : const Color(0xFFCCFBF1));
    canvas.drawPath(heart, stroke..color = const Color(0xFFCFE3E0));
    if (filled) return;
    final metric = heart.computeMetrics().first;
    final length = metric.length;
    stroke
      ..color = AppTheme.tealDark
      ..strokeWidth = 3;
    final run = runner;
    if (run == null) {
      if (drawn > 0) canvas.drawPath(metric.extractPath(0, length * drawn), stroke);
      return;
    }
    final start = run * length, end = start + length * 0.32;
    canvas.drawPath(metric.extractPath(start, math.min(end, length)), stroke);
    if (end > length) canvas.drawPath(metric.extractPath(0, end - length), stroke);
  }

  @override
  bool shouldRepaint(_HeartPainter old) => old.drawn != drawn || old.runner != runner || old.filled != filled;
}
