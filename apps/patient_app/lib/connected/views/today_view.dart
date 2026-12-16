import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../models/day_summary.dart';
import '../utils/care_format.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import '../widgets/health_colors.dart';
import '../widgets/profile_photo.dart';
import '../widgets/skeleton.dart';

/// The patient's home screen, in order of importance:
/// next dose, scan, shortcuts, anything that needs attention, today's doses,
/// health at a glance, this week, and the care team.
class TodayView extends StatelessWidget {
  const TodayView({
    super.key,
    required this.name,
    required this.doses,
    required this.onDoseDetails,
    required this.onAdd,
    required this.onTake,
    required this.onSkip,
    this.allDoses = const [],
    this.onScan,
    this.onHistory,
    this.onSnooze,
    this.onRecord,
    this.onConflict,
    this.onProfile,
    this.onBloodPressure,
    this.onSugar,
    this.onSteps,
    this.onHealth,
    this.onReports,
    this.onCare,
    this.onIdentity,
    this.readings = const [],
    this.steps,
    this.caregivers = const [],
    this.requests = const [],
    this.riskLine,
    this.updated,
    this.pending = 0,
    this.busy = false,
    this.unavailable = false,
    this.onRetry,
    this.now,
    this.photo,
  });

  final String name;

  /// The patient's own profile photo, if they added one.
  final PhotoRef? photo;

  /// Names of caregivers waiting for approval; tapping opens the care team.
  final List<String> requests;

  /// Today's doses, and every downloaded dose (for "needs attention" and this week).
  final List<Map<String, dynamic>> doses, allDoses;
  final ValueChanged<Map<String, dynamic>> onDoseDetails, onTake, onSkip;
  final ValueChanged<Map<String, dynamic>>? onSnooze, onRecord, onConflict;
  final VoidCallback onAdd;
  final VoidCallback? onScan,
      onHistory,
      onProfile,
      onBloodPressure,
      onSugar,
      onSteps,
      onHealth,
      onReports,
      onCare,
      onIdentity,
      onRetry;

  /// Latest readings (newest first), today's steps, and approved caregivers' names.
  final List<Map<String, dynamic>> readings;
  final int? steps;
  final List<String> caregivers;

  /// The experimental risk estimate line, shown under This week.
  final Widget? riskLine;
  final String? updated;
  final int pending;
  final bool busy, unavailable;
  final DateTime? now;

  DateTime get _now => now ?? DateTime.now();

  static bool _done(Map<String, dynamic> dose) =>
      dose['report'] != null || dose['pending'] == true;

  /// The dose to show first: one saved offline, then the earliest unrecorded
  /// past dose, then the next upcoming one.
  Map<String, dynamic>? _focus() {
    Map<String, dynamic>? upcoming;
    for (final dose in doses) {
      if (_done(dose)) continue;
      final at = DateTime.tryParse('${dose['scheduled_at']}')?.toLocal();
      if (at == null) continue;
      if (!at.isAfter(_now)) return dose;
      upcoming ??= dose;
    }
    return upcoming;
  }

  String _greeting() {
    final hour = _now.hour;
    final part = hour < 12
        ? 'Good morning'
        : hour < 17
        ? 'Good afternoon'
        : 'Good evening';
    final first = name.trim().isEmpty ? '' : CareFormat.firstName(name);
    return first.isEmpty ? part : '$part, $first';
  }

