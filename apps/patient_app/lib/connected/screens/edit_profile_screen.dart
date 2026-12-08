import 'package:flutter/material.dart';

import '../auth/auth_validation.dart';
import '../data/api_client.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';

class EditProfileScreen extends StatefulWidget {
  const EditProfileScreen({
    super.key,
    required this.api,
    required this.profile,
  });
  final ApiClient api;
  final Map<String, dynamic> profile;
  @override
  State<EditProfileScreen> createState() => _EditProfileScreenState();
}

class _EditProfileScreenState extends State<EditProfileScreen> {
  final _form = GlobalKey<FormState>();
  late final TextEditingController _name;
  late String _condition;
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
      if (mounted) Navigator.pop(context, Map<String, dynamic>.from(data));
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
