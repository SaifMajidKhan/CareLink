import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/api_client.dart';
import 'care_card.dart';

/// Today's adherence-risk estimate for one patient (experimental ML).
///
/// Loads `/patients/{id}/risk`. Shown to the patient on Reports and to an
/// approved caregiver on the patient's page. When the server cannot be
/// reached the card hides itself: it is extra information, not a record.
class RiskCard extends StatefulWidget {
  const RiskCard({
    super.key,
    required this.api,
    required this.patientId,
    this.patientName,
  });

  final ApiClient api;
  final String patientId;

  /// Set for caregivers, so the wording says whose estimate it is.
  final String? patientName;

  @override
  State<RiskCard> createState() => _RiskCardState();
}

class _RiskCardState extends State<RiskCard> {
  Map<String, dynamic>? _risk;
  bool _loading = true;

  static const _colors = {
    'low': (Color(0xFF0F766E), Color(0xFFE3F4F1), 'Low'),
    'moderate': (Color(0xFFB45309), Color(0xFFFFF4DF), 'Moderate'),
    'high': (Color(0xFFB42318), Color(0xFFFDECEA), 'High'),
  };

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final id = Uri.encodeComponent(widget.patientId);
      final result = await widget.api.call('GET', '/patients/$id/risk');
      if (mounted && result is Map<String, dynamic>) setState(() => _risk = result);
    } catch (_) {
      // Hidden when offline or unavailable.
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  String get _title => widget.patientName == null
      ? 'Chance of missing a dose today'
      : 'Chance ${widget.patientName} misses a dose today';

  Widget _header(TextTheme text) => Row(
    children: [
      const Icon(Icons.insights_rounded, color: AppTheme.tealDark, size: 22),
      const SizedBox(width: 8),
      Expanded(child: Text(_title, style: text.titleMedium)),
      Container(
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
        decoration: BoxDecoration(
          color: const Color(0xFFEEF2F6),
          borderRadius: BorderRadius.circular(10),
        ),
        child: Text('Experimental', style: text.labelSmall?.copyWith(color: AppTheme.muted)),
      ),
    ],
  );

  Widget _meter(double score, Color color) => LayoutBuilder(
    builder: (context, box) {
      final x = (score.clamp(0.0, 1.0)) * box.maxWidth;
      return SizedBox(
        height: 22,
        child: Stack(
          clipBehavior: Clip.none,
          children: [
            Positioned(
              left: 0,
              right: 0,
              top: 8,
              child: Row(
                children: [
                  Expanded(flex: 30, child: Container(height: 6, color: const Color(0xFFB8E0D9))),
                  Expanded(flex: 20, child: Container(height: 6, color: const Color(0xFFF7D9A0))),
                  Expanded(flex: 50, child: Container(height: 6, color: const Color(0xFFF4B8B0))),
                ],
              ),
            ),
            Positioned(
              left: (x - 9).clamp(0.0, box.maxWidth - 18),
              top: 2,
              child: Container(
                width: 18,
                height: 18,
                decoration: BoxDecoration(
                  color: Colors.white,
                  shape: BoxShape.circle,
                  border: Border.all(color: color, width: 4),
                ),
              ),
            ),
          ],
        ),
      );
    },
  );

  Widget _bullets(String heading, List<String> items, TextTheme text, IconData icon, Color color) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      const SizedBox(height: 12),
      Text(heading, style: text.labelLarge),
      const SizedBox(height: 4),
      for (final item in items)
        Padding(
          padding: const EdgeInsets.only(top: 4),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Padding(padding: const EdgeInsets.only(top: 2), child: Icon(icon, size: 16, color: color)),
              const SizedBox(width: 8),
              Expanded(child: Text(item, style: text.bodyMedium)),
            ],
          ),
        ),
    ],
  );

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final risk = _risk;
    if (_loading) {
      return const CareCard(
        key: ValueKey('risk-card-loading'),
        padding: EdgeInsets.all(16),
        child: LinearProgressIndicator(),
      );
    }
    if (risk == null) return const SizedBox.shrink();

    if (risk['status'] != 'ok') {
      final needed = risk['days_needed'];
      return CareCard(
        key: const ValueKey('risk-card'),
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            _header(text),
            const SizedBox(height: 10),
            Text(
              needed is int
                  ? 'Not enough history yet. The estimate appears after $needed more day${needed == 1 ? '' : 's'} of recorded doses.'
                  : 'Not enough history yet.',
              style: text.bodyMedium,
            ),
          ],
        ),
      );
    }

    final (color, tint, label) = _colors['${risk['level']}'] ?? _colors['low']!;
    final score = (risk['score'] as num).toDouble();
    final factors = [for (final f in (risk['factors'] as List? ?? const [])) '${(f as Map)['text']}'];
    final tips = [for (final t in (risk['suggestions'] as List? ?? const [])) '$t'];
    final model = (risk['model'] as Map?) ?? const {};
    final validation = (model['validation'] as Map?) ?? const {};
    return CareCard(
      key: const ValueKey('risk-card'),
      padding: const EdgeInsets.fromLTRB(16, 14, 16, 6),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _header(text),
          const SizedBox(height: 12),
          Row(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                decoration: BoxDecoration(color: tint, borderRadius: BorderRadius.circular(12)),
                child: Text(
                  label,
                  key: const ValueKey('risk-level'),
                  style: text.titleLarge?.copyWith(color: color, fontWeight: FontWeight.w700),
                ),
              ),
              const SizedBox(width: 10),
              Padding(
                padding: const EdgeInsets.only(bottom: 4),
                child: Text('${risk['percent']}% estimated chance', style: text.bodyMedium),
              ),
            ],
          ),
          const SizedBox(height: 10),
          _meter(score, color),
          if (factors.isNotEmpty) _bullets('Why', factors, text, Icons.circle, color),
          if (tips.isNotEmpty)
            _bullets('What helps', tips, text, Icons.check_circle_outline_rounded, AppTheme.tealDark),
          Theme(
            data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
            child: ExpansionTile(
              key: const ValueKey('risk-how'),
              tilePadding: EdgeInsets.zero,
              childrenPadding: const EdgeInsets.only(bottom: 10),
              expandedCrossAxisAlignment: CrossAxisAlignment.start,
              title: Text('How this works', style: text.labelLarge),
              children: [
                Text(
                  'A machine-learning model (${model['algorithm'] ?? 'logistic regression'}) looks at the last '
                  '14 days of recorded doses: how many were taken, skipped or not recorded. It was trained on '
                  'simulated patient histories, because real data is not available yet.',
                  style: text.bodySmall,
                ),
                const SizedBox(height: 6),
                Text(
                  'Tested on separate simulated patients: ROC AUC ${validation['roc_auc'] ?? '-'}, '
                  'precision ${validation['precision'] ?? '-'}, recall ${validation['recall'] ?? '-'}. '
                  'Model ${model['version'] ?? ''}.',
                  style: text.bodySmall,
                ),
                const SizedBox(height: 6),
                Text('${risk['disclaimer'] ?? ''}', style: text.bodySmall?.copyWith(fontWeight: FontWeight.w600)),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// One line for the Today screen: "Chance of missing a dose today: Low".
/// Hidden when the estimate cannot be loaded.
class RiskLine extends StatefulWidget {
  const RiskLine({super.key, required this.api, required this.patientId, this.onTap});
  final ApiClient api;
  final String patientId;
  final VoidCallback? onTap;

  @override
  State<RiskLine> createState() => _RiskLineState();
}

class _RiskLineState extends State<RiskLine> {
  Map<String, dynamic>? _risk;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    try {
      final id = Uri.encodeComponent(widget.patientId);
      final result = await widget.api.call('GET', '/patients/$id/risk');
      if (mounted && result is Map<String, dynamic>) setState(() => _risk = result);
    } catch (_) {
      // Extra information only.
    }
  }

  @override
  Widget build(BuildContext context) {
    final risk = _risk;
    if (risk == null) return const SizedBox.shrink();
    final text = Theme.of(context).textTheme;
    final ok = risk['status'] == 'ok';
    final (color, _, label) = _RiskCardState._colors['${risk['level']}'] ?? _RiskCardState._colors['low']!;
    return Material(
      color: const Color(0xFFF3F7F6),
      borderRadius: BorderRadius.circular(12),
      child: InkWell(
        key: const ValueKey('risk-line'),
        borderRadius: BorderRadius.circular(12),
        onTap: widget.onTap,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
          child: Row(
            children: [
              const Icon(Icons.insights_rounded, size: 18, color: AppTheme.tealDark),
              const SizedBox(width: 10),
              Expanded(
                child: ok
                    ? Text.rich(
                        TextSpan(
                          text: 'Chance of missing a dose today: ',
                          children: [
                            TextSpan(text: label, style: TextStyle(color: color, fontWeight: FontWeight.w700)),
                          ],
                        ),
                        style: text.bodySmall,
                      )
                    : Text('Your risk estimate starts after 7 days of records.', style: text.bodySmall),
              ),
              Text('Experimental', style: text.labelSmall?.copyWith(color: AppTheme.muted)),
            ],
          ),
        ),
      ),
    );
  }
}