  /// Unrecorded doses from yesterday and upload problems.
  List<_Attention> _attention() {
    final today = DateUtils.dateOnly(_now);
    final items = <_Attention>[];
    for (final dose in allDoses) {
      final at = DateTime.tryParse('${dose['scheduled_at']}')?.toLocal();
      if (at == null) continue;
      if (dose['upload_error'] != null) {
        items.add(_Attention(dose, '${dose['name']}: upload problem', 'Tap Review to fix it', 'Review', true));
      } else if (!_done(dose) &&
          at.isBefore(today) &&
          !at.isBefore(today.subtract(const Duration(days: 1)))) {
        items.add(_Attention(dose, '${dose['name']} not recorded', 'Yesterday, ${CareFormat.time(at)}', 'Record', false));
      }
    }
    return items;
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final summary = DaySummary(doses);
    final loading = busy && updated == null;
    final focus = _focus();
    final attention = _attention();
    final header = Row(
      children: [
        ProfilePicture(onTap: onProfile, photo: photo),
        const SizedBox(width: 12),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Semantics(
                header: true,
                child: Text(
                  _greeting(),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: text.headlineSmall?.copyWith(fontWeight: FontWeight.w700),
                ),
              ),
              Text(CareFormat.longDate(_now), style: text.bodyMedium?.copyWith(color: AppTheme.muted)),
            ],
          ),
        ),
      ],
    );
    if (loading) {
      // First open: grey shapes where everything will appear, then the real page.
      return ListView(
        key: const PageStorageKey('patient-today'),
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 20),
        children: [header, const SizedBox(height: 14), const TodaySkeleton()],
      );
    }
    return ListView(
      key: const PageStorageKey('patient-today'),
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(16, 8, 16, 20),
      children: [
        header,
        const SizedBox(height: 14),
        if (requests.isNotEmpty) ...[
          Material(
            key: const ValueKey('care-request'),
            color: const Color(0xFFFFF4DF),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(18),
              side: const BorderSide(color: Color(0xFFF2C46B)),
            ),
            child: InkWell(
              borderRadius: BorderRadius.circular(18),
              onTap: onCare,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(14, 12, 10, 12),
                child: Row(
                  children: [
                    const Icon(Icons.person_add_alt_1_rounded, color: Color(0xFFB45309)),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            requests.length == 1
                                ? '${requests.first} wants to see your updates'
                                : '${requests.length} people want to see your updates',
                            style: text.titleSmall?.copyWith(fontWeight: FontWeight.w700),
                          ),
                          Text(
                            'Nothing is shared until you approve.',
                            style: text.bodySmall?.copyWith(color: const Color(0xFF7A3E06)),
                          ),
                        ],
                      ),
                    ),
                    Text('Review', style: text.labelLarge?.copyWith(color: const Color(0xFFB45309), fontWeight: FontWeight.w700)),
                    const Icon(Icons.chevron_right_rounded, color: Color(0xFFB45309)),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(height: 14),
        ],
        if (doses.isEmpty)
          _EmptyToday(
            loading: loading,
            unavailable: unavailable,
            onAdd: onAdd,
            onScan: onScan,
            onRetry: onRetry,
          )
        else
          _NextDoseCard(
            dose: focus,
            taken: summary.taken,
            skipped: summary.skipped,
            total: summary.total,
            now: _now,
            onOpen: onHistory,
            onTake: onTake,
            onSkip: onSkip,
            onSnooze: onSnooze,
            onDetails: onDoseDetails,
          ),
        if (doses.isNotEmpty && onScan != null) ...[
          const SizedBox(height: 12),
          _ScanButton(onTap: onScan!),
        ],
        const SizedBox(height: 14),
        _Shortcuts(
          onAdd: onAdd,
          onBloodPressure: onBloodPressure,
          onSugar: onSugar,
          onSteps: onSteps,
        ),
        if (attention.isNotEmpty) ...[
          const SizedBox(height: 14),
          _AttentionCard(
            items: attention,
            onAction: (item) => item.problem
                ? onConflict?.call(item.dose)
                : (onRecord ?? onDoseDetails)(item.dose),
          ),
        ],
        if (doses.isNotEmpty) ...[
          const SizedBox(height: 16),
          _SectionTitle(
            "Today's medicines",
            trailing: '${summary.taken} of ${summary.total} taken',
          ),
          const SizedBox(height: 8),
          _TodayList(
            doses: doses,
            now: _now,
            onTake: onTake,
            onDetails: onDoseDetails,
            onConflict: onConflict,
          ),
        ],
        const SizedBox(height: 16),
        _SectionTitle('Your health', action: onHealth == null ? null : ('See all', onHealth!)),
        const SizedBox(height: 8),
        _HealthCards(
          readings: readings,
          steps: steps,
          onBloodPressure: onBloodPressure,
          onSugar: onSugar,
          onSteps: onSteps,
        ),
        if (allDoses.isNotEmpty) ...[
          const SizedBox(height: 16),
          _SectionTitle('This week', action: onReports == null ? null : ('Full report', onReports!)),
          const SizedBox(height: 8),
          _WeekCard(doses: allDoses, now: _now, riskLine: riskLine),
        ],
        if (onCare != null) ...[
          const SizedBox(height: 16),
          const _SectionTitle('Your care team'),
          const SizedBox(height: 8),
          _CareTeamCard(caregivers: caregivers, onCare: onCare!, onIdentity: onIdentity),
        ],
        const SizedBox(height: 12),
        CareSyncLine(updated: updated, pending: pending, busy: busy),
      ],
    );
  }
}

