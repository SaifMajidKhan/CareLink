import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../models/care_report.dart';
import '../utils/care_format.dart';

/// Chart colours. Statuses are also named in words (legend and screen-reader
/// labels), so colour is never the only signal.
class ReportColors {
  static const taken = AppTheme.tealDark;
  static const skipped = Color(0xFFE0A33B);
  static const unconfirmed = Color(0xFFD5DEE6);
  static const systolic = AppTheme.tealDark;
  static const diastolic = Color(0xFF7C83DB);
  static const grid = Color(0xFFE8EEF0);
  static const axis = Color(0xFF8A9AA8);
}

/// One stacked bar per day: taken (bottom), skipped, not confirmed (top),
/// with light grid lines and, for a week or less, "taken of due" on top.
class DailyDoseChart extends StatelessWidget {
  const DailyDoseChart({super.key, required this.days});
  final List<DayCount> days;

  @override
  Widget build(BuildContext context) {
    final most = math.max(1, days.fold<int>(0, (m, d) => math.max(m, d.due)));
    final few = days.length <= 7;
    final text = Theme.of(context).textTheme;
    final axis = text.labelSmall?.copyWith(color: ReportColors.axis);
    final today = DateUtils.dateOnly(DateTime.now());
    return Semantics(
      container: true,
      label: [
        for (final day in days)
          if (day.due > 0)
            '${CareFormat.date(day.date)}: ${day.taken} taken, ${day.skipped} skipped, ${day.unconfirmed} not confirmed',
      ].join('. '),
      child: ExcludeSemantics(
        child: SizedBox(
          height: 180,
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              // Y axis: 0 and the most doses in one day.
              SizedBox(
                width: 22,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SizedBox(height: few ? 18 : 4),
                    Text('$most', style: axis),
                    const Spacer(),
                    Text('0', style: axis),
                    const SizedBox(height: 24),
                  ],
                ),
              ),
              Expanded(
                child: Stack(
                  children: [
                    // Grid lines at the top, middle and bottom of the bars.
                    Positioned.fill(
                      top: few ? 24 : 10,
                      bottom: 30,
                      child: Column(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          for (var i = 0; i < 3; i++)
                            Container(height: 1, color: ReportColors.grid),
                        ],
                      ),
                    ),
                    Row(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        for (var i = 0; i < days.length; i++)
                          Expanded(
                            child: Padding(
                              padding: EdgeInsets.symmetric(horizontal: few ? 6 : 1.2),
                              child: Column(
                                children: [
                                  if (few)
                                    SizedBox(
                                      height: 18,
                                      child: days[i].due == 0
                                          ? null
                                          : FittedBox(
                                              child: Text(
                                                '${days[i].taken}/${days[i].due}',
                                                style: text.labelSmall?.copyWith(fontWeight: FontWeight.w700),
                                              ),
                                            ),
                                    ),
                                  SizedBox(height: few ? 6 : 10),
                                  Expanded(child: _Bar(day: days[i], most: most, wide: few)),
                                  const SizedBox(height: 8),
                                  SizedBox(
                                    height: 22,
                                    child: FittedBox(
                                      fit: BoxFit.scaleDown,
                                      child: Text(
                                        few
                                            ? CareFormat.weekday(days[i].date)
                                            : (i % 5 == 0 || i == days.length - 1)
                                            ? '${days[i].date.day}'
                                            : '',
                                        style: DateUtils.isSameDay(days[i].date, today)
                                            ? axis?.copyWith(color: AppTheme.tealDark, fontWeight: FontWeight.w700)
                                            : axis,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ),
                      ],
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Bar extends StatelessWidget {
  const _Bar({required this.day, required this.most, required this.wide});
  final DayCount day;
  final int most;
  final bool wide;

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, box) {
      final width = math.min(box.maxWidth, wide ? 30.0 : 12.0);
      if (day.due == 0) {
        return Align(
          alignment: Alignment.bottomCenter,
          child: Container(
            width: width,
            height: 3,
            decoration: BoxDecoration(color: ReportColors.grid, borderRadius: BorderRadius.circular(2)),
          ),
        );
      }
      double part(int count) => box.maxHeight * count / most;
      return Align(
        alignment: Alignment.bottomCenter,
        child: ClipRRect(
          borderRadius: BorderRadius.vertical(top: Radius.circular(wide ? 8 : 3), bottom: const Radius.circular(2)),
          child: SizedBox(
            width: width,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (day.unconfirmed > 0)
                  Container(height: part(day.unconfirmed), color: ReportColors.unconfirmed),
                if (day.skipped > 0)
                  Container(height: part(day.skipped), color: ReportColors.skipped),
                if (day.taken > 0)
                  Container(height: part(day.taken), color: ReportColors.taken),
              ],
            ),
          ),
        ),
      );
    },
  );
}

class ChartLegend extends StatelessWidget {
  const ChartLegend(this.items, {super.key});
  final List<(Color, String)> items;

  @override
  Widget build(BuildContext context) => Wrap(
    spacing: 16,
    runSpacing: 6,
    children: [
      for (final (color, label) in items)
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              width: 10,
              height: 10,
              decoration: BoxDecoration(color: color, shape: BoxShape.circle),
            ),
            const SizedBox(width: 6),
            Flexible(
              child: Text(
                label,
                style: Theme.of(context).textTheme.bodySmall?.copyWith(color: AppTheme.muted),
              ),
            ),
          ],
        ),
    ],
  );
}

/// A line chart for one or two series measured at the same times: soft
/// fill under the first line, light grid, and the latest value labelled.
class TrendChart extends StatelessWidget {
  const TrendChart({
    super.key,
    required this.series,
    required this.colors,
    required this.semanticLabel,
    this.decimals = 0,
    this.labels,
  });
  final List<List<double>> series;
  final List<Color> colors;
  final String semanticLabel;
  final int decimals;

  /// Optional text under the first and last point, for example dates.
  final (String, String)? labels;

  @override
  Widget build(BuildContext context) {
    final style = Theme.of(context).textTheme.labelSmall ?? const TextStyle(fontSize: 11);
    return Semantics(
      container: true,
      label: semanticLabel,
      child: ExcludeSemantics(
        child: Column(
          children: [
            SizedBox(
              height: 160,
              width: double.infinity,
              child: CustomPaint(
                painter: _TrendPainter(series, colors, style.copyWith(color: ReportColors.axis), decimals),
              ),
            ),
            if (labels != null)
              Padding(
                padding: const EdgeInsets.only(left: 40, right: 8, top: 4),
                child: Row(
                  children: [
                    Text(labels!.$1, style: style.copyWith(color: ReportColors.axis)),
                    const Spacer(),
                    Text(labels!.$2, style: style.copyWith(color: ReportColors.axis)),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _TrendPainter extends CustomPainter {
  _TrendPainter(this.series, this.colors, this.labelStyle, this.decimals);
  final List<List<double>> series;
  final List<Color> colors;
  final TextStyle labelStyle;
  final int decimals;

  @override
  void paint(Canvas canvas, Size size) {
    final values = series.expand((s) => s).toList();
    if (values.isEmpty) return;
    var low = values.reduce(math.min), high = values.reduce(math.max);
    final pad = math.max((high - low) * 0.18, 5);
    low -= pad;
    high += pad;
    const left = 40.0, top = 14.0, bottom = 10.0, right = 8.0;
    final width = size.width - left - right, height = size.height - top - bottom;
    double y(double v) => top + height * (1 - (v - low) / (high - low));

    // Four light grid lines with their values.
    final grid = Paint()
      ..color = ReportColors.grid
      ..strokeWidth = 1;
    for (var i = 0; i < 4; i++) {
      final v = (low + pad) + (high - low - 2 * pad) * i / 3;
      canvas.drawLine(Offset(left, y(v)), Offset(size.width - right, y(v)), grid);
      final text = TextPainter(
        text: TextSpan(text: v.toStringAsFixed(decimals), style: labelStyle),
        textDirection: TextDirection.ltr,
        maxLines: 1,
      )..layout(maxWidth: left - 6);
      text.paint(canvas, Offset(0, y(v) - text.height / 2));
    }

    for (var s = 0; s < series.length; s++) {
      final points = series[s];
      if (points.isEmpty) continue;
      double x(int i) =>
          points.length == 1 ? left + width / 2 : left + width * i / (points.length - 1);
      final path = Path()..moveTo(x(0), y(points[0]));
      for (var i = 1; i < points.length; i++) {
        // A gentle curve between points.
        final mid = (x(i - 1) + x(i)) / 2;
        path.cubicTo(mid, y(points[i - 1]), mid, y(points[i]), x(i), y(points[i]));
      }
      if (s == 0 && points.length > 1) {
        final fill = Path.from(path)
          ..lineTo(x(points.length - 1), top + height)
          ..lineTo(x(0), top + height)
          ..close();
        canvas.drawPath(
          fill,
          Paint()
            ..shader = LinearGradient(
              begin: Alignment.topCenter,
              end: Alignment.bottomCenter,
              colors: [colors[s].withValues(alpha: 0.18), colors[s].withValues(alpha: 0.0)],
            ).createShader(Rect.fromLTWH(left, top, width, height)),
        );
      }
      canvas.drawPath(
        path,
        Paint()
          ..color = colors[s]
          ..strokeWidth = 2.5
          ..style = PaintingStyle.stroke
          ..strokeCap = StrokeCap.round,
      );
      final dot = Paint()..color = colors[s];
      final ring = Paint()..color = Colors.white;
      // Small dots when there are few points; the latest is always marked.
      for (var i = 0; i < points.length; i++) {
        final last = i == points.length - 1;
        if (!last && points.length > 14) continue;
        final centre = Offset(x(i), y(points[i]));
        canvas.drawCircle(centre, last ? 5.5 : 3.5, ring);
        canvas.drawCircle(centre, last ? 4 : 2.5, dot);
      }
      // The latest value, above the last point.
      final latest = TextPainter(
        text: TextSpan(
          text: points.last.toStringAsFixed(decimals),
          style: labelStyle.copyWith(color: colors[s], fontWeight: FontWeight.w700),
        ),
        textDirection: TextDirection.ltr,
        maxLines: 1,
      )..layout();
      final lx = math.min(x(points.length - 1) - latest.width / 2, size.width - latest.width);
      latest.paint(canvas, Offset(lx, y(points.last) - latest.height - 6));
    }
  }

  @override
  bool shouldRepaint(covariant _TrendPainter old) =>
      old.series != series || old.colors != colors || old.labelStyle != labelStyle;
}
