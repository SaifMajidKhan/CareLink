import 'dart:math' as math;

import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/health_source.dart';
import '../models/care_report.dart';
import '../models/health_guide.dart';
import '../models/health_summary.dart';
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import '../widgets/health_setup_guide.dart';
import 'privacy_policy_screen.dart';
import '../widgets/report_charts.dart';

enum _State { loading, unavailable, needsUpdate, notConnected, connected, failed }

/// Steps, heart rate, blood pressure and glucose from the phone's health apps
/// (Samsung Health, Mi Fitness, watches) through Health Connect.
///
/// Read-only. The data is shown on this phone and is not uploaded.
class ActivityScreen extends StatefulWidget {
  const ActivityScreen({super.key, required this.source, this.today});
  final HealthSource source;
  final DateTime? today;

  @override
  State<ActivityScreen> createState() => _ActivityScreenState();
}

class _ActivityScreenState extends State<ActivityScreen> with WidgetsBindingObserver {
  _State _state = _State.loading;
  HealthSummary? _summary;
  bool _busy = false;
  String? _stepsProblem;

  /// The day whose steps are shown in the big number (null = today).
  int? _selectedDay;
  HealthGuide _guide = otherGuide;

  DateTime get _now => widget.today ?? DateTime.now();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _load();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    // Coming back from installing Health Connect or changing permissions.
    if (state == AppLifecycleState.resumed && _state != _State.connected) _load();
  }

  Future<void> _load() async {
    if (_busy) return;
    setState(() => _busy = true);
    try {
      _guide = guideFor(await widget.source.deviceMaker());
      final availability = await widget.source.availability();
      if (availability != HealthAvailability.available) {
        _set(availability == HealthAvailability.needsUpdate ? _State.needsUpdate : _State.unavailable);
        return;
      }
      if (!await widget.source.isConnected()) {
        _set(_State.notConnected);
        return;
      }
      final now = _now;
      final today = DateTime(now.year, now.month, now.day);
      final days = [for (var i = 6; i >= 0; i--) DateTime(today.year, today.month, today.day - i)];
      var counts = List.filled(days.length, 0);
      _stepsProblem = null;
      try {
        counts = await Future.wait([
          for (final day in days)
            // Whole days: Samsung Health saves one record per day
            // (00:00–23:59); asking only until "now" would scale it down.
            widget.source.steps(day, DateTime(day.year, day.month, day.day + 1)),
        ]);
      } catch (error) {
        _stepsProblem = _explain(error);
      }
      final samples = await widget.source.samples(days.first, now);
      _selectedDay = null;
      _summary = HealthSummary(
        steps: [for (var i = 0; i < days.length; i++) DailySteps(days[i], counts[i])],
        samples: samples,
      );
      _set(_State.connected);
    } catch (_) {
      _set(_State.failed);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// A short reason a patient (or a developer during testing) can act on.
  String _explain(Object error) {
    final text = '$error';
    if (text.contains('SecurityException') || text.toLowerCase().contains('permission')) {
      return 'CareLink is not allowed to read steps. Tap “Choose what to share” and turn on Steps.';
    }
    final short = text.length > 160 ? '${text.substring(0, 160)}…' : text;
    return 'Steps could not be read from Health Connect ($short).';
  }

  void _set(_State state) {
    if (mounted) setState(() => _state = state);
  }

  Future<void> _connect() async {
    try {
      final allowed = await widget.source.connect();
      if (!mounted) return;
      if (!allowed) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Nothing was allowed. You can connect again at any time.'),
          ),
        );
      }
    } catch (_) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Health Connect could not be opened. Please try again.')),
        );
      }
    }
    await _load();
  }

  Future<void> _install() async {
    try {
      await widget.source.install();
    } catch (_) {
      // The lifecycle listener reloads when the patient returns.
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('Activity & vitals'),
      actions: [
        if (_state == _State.connected)
          IconButton(
            tooltip: 'Refresh',
            onPressed: _busy ? null : _load,
            icon: const Icon(Icons.refresh_rounded),
          ),
      ],
    ),
    body: ListView(
      padding: const EdgeInsets.fromLTRB(16, 10, 16, 32),
      children: [
        if (_busy) ...[const LinearProgressIndicator(), const SizedBox(height: 12)],
        ...switch (_state) {
          _State.loading => const <Widget>[],
          _State.unavailable => [
            const _Intro(),
            const SizedBox(height: 12),
            const CareNotice(
              'Health Connect is not available on this phone. It needs Android 9 or newer. You can still add readings yourself in Profile → Health readings.',
              warning: true,
            ),
          ],
          _State.needsUpdate => [
            const _Intro(),
            const SizedBox(height: 16),
            FilledButton.icon(
              onPressed: _install,
              icon: const Icon(Icons.download_rounded),
              label: const Text('Install Health Connect'),
            ),
          ],
          _State.notConnected => [
            const _Intro(),
            const SizedBox(height: 16),
            FilledButton.icon(
              key: const ValueKey('connect-health'),
              onPressed: _busy ? null : _connect,
              icon: const Icon(Icons.link_rounded),
              label: const Text('Connect Health Connect'),
            ),
            const SizedBox(height: 16),
            HealthSetupGuide(initial: _guide),
          ],
          _State.failed => [
            const CareNotice(
              'Your health data could not be read. Please try again.',
              error: true,
            ),
            const SizedBox(height: 12),
            OutlinedButton(onPressed: _load, child: const Text('Try again')),
          ],
          _State.connected => _connected(context, _summary!),
        },
      ],
    ),
  );

  List<Widget> _connected(BuildContext context, HealthSummary summary) {
    final text = Theme.of(context).textTheme;
    final selected = _selectedDay ?? (summary.steps.length - 1).clamp(0, 6);
    return [
      if (summary.sources.isNotEmpty)
        Padding(
          padding: const EdgeInsets.only(bottom: 10),
          child: Text(
            'From ${summary.sources.join(', ')} · last 7 days',
            style: text.bodySmall,
          ),
        ),
      if (_stepsProblem != null) ...[
        CareNotice(_stepsProblem!, warning: true),
        const SizedBox(height: 10),
      ] else if (summary.isEmpty) ...[
        const CareNotice(
          'Connected. Your health app is not sharing yet; follow these steps once.',
        ),
        const SizedBox(height: 10),
        HealthSetupGuide(initial: _guide),
        const SizedBox(height: 12),
      ],
      CareCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                const Icon(Icons.directions_walk_rounded, color: AppTheme.teal),
                const SizedBox(width: 8),
                Text('Steps', style: text.titleMedium),
              ],
            ),
            const SizedBox(height: 8),
            Text(
              formatCount(summary.steps.isEmpty ? 0 : summary.steps[selected].steps),
              key: const ValueKey('steps-today'),
              style: text.displaySmall?.copyWith(
                color: AppTheme.tealDark,
                fontWeight: FontWeight.w700,
              ),
            ),
            Text(
              summary.steps.isEmpty || selected == summary.steps.length - 1
                  ? 'today'
                  : CareFormat.longDate(summary.steps[selected].date),
              style: text.bodyMedium,
            ),
            const SizedBox(height: 14),
            _StepsChart(
              days: summary.steps,
              selected: selected,
              onSelect: (index) => setState(() => _selectedDay = index),
            ),
            Text('Tap a day to see its steps.', style: text.bodySmall),
            const SizedBox(height: 10),
            Text(
              summary.averageSteps == null
                  ? 'No steps recorded this week.'
                  : 'Average ${formatCount(summary.averageSteps!)} a day · ${formatCount(summary.totalSteps)} this week',
              style: text.bodySmall,
            ),
          ],
        ),
      ),
      if (summary.heartRate.isNotEmpty) ...[
        const SizedBox(height: 12),
        _HeartRateCard(summary: summary),
      ],
      if (summary.pressure.isNotEmpty) ...[
        const SizedBox(height: 12),
        _VitalCard(
          title: 'Blood pressure',
          value:
              '${formatReading(summary.pressure.last.systolic)}/${formatReading(summary.pressure.last.diastolic)} mmHg',
          detail:
              'Latest, ${CareFormat.stamp(summary.pressure.last.at.toIso8601String())} · ${summary.pressure.length} this week',
          chart: summary.pressure.length > 1
              ? TrendChart(
                  series: [
                    [for (final p in summary.pressure) p.systolic],
                    [for (final p in summary.pressure) p.diastolic],
                  ],
                  colors: const [ReportColors.systolic, ReportColors.diastolic],
                  semanticLabel: 'Blood pressure readings from your health app this week',
                )
              : null,
        ),
      ],
      if (summary.glucose.isNotEmpty) ...[
        const SizedBox(height: 12),
        _VitalCard(
          title: 'Blood glucose',
          value: '${formatReading(summary.glucose.last.value)} mg/dL',
          detail:
              'Latest, ${CareFormat.stamp(summary.glucose.last.at.toIso8601String())} · ${summary.glucose.length} this week',
          chart: summary.glucose.length > 1
              ? TrendChart(
                  series: [
                    [for (final g in summary.glucose) g.value],
                  ],
                  colors: const [ReportColors.taken],
                  semanticLabel: 'Blood glucose readings from your health app this week',
                )
              : null,
        ),
      ],
      const SizedBox(height: 12),
      OutlinedButton.icon(
        key: const ValueKey('health-permissions'),
        onPressed: _busy ? null : _connect,
        icon: const Icon(Icons.tune_rounded),
        label: const Text('Choose what to share'),
      ),
      const SizedBox(height: 12),
      const _PolicyLink(),
      const CareNotice(
        'Read from your phone’s health apps with your permission. It stays on this phone and is not shared with your care team. Watch readings can differ from a blood-pressure cuff; this is not a diagnosis.',
      ),
    ];
  }
}