/// The default profile picture: a plain person silhouette, like WhatsApp or
/// Gmail before a photo is added. Tapping it opens the profile.
class ProfilePicture extends StatelessWidget {
  const ProfilePicture({super.key, this.size = 48, this.onTap, this.photo});
  final double size;
  final VoidCallback? onTap;
  final PhotoRef? photo;

  @override
  Widget build(BuildContext context) {
    final placeholder = Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        color: const Color(0xFFE2E8F0),
        shape: BoxShape.circle,
        border: Border.all(color: const Color(0xFFCBD5E1), width: 2),
      ),
      child: Icon(Icons.person_rounded, color: const Color(0xFF64748B), size: size * 0.6),
    );
    final ref = photo;
    final picture = ref == null
        ? placeholder
        : PhotoAvatar(api: ref.api, userId: ref.userId, version: ref.version, size: size, fallback: placeholder);
    if (onTap == null) return ExcludeSemantics(child: picture);
    return Semantics(
      button: true,
      label: 'Open your profile',
      child: InkWell(customBorder: const CircleBorder(), onTap: onTap, child: picture),
    );
  }
}

class _SectionTitle extends StatelessWidget {
  const _SectionTitle(this.title, {this.trailing, this.action});
  final String title;
  final String? trailing;
  final (String, VoidCallback)? action;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Row(
      children: [
        Expanded(
          child: Semantics(
            header: true,
            child: Text(title, style: text.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
          ),
        ),
        if (trailing != null) Text(trailing!, style: text.bodySmall?.copyWith(color: AppTheme.muted)),
        if (action != null)
          TextButton(onPressed: action!.$2, child: Text(action!.$1)),
      ],
    );
  }
}

class _EmptyToday extends StatelessWidget {
  const _EmptyToday({
    required this.loading,
    required this.unavailable,
    required this.onAdd,
    this.onScan,
    this.onRetry,
  });
  final bool loading, unavailable;
  final VoidCallback onAdd;
  final VoidCallback? onScan, onRetry;

  @override
  Widget build(BuildContext context) => CareCard(
    padding: const EdgeInsets.all(16),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          loading
              ? 'Loading your medicines…'
              : unavailable
              ? 'Schedule unavailable'
              : 'No medicines scheduled today',
          style: Theme.of(context).textTheme.titleMedium,
        ),
        if (!loading) ...[
          const SizedBox(height: 12),
          if (!unavailable && onScan != null) ...[
            FilledButton.icon(
              onPressed: onScan,
              icon: const Icon(Icons.document_scanner_outlined),
              label: const Text('Scan a prescription'),
            ),
            const SizedBox(height: 8),
          ],
          OutlinedButton(
            onPressed: unavailable ? onRetry : onAdd,
            child: Text(unavailable ? 'Refresh updates' : 'Add your first medicine'),
          ),
        ],
      ],
    ),
  );
}

/// Big card for the dose that matters now, with one-tap "I took it".
class _NextDoseCard extends StatelessWidget {
  const _NextDoseCard({
    required this.dose,
    required this.taken,
    required this.total,
    required this.now,
    required this.onTake,
    required this.onSkip,
    required this.onDetails,
    this.skipped = 0,
    this.onSnooze,
    this.onOpen,
  });
  final Map<String, dynamic>? dose;
  final int taken, total, skipped;

