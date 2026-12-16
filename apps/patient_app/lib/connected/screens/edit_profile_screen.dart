import 'package:flutter/material.dart';

import '../auth/auth_validation.dart';
import '../data/api_client.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import '../widgets/profile_photo.dart';
import '../views/today_view.dart' show ProfilePicture;

class EditProfileScreen extends StatefulWidget {
  const EditProfileScreen({
    super.key,
    required this.api,
    required this.profile,
    this.picker = pickSmallPhoto,
  });
  final ApiClient api;
  final Map<String, dynamic> profile;
  final PhotoPicker picker;
  @override
  State<EditProfileScreen> createState() => _EditProfileScreenState();
}

class _EditProfileScreenState extends State<EditProfileScreen> {
  final _form = GlobalKey<FormState>();
  late final TextEditingController _name;
  late String _condition;
  late String? _photo = widget.profile['photo'] as String?;
  bool _busy = false;
  String? _error;
  @override
  void initState() {
    super.initState();
    _name = TextEditingController(text: widget.profile['name']);
    final condition = '${widget.profile['condition'] ?? ''}';
    // Unknown values would crash the dropdown, so fall back to "Not specified".
    _condition = const ['', 'hypertension', 'diabetes', 'both'].contains(condition)
        ? condition
        : '';
  }

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final data = await widget.api.call('PUT', '/me', {
        'name': _name.text.trim(),
        'condition': _condition,
      });
      if (mounted) Navigator.pop(context, {...Map<String, dynamic>.from(data), 'photo': _photo});
    } catch (error) {
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !_busy,
    child: Scaffold(
      appBar: AppBar(title: const Text('Edit profile')),
      body: Form(
        key: _form,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 16),
          children: [
            Center(
              child: ProfilePhotoEditor(
                api: widget.api,
                userId: '${widget.profile['id'] ?? ''}',
                version: _photo,
                picker: widget.picker,
                fallback: const ProfilePicture(size: 96),
                onChanged: (version) => setState(() => _photo = version),
              ),
            ),
            const SizedBox(height: 6),
            Text(
              'Tap the photo to change it. Your approved caregivers see it.',
              textAlign: TextAlign.center,
              style: Theme.of(context).textTheme.bodySmall,
            ),
            const SizedBox(height: 14),
            CareCard(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  TextFormField(
                    controller: _name,
                    readOnly: _busy,
                    textCapitalization: TextCapitalization.words,
                    validator: AuthValidation.name,
                    decoration: const InputDecoration(
                      labelText: 'Full name',
                      prefixIcon: Icon(Icons.person_outline),
                    ),
                  ),
                  const SizedBox(height: 20),
                  Text(
                    'Condition you manage',
                    style: Theme.of(context).textTheme.bodyMedium,
                  ),
                  const SizedBox(height: 8),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      for (final (value, label) in const [
                        ('hypertension', 'Hypertension'),
                        ('diabetes', 'Diabetes'),
                        ('both', 'Both'),
                        ('', 'Not specified'),
                      ])
                        ChoiceChip(
                          key: ValueKey('condition-$value'),
                          label: Text(label),
                          selected: _condition == value,
                          onSelected: _busy
                              ? null
                              : (_) => setState(() => _condition = value),
                        ),
                    ],
                  ),
                ],
              ),
            ),
            if (_error != null) ...[
              const SizedBox(height: 20),
              CareNotice(_error!, error: true),
            ],
          ],
        ),
      ),
      bottomNavigationBar: SafeArea(
        top: false,
        minimum: const EdgeInsets.all(20),
        child: FilledButton(
          onPressed: _busy ? null : _save,
          child: Text(_busy ? 'Saving…' : 'Save changes'),
        ),
      ),
    ),
  );
}