class _Intro extends StatelessWidget {
  const _Intro();

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return CareCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('See your activity next to your medicines', style: text.titleMedium),
          const SizedBox(height: 8),
          Text(
            'CareLink can read steps, heart rate, blood pressure and blood glucose that Samsung Health, Mi Fitness or your watch already save in Health Connect.',
            style: text.bodyMedium,
          ),
          const SizedBox(height: 12),
          for (final line in const [
            'Read only: CareLink never changes your health app',
            'Used only to show you your own activity and vitals here',
            'Stays on this phone: not uploaded, not shared with caregivers',
            'Never sold or used for advertising',
            'You choose what to share, and can stop at any time in Health Connect',
          ])
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.check_circle_outline_rounded, size: 20, color: AppTheme.teal),
                  const SizedBox(width: 8),
                  Expanded(child: Text(line, style: text.bodyMedium)),
                ],
              ),
            ),
          const _PolicyLink(),
        ],
      ),
    );
  }
}

class _PolicyLink extends StatelessWidget {
  const _PolicyLink();

  @override
  Widget build(BuildContext context) => Align(
    alignment: Alignment.centerLeft,
    child: TextButton.icon(
      key: const ValueKey('health-privacy-policy'),
      onPressed: () => Navigator.push(
        context,
        MaterialPageRoute(builder: (_) => const PrivacyPolicyScreen()),
      ),
      icon: const Icon(Icons.privacy_tip_outlined),
      label: const Text('Privacy policy'),
    ),
  );
}