  /// Opens the full day in History.
  final VoidCallback? onOpen;
  final DateTime now;
  final ValueChanged<Map<String, dynamic>> onTake, onSkip, onDetails;
  final ValueChanged<Map<String, dynamic>>? onSnooze;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    const light = Color(0xFFCCFBF1);
    final current = dose;
    final at = current == null ? null : DateTime.tryParse('${current['scheduled_at']}')?.toLocal();
    final due = at != null && !at.isAfter(now);
    final doneLine = skipped == 0
        ? 'Every dose is recorded. Well done.'
        : '$taken taken · $skipped skipped';
    return Material(
      key: const ValueKey('next-dose-card'),
      color: AppTheme.tealDark,
      borderRadius: BorderRadius.circular(22),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        key: const ValueKey('today-progress-open'),
        onTap: onOpen,
        child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              _ProgressRing(done: taken, skipped: skipped, total: total),
              const SizedBox(width: 14),
              Expanded(
                child: current == null
                    ? Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('Today', style: text.bodySmall?.copyWith(color: light)),
                          Text(
                            'All done for today',
                            style: text.titleLarge?.copyWith(color: Colors.white, fontWeight: FontWeight.w700),
                          ),
                          Text(doneLine, style: text.bodySmall?.copyWith(color: light)),
                        ],
                      )
                    : Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            '${due ? 'Due now' : 'Next'} · ${at == null ? '' : CareFormat.time(at)}',
                            style: text.bodySmall?.copyWith(color: light),
                          ),
                          Text(
                            '${current['name']}',
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: text.titleLarge?.copyWith(color: Colors.white, fontWeight: FontWeight.w700),
                          ),
                          if ('${current['instructions'] ?? ''}'.isNotEmpty)
                            Text(
                              '${current['instructions']}',
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                              style: text.bodySmall?.copyWith(color: light),
                            ),
                        ],
                      ),
              ),
            ],
          ),
          if (current != null) ...[
            const SizedBox(height: 14),
            Row(
              children: [
                Expanded(
                  child: FilledButton.icon(
                    key: const ValueKey('take-next'),
                    style: FilledButton.styleFrom(
                      backgroundColor: Colors.white,
                      foregroundColor: AppTheme.tealDark,
                      minimumSize: const Size.fromHeight(50),
                      textStyle: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                    ),
                    onPressed: () => onTake(current),
                    icon: const Icon(Icons.check_rounded),
                    label: const Text('I took it'),
                  ),
                ),
                if (onSnooze != null) ...[
                  const SizedBox(width: 8),
                  IconButton.outlined(
                    tooltip: 'Remind me in 10 minutes',
                    style: IconButton.styleFrom(
                      foregroundColor: Colors.white,
                      side: const BorderSide(color: Color(0xFF5FA8A1)),
                      minimumSize: const Size(50, 50),
                    ),
                    onPressed: () => onSnooze!(current),
                    icon: const Icon(Icons.snooze_rounded),
                  ),
                ],
                const SizedBox(width: 8),
                OutlinedButton(
                  key: const ValueKey('skip-next'),
                  style: OutlinedButton.styleFrom(
                    foregroundColor: Colors.white,
                    side: const BorderSide(color: Color(0xFF5FA8A1)),
                    minimumSize: const Size(64, 50),
                  ),
                  onPressed: () => onSkip(current),
                  child: const Text('Skip'),
                ),
              ],
            ),
          ],
          if (onOpen != null) ...[
            const SizedBox(height: 10),
            Row(
              children: [
                const Icon(Icons.history_rounded, size: 16, color: light),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    'See today in History',
                    style: text.labelLarge?.copyWith(color: light, fontWeight: FontWeight.w600),
                  ),
                ),
                const Icon(Icons.chevron_right_rounded, color: light),
              ],
            ),
          ],
        ],
      ),
        ),
      ),
    );
  }
}

class _ProgressRing extends StatelessWidget {
  const _ProgressRing({required this.done, required this.total, this.skipped = 0});
  final int done, total, skipped;

  @override
  Widget build(BuildContext context) => Semantics(
    label: '$done of $total taken today${skipped == 0 ? '' : ', $skipped skipped'}',
    child: SizedBox(
      width: 64,
      height: 64,
      child: Stack(
        alignment: Alignment.center,
        children: [
          // Skipped doses show as an amber part of the ring after the taken part.
          SizedBox.expand(
            child: CircularProgressIndicator(
              value: total == 0 ? 0 : (done + skipped) / total,
              strokeWidth: 7,
              strokeCap: StrokeCap.round,
              backgroundColor: const Color(0xFF2C7A74),
              color: const Color(0xFFFBBF24),
            ),
          ),
          SizedBox.expand(
            child: CircularProgressIndicator(
              value: total == 0 ? 0 : done / total,
              strokeWidth: 7,
              strokeCap: StrokeCap.round,
              backgroundColor: Colors.transparent,
              color: const Color(0xFF99F6E4),
            ),
          ),
          ExcludeSemantics(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: FittedBox(
                child: Text(
                  '$done/$total',
                  style: const TextStyle(color: Colors.white, fontSize: 16, fontWeight: FontWeight.w700),
                ),
              ),
            ),
          ),
        ],
      ),
    ),
  );
}

