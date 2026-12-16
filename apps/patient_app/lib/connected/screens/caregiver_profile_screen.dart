import 'package:flutter/material.dart';

import '../../core/theme/app_theme.dart';
import '../data/api_client.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import '../widgets/care_save_bar.dart';
import '../widgets/patient_label.dart';
import '../widgets/profile_photo.dart';
import '../widgets/skeleton.dart';

class CaregiverProfileScreen extends StatefulWidget {
  const CaregiverProfileScreen({
    super.key,
    required this.api,
    required this.name,
    required this.onRenew,
    this.onDelete,
    this.userId = '',
    this.photo,
    this.onPhotoChanged,
    this.picker = pickSmallPhoto,
  });

  /// The caregiver's account ID and current photo version.
  final String userId;
  final String? photo;
  final ValueChanged<String?>? onPhotoChanged;
  final PhotoPicker picker;

  final ApiClient api;
  final String name;
  final Future<void> Function(BuildContext) onRenew;

  /// Opens the delete-account flow; the row is hidden when null.
  final Future<void> Function()? onDelete;

  @override
  State<CaregiverProfileScreen> createState() => _CaregiverProfileScreenState();
}

class _CaregiverProfileScreenState extends State<CaregiverProfileScreen> {
  final _form = GlobalKey<FormState>();
  final _clinic = TextEditingController();
  bool _loading = true, _loaded = false, _saving = false;
  ApiFailure? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _clinic.dispose();
    super.dispose();
  }

  Future<String> _requestClinicName(String method, [Object? body]) async {
    final result = await widget.api.call(method, '/me/caregiver-profile', body);
    final name = result is Map ? result['clinic_name'] : null;
    if (name is! String) throw ApiFailure('Could not read your profile.');
    return name;
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final name = await _requestClinicName('GET');
      if (!mounted) return;
      _clinic.text = name;
      setState(() => _loaded = true);
    } on ApiFailure catch (error) {
      if (mounted) setState(() => _error = error);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _save() async {
    if (_saving || !_loaded || !_form.currentState!.validate()) return;
    FocusScope.of(context).unfocus();
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      final name = await _requestClinicName('PUT', {
        'clinic_name': _clinic.text.trim(),
      });
      if (!mounted) return;
      _clinic.text = name;
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('Profile saved.')));
    } on ApiFailure catch (error) {
      if (mounted) setState(() => _error = error);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _retry() async {
    if (_error?.status == 401) await widget.onRenew(context);
    if (mounted && !_loaded) await _load();
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !_saving,
    child: Scaffold(
      appBar: AppBar(title: const Text('Your profile')),
      body: Form(
        key: _form,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 10, 16, 20),
          children: [
            Row(
              children: [
                if (widget.userId.isNotEmpty) ...[
                  ProfilePhotoEditor(
                    api: widget.api,
                    userId: widget.userId,
                    version: widget.photo,
                    size: 72,
                    picker: widget.picker,
                    fallback: PatientAvatar(name: widget.name, size: 72),
                    onChanged: (version) => widget.onPhotoChanged?.call(version),
                  ),
                  const SizedBox(width: 16),
                ],
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(widget.name, style: Theme.of(context).textTheme.headlineSmall),
                      if (widget.userId.isNotEmpty)
                        Text(
                          'Tap the photo to change it. Patients you care for see it.',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            if (_loading) const CardSkeleton(rows: 1, title: false, leading: false),
            if (_loaded)
              CareCard(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    TextFormField(
                      key: const ValueKey('caregiver-clinic-name'),
                      controller: _clinic,
                      readOnly: _saving,
                      maxLength: 120,
                      textCapitalization: TextCapitalization.words,
                      textInputAction: TextInputAction.done,
                      decoration: const InputDecoration(
                        labelText: 'Hospital or clinic',
                        hintText: 'Optional',
                        prefixIcon: Icon(Icons.local_hospital_outlined),
                      ),
                      validator: (value) =>
                          (value?.trim().runes.length ?? 0) > 120
                          ? 'Use 120 characters or fewer.'
                          : null,
                    ),
                    const SizedBox(height: 4),
                    const Text(
                      'Patients see this below your name on connection requests. Leave it blank if you do not have a hospital or clinic.',
                    ),
                  ],
                ),
              ),
            if (_error != null) ...[
              const SizedBox(height: 12),
              Semantics(
                liveRegion: true,
                child: CareNotice(
                  _error!.status == 404
                      ? 'Hospital and clinic profiles are unavailable on this server.'
                      : _error!.message,
                  error: true,
                ),
              ),
              if (!_loaded || _error!.status == 401) ...[
                const SizedBox(height: 8),
                OutlinedButton(
                  onPressed: _retry,
                  child: Text(
                    _error!.status == 401 ? 'Sign in again' : 'Try again',
                  ),
                ),
              ],
            ],
            if (widget.onDelete != null) ...[
              const SizedBox(height: 28),
              Text(
                'ACCOUNT',
                style: Theme.of(context).textTheme.labelSmall?.copyWith(
                  color: AppTheme.muted,
                  fontWeight: FontWeight.w700,
                  letterSpacing: .6,
                ),
              ),
              const SizedBox(height: 8),
              CareCard(
                padding: EdgeInsets.zero,
                onTap: _saving ? null : widget.onDelete,
                child: Padding(
                  key: const ValueKey('caregiver-delete-account'),
                  padding: const EdgeInsets.fromLTRB(16, 14, 12, 14),
                  child: Row(
                    children: [
                      const Icon(Icons.delete_outline_rounded, color: AppTheme.danger),
                      const SizedBox(width: 14),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Delete my account',
                              style: Theme.of(context).textTheme.titleSmall?.copyWith(
                                color: AppTheme.danger,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                            Text(
                              'Removes your account and your connections. You will be asked to confirm.',
                              style: Theme.of(context).textTheme.bodySmall?.copyWith(color: AppTheme.muted),
                            ),
                          ],
                        ),
                      ),
                      const Icon(Icons.chevron_right_rounded, color: AppTheme.muted),
                    ],
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
      bottomNavigationBar: _loaded
          ? CareSaveBar(label: 'Save changes', busy: _saving, onSave: _save)
          : null,
    ),
  );
}