class _StepsChart extends StatelessWidget {
  const _StepsChart({required this.days, required this.selected, required this.onSelect});
  final List<DailySteps> days;
  final int selected;
  final ValueChanged<int> onSelect;

  @override
  Widget build(BuildContext context) {
    final most = days.fold<int>(0, (m, d) => math.max(m, d.steps));
    final style = Theme.of(context).textTheme.bodySmall;
    return SizedBox(
      height: 130,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final (index, day) in days.indexed)
            Expanded(
              child: Semantics(
                button: true,
                selected: index == selected,
                label: '${CareFormat.weekday(day.date)}: ${day.steps} steps',
                excludeSemantics: true,
                child: InkWell(
                  key: ValueKey('steps-day-$index'),
                  borderRadius: BorderRadius.circular(8),
                  onTap: () => onSelect(index),
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 5),
                    child: Column(
                      children: [
                        Expanded(
                          child: LayoutBuilder(
                            builder: (context, box) => Align(
                              alignment: Alignment.bottomCenter,
                              child: Container(
                                height: most == 0 || day.steps == 0
                                    ? 2
                                    : math.max(4.0, box.maxHeight * day.steps / most),
                                decoration: BoxDecoration(
                                  color: day.steps == 0
                                      ? AppTheme.border
                                      : index == selected
                                      ? ReportColors.taken
                                      : const Color(0xFF99D5CF),
                                  borderRadius: BorderRadius.circular(4),
                                ),
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(height: 6),
                        SizedBox(
                          height: 18,
                          child: FittedBox(
                            fit: BoxFit.scaleDown,
                            child: Text(
                              CareFormat.weekday(day.date),
                              style: index == selected
                                  ? style?.copyWith(fontWeight: FontWeight.w700, color: AppTheme.tealDark)
                                  : style,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _HeartRateCard extends StatelessWidget {
  const _HeartRateCard({required this.summary});
  final HealthSummary summary;

  @override
  Widget build(BuildContext context) {
    final latest = summary.heartRate.last;
    return _VitalCard(
      title: 'Heart rate',
      value: '${formatReading(latest.value)} bpm',
      detail:
          'Latest, ${CareFormat.stamp(latest.at.toIso8601String())} · average ${formatReading(summary.averageHeartRate!)} bpm '
          '(${formatReading(summary.lowestHeartRate!)}–${formatReading(summary.highestHeartRate!)})',
      chart: summary.heartRate.length > 1
          ? TrendChart(
              series: [
                // Long watch histories are thinned to keep the chart readable.
                [
                  for (var i = 0; i < summary.heartRate.length; i += math.max(1, summary.heartRate.length ~/ 60))
                    summary.heartRate[i].value,
                ],
              ],
              colors: const [ReportColors.diastolic],
              semanticLabel: 'Heart rate this week, average ${formatReading(summary.averageHeartRate!)} beats per minute',
            )
          : null,
    );
  }
}

class _VitalCard extends StatelessWidget {
  const _VitalCard({
    required this.title,
    required this.value,
    required this.detail,
    this.chart,
  });
  final String title, value, detail;
  final Widget? chart;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return CareCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: text.titleMedium),
          const SizedBox(height: 8),
          Text(value, style: text.headlineSmall),
          Text(detail, style: text.bodySmall),
          if (chart != null) ...[const SizedBox(height: 14), chart!],
        ],
      ),
    );
  }
}