class _ScanButton extends StatelessWidget {
  const _ScanButton({required this.onTap});
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Material(
      color: Colors.white,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(18),
        side: const BorderSide(color: AppTheme.tealDark, width: 2),
      ),
      child: InkWell(
        key: const ValueKey('scan-prescription'),
        borderRadius: BorderRadius.circular(18),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 12, 10, 12),
          child: Row(
            children: [
              Container(
                width: 48,
                height: 48,
                decoration: BoxDecoration(color: AppTheme.tealDark, borderRadius: BorderRadius.circular(14)),
                child: const Icon(Icons.document_scanner_outlined, color: Colors.white, size: 26),
              ),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('Scan a prescription', style: text.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                    Text(
                      "Add medicines from a photo of the doctor's slip",
                      style: text.bodySmall?.copyWith(color: AppTheme.muted),
                    ),
                  ],
                ),
              ),
              const Icon(Icons.chevron_right_rounded, color: AppTheme.tealDark),
            ],
          ),
        ),
      ),
    );
  }
}

class _Shortcuts extends StatelessWidget {
  const _Shortcuts({required this.onAdd, this.onBloodPressure, this.onSugar, this.onSteps});
  final VoidCallback onAdd;
  final VoidCallback? onBloodPressure, onSugar, onSteps;

  @override
  Widget build(BuildContext context) => MediaQuery.withClampedTextScaling(
    maxScaleFactor: 1.4,
    child: Row(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      _Tile(icon: Icons.add_rounded, label: 'Add medicine', color: HealthColors.medicine, onTap: onAdd),
      _Tile(icon: Icons.monitor_heart_outlined, label: 'Blood pressure', color: HealthColors.pressure, onTap: onBloodPressure),
      _Tile(icon: Icons.water_drop_outlined, label: 'Sugar', color: HealthColors.sugar, onTap: onSugar),
      _Tile(icon: Icons.directions_walk_rounded, label: 'Steps', color: HealthColors.steps, onTap: onSteps),
    ],
  ),
  );
}

class _Tile extends StatelessWidget {
  const _Tile({required this.icon, required this.label, required this.color, this.onTap});
  final IconData icon;
  final String label;
  final HealthColor color;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => Expanded(
    child: Semantics(
      button: true,
      child: InkWell(
        borderRadius: BorderRadius.circular(16),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 4),
          child: Column(
            children: [
              Container(
                width: 56,
                height: 56,
                decoration: BoxDecoration(color: color.tint, borderRadius: BorderRadius.circular(18)),
                child: Icon(icon, color: color.main, size: 26),
              ),
              const SizedBox(height: 6),
              Text(
                label,
                textAlign: TextAlign.center,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.labelMedium?.copyWith(fontWeight: FontWeight.w600),
              ),
            ],
          ),
        ),
      ),
    ),
  );
}

class _Attention {
  const _Attention(this.dose, this.title, this.subtitle, this.action, this.problem);
  final Map<String, dynamic> dose;
  final String title, subtitle, action;
  final bool problem;
}

class _AttentionCard extends StatelessWidget {
  const _AttentionCard({required this.items, required this.onAction});
  final List<_Attention> items;
  final ValueChanged<_Attention> onAction;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return CareCard(
      key: const ValueKey('needs-attention'),
      padding: EdgeInsets.zero,
      color: Colors.white,
      borderColor: const Color(0xFFF2D9A8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Container(
            padding: const EdgeInsets.fromLTRB(14, 10, 14, 10),
            decoration: const BoxDecoration(
              color: Color(0xFFFFF7E6),
              borderRadius: BorderRadius.vertical(top: Radius.circular(17)),
            ),
            child: Row(
              children: [
                const Icon(Icons.error_outline_rounded, color: Color(0xFFB45309), size: 20),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    'Needs your attention (${items.length})',
                    style: text.titleSmall?.copyWith(color: const Color(0xFF7A3E06), fontWeight: FontWeight.w700),
                  ),
                ),
              ],
            ),
          ),
          for (final item in items)
            Container(
              padding: const EdgeInsets.fromLTRB(14, 8, 10, 8),
              decoration: const BoxDecoration(border: Border(top: BorderSide(color: Color(0xFFF3EEE3)))),
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(item.title, style: text.bodyMedium?.copyWith(fontWeight: FontWeight.w600)),
                        Text(item.subtitle, style: text.bodySmall?.copyWith(color: AppTheme.muted)),
                      ],
                    ),
                  ),
                  OutlinedButton(onPressed: () => onAction(item), child: Text(item.action)),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

