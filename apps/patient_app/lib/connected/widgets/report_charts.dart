import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../models/care_report.dart';
import '../utils/care_format.dart';

/// Chart colours. Statuses are also named in words (legend and screen-reader
/// labels), so colour is never the only signal.
class ReportColors {
  static const taken = AppTheme.teal;
  static const skipped = Color(0xFFF59E0B);
  static const unconfirmed = Color(0xFFCBD5E1);
  static const systolic = AppTheme.teal;
  static const diastolic = Color(0xFF6366F1);
}

/// One stacked bar per day: taken (bottom), skipped, not confirmed (top).
class DailyDoseChart extends StatelessWidget {
  const DailyDoseChart({super.key, required this.days});
  final List<DayCount> days;

  @override
  Widget build(BuildContext context) {
    final most = days.fold<int>(0, (m, d) => math.max(m, d.due));
    final weekly = days.length <= 7;
    final style = Theme.of(context).textTheme.bodySmall;
    return Semantics(
      container: true,
      label: [
        for (final day in days)
          if (day.due > 0)
            '${CareFormat.date(day.date)}: ${day.taken} taken, ${day.skipped} skipped, ${day.unconfirmed} not confirmed',
      ].join('. '),
      child: ExcludeSemantics(
        child: SizedBox(
          height: 150,
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              for (var i = 0; i < days.length; i++)
                Expanded(
                  child: Padding(
                    padding: EdgeInsets.symmetric(horizontal: weekly ? 5 : 1),
                    child: Column(
                      children: [
                        Expanded(child: _Bar(day: days[i], most: most)),
                        const SizedBox(height: 6),
                        SizedBox(
                          height: 18,
                          child: FittedBox(
                            fit: BoxFit.scaleDown,
                            child: Text(
                              weekly
                                  ? CareFormat.weekday(days[i].date)
                                  : (i % 5 == 0 || i == days.length - 1)
                                  ? '${days[i].date.day}'
                                  : '',
                              style: style,
                            ),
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
    );
  }
}

class _Bar extends StatelessWidget {
  const _Bar({required this.day, required this.most});
  final DayCount day;
  final int most;

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, box) {
      if (most == 0 || day.due == 0) {
        return Align(
          alignment: Alignment.bottomCenter,
          child: Container(height: 2, color: AppTheme.border),
        );
      }
      double part(int count) => box.maxHeight * count / most;
      final radius = BorderRadius.circular(4);
      return Column(
        mainAxisAlignment: MainAxisAlignment.end,
        children: [
          ClipRRect(
            borderRadius: radius,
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
        ],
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
              width: 12,
              height: 12,
              decoration: BoxDecoration(
                color: color,
                borderRadius: BorderRadius.circular(3),
              ),
            ),
            const SizedBox(width: 6),
            Flexible(
              child: Text(label, style: Theme.of(context).textTheme.bodySmall),
            ),
          ],
        ),
    ],
  );
}

/// A simple line chart for one or two series measured at the same times.
class TrendChart extends StatelessWidget {
  const TrendChart({
    super.key,
    required this.series,
    required this.colors,
    required this.semanticLabel,
    this.decimals = 0,
  });
  final List<List<double>> series;
  final List<Color> colors;
  final String semanticLabel;
  final int decimals;

  @override
  Widget build(BuildContext context) => Semantics(
    container: true,
    label: semanticLabel,
    child: ExcludeSemantics(
      child: SizedBox(
        height: 150,
        width: double.infinity,
        child: CustomPaint(
          painter: _TrendPainter(
            series,
            colors,
            Theme.of(context).textTheme.bodySmall ??
                const TextStyle(fontSize: 12),
            decimals,
          ),
        ),
      ),
    ),
  );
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
    final pad = math.max((high - low) * 0.15, 5);
    low -= pad;
    high += pad;
    const left = 40.0, top = 8.0, bottom = 8.0;
    final width = size.width - left - 8, height = size.height - top - bottom;
    double y(double v) => top + height * (1 - (v - low) / (high - low));

    final grid = Paint()
      ..color = AppTheme.border
      ..strokeWidth = 1;
    for (final v in [high - pad, (high + low) / 2, low + pad]) {
      canvas.drawLine(Offset(left, y(v)), Offset(size.width - 8, y(v)), grid);
      final text = TextPainter(
        text: TextSpan(text: v.toStringAsFixed(decimals), style: labelStyle),
        textDirection: TextDirection.ltr,
        maxLines: 1,
      )..layout(maxWidth: left - 4);
      text.paint(canvas, Offset(0, y(v) - text.height / 2));
    }

    for (var s = 0; s < series.length; s++) {
      final points = series[s];
      if (points.isEmpty) continue;
      double x(int i) =>
          points.length == 1 ? left + width / 2 : left + width * i / (points.length - 1);
      final line = Paint()
        ..color = colors[s]
        ..strokeWidth = 2.5
        ..style = PaintingStyle.stroke
        ..strokeCap = StrokeCap.round;
      final path = Path()..moveTo(x(0), y(points[0]));
      for (var i = 1; i < points.length; i++) {
        path.lineTo(x(i), y(points[i]));
      }
      canvas.drawPath(path, line);
      final dot = Paint()..color = colors[s];
      for (var i = 0; i < points.length; i++) {
        canvas.drawCircle(Offset(x(i), y(points[i])), 3.5, dot);
      }
    }
  }

  @override
  bool shouldRepaint(covariant _TrendPainter old) =>
      old.series != series || old.colors != colors || old.labelStyle != labelStyle;
}