/// Today's doses grouped Morning / Afternoon / Evening / Night, each with a
/// tick to record it in one tap.
class _TodayList extends StatelessWidget {
  const _TodayList({
    required this.doses,
    required this.now,
    required this.onTake,
    required this.onDetails,
    this.onConflict,
  });
  final List<Map<String, dynamic>> doses;
  final DateTime now;
  final ValueChanged<Map<String, dynamic>> onTake, onDetails;
  final ValueChanged<Map<String, dynamic>>? onConflict;

  static String part(DateTime at) => at.hour < 12
      ? 'MORNING'
      : at.hour < 17
      ? 'AFTERNOON'
      : at.hour < 21
      ? 'EVENING'
      : 'NIGHT';

  @override
  Widget build(BuildContext context) {
    final rows = <Widget>[];
    String? last;
    for (final dose in doses) {
      final at = DateTime.tryParse('${dose['scheduled_at']}')?.toLocal() ?? now;
      final section = part(at);
      if (section != last) {
        rows.add(_PartHeader(section));
        last = section;
      }
      rows.add(_DoseRow(dose: dose, at: at, now: now, onTake: onTake, onDetails: onDetails, onConflict: onConflict));
    }
    return CareCard(
      key: const ValueKey('today-dose-list'),
      padding: const EdgeInsets.only(bottom: 4),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: rows),
    );
  }
}

class _PartHeader extends StatelessWidget {
  const _PartHeader(this.label);
  final String label;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(14, 12, 14, 2),
    child: Row(
      children: [
        Text(
          label,
          style: Theme.of(context).textTheme.labelSmall?.copyWith(
            color: AppTheme.muted,
            fontWeight: FontWeight.w700,
            letterSpacing: .6,
          ),
        ),
        const SizedBox(width: 8),
        const Expanded(child: Divider(height: 1)),
      ],
    ),
  );
}

class _DoseRow extends StatelessWidget {
  const _DoseRow({
    required this.dose,
    required this.at,
    required this.now,
    required this.onTake,
    required this.onDetails,
    this.onConflict,
  });
  final Map<String, dynamic> dose;
  final DateTime at, now;
  final ValueChanged<Map<String, dynamic>> onTake, onDetails;
  final ValueChanged<Map<String, dynamic>>? onConflict;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final report = dose['report'];
    final outcome = report is Map ? report['outcome'] : null;
    final pending = dose['pending'] == true;
    final problem = dose['upload_error'] != null;
    final takenAt = report is Map ? DateTime.tryParse('${report['taken_at'] ?? ''}')?.toLocal() : null;
    final (String status, Color color) = problem
        ? ('Upload problem: tap to review', AppTheme.danger)
        : pending
        ? ('Saved on this phone—waiting to upload', const Color(0xFFB45309))
        : outcome == 'taken'
        ? ('Taken${takenAt == null ? '' : ' ${CareFormat.time(takenAt)}'}', AppTheme.teal)
        : outcome == 'skipped'
        ? ('Skipped', const Color(0xFFB45309))
        : !at.isAfter(now)
        ? ('Due now · ${dose['instructions'] ?? ''}', const Color(0xFFB45309))
        : ('${dose['instructions'] ?? ''}', AppTheme.muted);
    final taken = outcome == 'taken';
    final recorded = report != null || pending;
    return InkWell(
      onTap: () => problem && onConflict != null ? onConflict!(dose) : onDetails(dose),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 6, 8, 6),
        child: Row(
          children: [
            SizedBox(
              width: 64,
              child: Text(CareFormat.time(at), style: text.bodySmall?.copyWith(fontWeight: FontWeight.w600, color: AppTheme.muted)),
            ),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Flexible(
                        child: Text(
                          '${dose['name']}',
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: text.bodyLarge?.copyWith(fontWeight: FontWeight.w600),
                        ),
                      ),
                      if (dose['important'] == true) ...[
                        const SizedBox(width: 4),
                        const Icon(Icons.star_rounded, size: 16, color: Color(0xFFD97706), semanticLabel: 'Important'),
                      ],
                    ],
                  ),
                  if (status.trim().isNotEmpty)
                    Text(status, maxLines: 2, overflow: TextOverflow.ellipsis, style: text.bodySmall?.copyWith(color: color, fontWeight: FontWeight.w500)),
                ],
              ),
            ),
            IconButton(
              tooltip: recorded ? 'Dose details' : 'Mark ${dose['name']} as taken',
              onPressed: recorded ? () => onDetails(dose) : () => onTake(dose),
              icon: Container(
                width: 34,
                height: 34,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: taken ? AppTheme.teal : Colors.white,
                  border: Border.all(
                    color: taken ? AppTheme.teal : recorded ? const Color(0xFFD9A441) : const Color(0xFFC8D3D1),
                    width: 2,
                  ),
                ),
                child: Icon(
                  outcome == 'skipped' ? Icons.remove_rounded : Icons.check_rounded,
                  size: 18,
                  color: taken ? Colors.white : recorded ? const Color(0xFFD9A441) : const Color(0xFFC8D3D1),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _HealthCards extends StatelessWidget {
  const _HealthCards({required this.readings, this.steps, this.onBloodPressure, this.onSugar, this.onSteps});
  final List<Map<String, dynamic>> readings;
  final int? steps;
  final VoidCallback? onBloodPressure, onSugar, onSteps;

  Map<String, dynamic>? _latest(String kind) {
    Map<String, dynamic>? best;
    for (final row in readings) {
      if (row['kind'] != kind) continue;
      final at = DateTime.tryParse('${row['measured_at']}');
      final bestAt = best == null ? null : DateTime.tryParse('${best['measured_at']}');
      if (best == null || (at != null && (bestAt == null || at.isAfter(bestAt)))) best = row;
    }
    return best;
  }

  @override
  Widget build(BuildContext context) {
    final bp = _latest('blood_pressure');
    final sugar = _latest('glucose');
    String when(Map<String, dynamic>? row) {
      final at = DateTime.tryParse('${row?['measured_at']}')?.toLocal();
      return at == null ? '' : CareFormat.date(at);
    }

    return MediaQuery.withClampedTextScaling(
      maxScaleFactor: 1.4,
      // All three cards are the same height.
      child: IntrinsicHeight(
        child: Row(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Expanded(
          child: _HealthCard(
            color: HealthColors.pressure,
            icon: Icons.monitor_heart_outlined,
            // "BP" fits the small card; the full name is on the Health tab.
            label: 'BP',
            value: bp == null ? '—' : '${CareFormat.number(bp['value'])}/${CareFormat.number(bp['secondary'])}',
            detail: bp == null ? 'Tap to add' : 'mmHg · ${when(bp)}',
            onTap: onBloodPressure,
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: _HealthCard(
            color: HealthColors.sugar,
            icon: Icons.water_drop_outlined,
            label: 'Sugar',
            value: sugar == null ? '—' : CareFormat.number(sugar['value']),
            detail: sugar == null ? 'Tap to add' : '${sugar['unit']} · ${when(sugar)}',
            onTap: onSugar,
          ),
        ),
        const SizedBox(width: 8),
        Expanded(
          child: _HealthCard(
            color: HealthColors.steps,
            icon: Icons.directions_walk_rounded,
            label: 'Steps',
            // Not connected: ask to connect instead of showing 0.
            value: steps == null ? 'Connect' : CareFormat.count(steps!),
            action: steps == null,
            detail: steps == null ? 'Health Connect' : 'Today',
            onTap: onSteps,
          ),
        ),
      ],
    ),
      ),
    );
  }
}

class _HealthCard extends StatelessWidget {
  const _HealthCard({
    required this.color,
    required this.icon,
    required this.label,
    required this.value,
    required this.detail,
    this.onTap,
    this.action = false,
  });
  final HealthColor color;
  final IconData icon;
  final String label, value, detail;
  final VoidCallback? onTap;

  /// The value is a call to action, like "Connect".
  final bool action;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return CareCard(
      padding: const EdgeInsets.fromLTRB(10, 10, 10, 10),
      onTap: onTap,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 24,
                height: 24,
                decoration: BoxDecoration(color: color.tint, borderRadius: BorderRadius.circular(8)),
                child: Icon(icon, size: 15, color: color.main),
              ),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: text.labelSmall?.copyWith(color: color.main, fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(
              value,
              style: text.titleLarge?.copyWith(
                fontWeight: FontWeight.w700,
                color: action ? AppTheme.tealDark : null,
              ),
            ),
          ),
          Text(detail, maxLines: 2, overflow: TextOverflow.ellipsis, style: text.labelSmall?.copyWith(color: AppTheme.muted)),
        ],
      ),
    );
  }
}

/// Last 7 days: doses taken out of those due, with a bar per day.
class _WeekCard extends StatelessWidget {
  const _WeekCard({required this.doses, required this.now, this.riskLine});
  final List<Map<String, dynamic>> doses;
  final DateTime now;
  final Widget? riskLine;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final today = DateUtils.dateOnly(now);
    final days = [for (var i = 6; i >= 0; i--) today.subtract(Duration(days: i))];
    final due = List.filled(7, 0), taken = List.filled(7, 0);
    for (final dose in doses) {
      final at = DateTime.tryParse('${dose['scheduled_at']}')?.toLocal();
      if (at == null || at.isAfter(now)) continue;
      final index = days.indexWhere((d) => DateUtils.isSameDay(d, at));
      if (index < 0) continue;
      due[index]++;
      final report = dose['report'];
      if (report is Map && report['outcome'] == 'taken') taken[index]++;
    }
    final totalDue = due.fold(0, (a, b) => a + b), totalTaken = taken.fold(0, (a, b) => a + b);
    return CareCard(
      key: const ValueKey('this-week'),
      padding: const EdgeInsets.all(14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            spacing: 8,
            crossAxisAlignment: WrapCrossAlignment.end,
            children: [
              Text('$totalTaken of $totalDue', style: text.headlineSmall?.copyWith(fontWeight: FontWeight.w700)),
              Padding(
                padding: const EdgeInsets.only(bottom: 3),
                child: Text('doses taken', style: text.bodyMedium?.copyWith(color: AppTheme.muted)),
              ),
            ],
          ),
          const SizedBox(height: 12),
          Row(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              for (var i = 0; i < 7; i++)
                Expanded(
                  child: Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 3),
                    child: Column(
                      children: [
                        Container(
                          height: 48,
                          alignment: Alignment.bottomCenter,
                          decoration: BoxDecoration(color: const Color(0xFFEEF3F2), borderRadius: BorderRadius.circular(8)),
                          child: FractionallySizedBox(
                            heightFactor: due[i] == 0 ? 0 : (taken[i] / due[i]).clamp(0.12, 1.0),
                            widthFactor: 1,
                            child: Container(
                              decoration: BoxDecoration(
                                color: i == 6
                                    ? const Color(0xFF99D5CC)
                                    : taken[i] == due[i]
                                    ? AppTheme.tealDark
                                    : const Color(0xFFD9A441),
                                borderRadius: BorderRadius.circular(8),
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          CareFormat.weekday(days[i]).substring(0, 2),
                          style: text.labelSmall?.copyWith(
                            color: AppTheme.muted,
                            fontWeight: i == 6 ? FontWeight.w700 : FontWeight.w500,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
            ],
          ),
          if (riskLine != null) ...[const SizedBox(height: 12), riskLine!],
        ],
      ),
    );
  }
}

class _CareTeamCard extends StatelessWidget {
  const _CareTeamCard({required this.caregivers, required this.onCare, this.onIdentity});
  final List<String> caregivers;
  final VoidCallback onCare;
  final VoidCallback? onIdentity;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return CareCard(
      padding: EdgeInsets.zero,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
            child: Row(
              children: [
                const _RoleIcon(),
                const SizedBox(width: 12),
                Expanded(
                  child: Text(
                    caregivers.isEmpty
                        ? 'Add a caregiver so family can help, and be alerted if an important medicine is missed.'
                        : caregivers.join(', '),
                    style: caregivers.isEmpty ? text.bodyMedium : text.bodyLarge?.copyWith(fontWeight: FontWeight.w600),
                  ),
                ),
              ],
            ),
          ),
          const Divider(height: 1),
          Row(
            children: [
              Expanded(child: TextButton(onPressed: onCare, child: Text(caregivers.isEmpty ? 'Add a caregiver' : 'Manage'))),
              if (onIdentity != null) ...[
                const SizedBox(height: 40, child: VerticalDivider(width: 1)),
                Expanded(child: TextButton(onPressed: onIdentity, child: const Text('My QR code'))),
              ],
            ],
          ),
        ],
      ),
    );
  }
}

/// The standard "care" symbol (a hand holding a heart).
class _RoleIcon extends StatelessWidget {
  const _RoleIcon();

  @override
  Widget build(BuildContext context) => Container(
    width: 40,
    height: 40,
    decoration: const BoxDecoration(color: Color(0xFFFFF1DC), shape: BoxShape.circle),
    child: const Icon(Icons.volunteer_activism_rounded, color: Color(0xFFB45309), size: 22),
  );
}
