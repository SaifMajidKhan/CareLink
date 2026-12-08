import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../../core/theme/app_theme.dart';
import '../data/api_client.dart';
import '../widgets/care_card.dart';
import '../widgets/care_notice.dart';
import 'prescription_review_screen.dart';

/// A photo chosen by the patient, ready to send for reading.
class PrescriptionPhoto {
  const PrescriptionPhoto(this.bytes, this.mimeType);
  final Uint8List bytes;
  final String mimeType;
}

typedef PhotoPicker = Future<PrescriptionPhoto?> Function({required bool camera});

Future<PrescriptionPhoto?> pickPrescriptionPhoto({required bool camera}) async {
  final file = await ImagePicker().pickImage(
    source: camera ? ImageSource.camera : ImageSource.gallery,
    preferredCameraDevice: CameraDevice.rear,
    // Large enough for handwriting, small enough to upload quickly.
    maxWidth: 2000,
    maxHeight: 2000,
    imageQuality: 88,
  );
  if (file == null) return null;
  final name = file.name.toLowerCase();
  final mime = name.endsWith('.png')
      ? 'image/png'
      : name.endsWith('.webp')
      ? 'image/webp'
      : 'image/jpeg';
  return PrescriptionPhoto(await file.readAsBytes(), mime);
}

/// Step 1 of 2: take or choose a photo, then send it for reading.
///
/// Pops with the number of medicines the patient added (or null).
class PrescriptionScanScreen extends StatefulWidget {
  const PrescriptionScanScreen({
    super.key,
    required this.api,
    this.picker = pickPrescriptionPhoto,
  });
  final ApiClient api;
  final PhotoPicker picker;

  @override
  State<PrescriptionScanScreen> createState() => _PrescriptionScanScreenState();
}

class _PrescriptionScanScreenState extends State<PrescriptionScanScreen> {
  PrescriptionPhoto? _photo;
  bool _reading = false;
  String? _error;

  /// Scans left today and the daily limit, from the server (null if unknown).
  int? _left, _limit;

  @override
  void initState() {
    super.initState();
    _loadQuota();
  }

  Future<void> _loadQuota() async {
    try {
      final quota = await widget.api.call('GET', '/prescriptions/quota');
      if (mounted && quota is Map) {
        setState(() {
          _left = quota['left'] as int?;
          _limit = quota['limit'] as int?;
        });
      }
    } catch (_) {
      // Not essential: the server still enforces the limit.
    }
  }

  Future<void> _pick({required bool camera}) async {
    setState(() => _error = null);
    try {
      final photo = await widget.picker(camera: camera);
      if (photo != null && mounted) setState(() => _photo = photo);
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = camera
              ? 'The camera could not be opened. Allow camera access for CareLink in Android Settings, or choose a photo from the gallery.'
              : 'The photo could not be opened. Please choose another one.',
        );
      }
    }
  }

  Future<void> _read() async {
    final photo = _photo;
    if (photo == null) return;
    setState(() {
      _reading = true;
      _error = null;
    });
    try {
      final result = await widget.api.call('POST', '/prescriptions/extract', {
        'image_base64': base64Encode(photo.bytes),
        'mime_type': photo.mimeType,
      });
      if (!mounted) return;
      final added = await Navigator.push<int>(
        context,
        MaterialPageRoute(
          builder: (_) => PrescriptionReviewScreen(
            api: widget.api,
            result: Map<String, dynamic>.from(result as Map),
            photo: photo.bytes,
          ),
        ),
      );
      if (mounted && added != null && added > 0) {
        Navigator.pop(context, added);
      } else if (mounted) {
        _loadQuota(); // A scan was used even if nothing was added.
      }
    } on ApiFailure catch (failure) {
      if (mounted) {
        setState(
          () => _error = failure.status == 503
              ? 'Prescription scanning is not set up on the server yet. You can still enter the medicines manually.'
              : failure.message,
        );
      }
      _loadQuota();
    } catch (_) {
      if (mounted) {
        setState(() => _error = 'The prescription could not be read. Please try again.');
      }
    } finally {
      if (mounted) setState(() => _reading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final photo = _photo;
    return Scaffold(
      appBar: AppBar(title: const Text('Scan prescription')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
        children: [
          const _StepIndicator(step: 1),
          const SizedBox(height: 16),
          if (photo == null) ...[
            const _Intro(),
            const SizedBox(height: 16),
            const _PhotoTips(),
          ] else ...[
            Text(
              'Is the whole prescription clear?',
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 4),
            Text(
              'Make sure every medicine line is sharp and not cut off.',
              style: Theme.of(context).textTheme.bodyMedium,
            ),
            const SizedBox(height: 12),
            ClipRRect(
              borderRadius: BorderRadius.circular(18),
              child: Container(
                color: AppTheme.ink,
                constraints: const BoxConstraints(maxHeight: 380),
                child: Image.memory(
                  photo.bytes,
                  fit: BoxFit.contain,
                  semanticLabel: 'Prescription photo',
                ),
              ),
            ),
          ],
          if (_left != null && _limit != null) ...[
            const SizedBox(height: 14),
            Row(
              key: const ValueKey('scan-quota'),
              children: [
                Icon(
                  Icons.document_scanner_outlined,
                  size: 18,
                  color: _left == 0 ? AppTheme.danger : AppTheme.muted,
                ),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(
                    _left == 0
                        ? 'No scans left today. You can enter the medicines manually.'
                        : 'Scans left today: $_left of $_limit',
                    style: TextStyle(
                      fontSize: 14,
                      color: _left == 0 ? AppTheme.danger : AppTheme.muted,
                    ),
                  ),
                ),
              ],
            ),
          ],
          if (_error != null) ...[
            const SizedBox(height: 14),
            CareNotice(_error!, error: true, icon: Icons.error_outline_rounded),
          ],
          if (_reading) ...[
            const SizedBox(height: 18),
            const _ReadingProgress(),
          ],
        ],
      ),
      bottomNavigationBar: SafeArea(
        minimum: const EdgeInsets.fromLTRB(20, 10, 20, 16),
        child: photo == null
            ? Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  FilledButton.icon(
                    key: const ValueKey('scan-take-photo'),
                    onPressed: () => _pick(camera: true),
                    icon: const Icon(Icons.photo_camera_outlined),
                    label: const Text('Take photo'),
                  ),
                  const SizedBox(height: 10),
                  OutlinedButton.icon(
                    key: const ValueKey('scan-gallery'),
                    onPressed: () => _pick(camera: false),
                    icon: const Icon(Icons.photo_library_outlined),
                    label: const Text('Choose from gallery'),
                  ),
                ],
              )
            : Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  FilledButton.icon(
                    key: const ValueKey('scan-read'),
                    onPressed: _reading || _left == 0 ? null : _read,
                    icon: const Icon(Icons.auto_awesome_outlined),
                    label: Text(_reading ? 'Reading…' : 'Read prescription'),
                  ),
                  const SizedBox(height: 10),
                  OutlinedButton.icon(
                    onPressed: _reading
                        ? null
                        : () => setState(() {
                            _photo = null;
                            _error = null;
                          }),
                    icon: const Icon(Icons.refresh_rounded),
                    label: const Text('Use a different photo'),
                  ),
                ],
              ),
      ),
    );
  }
}

class _StepIndicator extends StatelessWidget {
  const _StepIndicator({required this.step});
  final int step;

  @override
  Widget build(BuildContext context) {
    Widget dot(int number, String label) {
      final active = number <= step;
      return Expanded(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              height: 5,
              decoration: BoxDecoration(
                color: active ? AppTheme.teal : AppTheme.border,
                borderRadius: BorderRadius.circular(4),
              ),
            ),
            const SizedBox(height: 6),
            Text(
              '$number  $label',
              style: TextStyle(
                fontSize: 13,
                fontWeight: active ? FontWeight.w600 : FontWeight.w400,
                color: active ? AppTheme.tealDark : AppTheme.muted,
              ),
            ),
          ],
        ),
      );
    }

    return Semantics(
      label: 'Step $step of 2',
      child: Row(
        children: [
          dot(1, 'Photo'),
          const SizedBox(width: 10),
          dot(2, 'Check and add'),
        ],
      ),
    );
  }
}

class _Intro extends StatelessWidget {
  const _Intro();

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      Container(
        width: 64,
        height: 64,
        decoration: BoxDecoration(
          color: AppTheme.tealSoft,
          borderRadius: BorderRadius.circular(20),
        ),
        child: const Icon(
          Icons.document_scanner_outlined,
          color: AppTheme.teal,
          size: 34,
        ),
      ),
      const SizedBox(height: 14),
      Text(
        'Add medicines from a prescription',
        style: Theme.of(context).textTheme.headlineSmall,
      ),
      const SizedBox(height: 6),
      Text(
        'CareLink reads the medicines and shows them to you as drafts. Nothing is added until you check and confirm each one.',
        style: Theme.of(context).textTheme.bodyLarge,
      ),
    ],
  );
}

class _PhotoTips extends StatelessWidget {
  const _PhotoTips();

  @override
  Widget build(BuildContext context) {
    Widget tip(IconData icon, String text) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Row(
        children: [
          Icon(icon, size: 22, color: AppTheme.teal),
          const SizedBox(width: 12),
          Expanded(child: Text(text, style: const TextStyle(fontSize: 16))),
        ],
      ),
    );
    return CareCard(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('For the best result', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 4),
          tip(Icons.wb_sunny_outlined, 'Use good light and avoid shadows'),
          tip(Icons.crop_free_rounded, 'Fit the whole page in the photo'),
          tip(Icons.back_hand_outlined, 'Hold the phone steady and flat'),
          tip(Icons.lock_outline_rounded, 'The photo is used only to read the medicines and is not saved by CareLink'),
        ],
      ),
    );
  }
}

class _ReadingProgress extends StatelessWidget {
  const _ReadingProgress();

  @override
  Widget build(BuildContext context) => CareCard(
    color: AppTheme.tealSoft,
    borderColor: AppTheme.tealSoft,
    padding: const EdgeInsets.all(16),
    child: Semantics(
      liveRegion: true,
      child: const Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            'Reading the handwriting…',
            style: TextStyle(fontSize: 17, fontWeight: FontWeight.w600, color: AppTheme.tealDark),
          ),
          SizedBox(height: 4),
          Text(
            'The photo is read twice and compared. This can take up to 30 seconds.',
            style: TextStyle(fontSize: 14, color: AppTheme.tealDark),
          ),
          SizedBox(height: 12),
          LinearProgressIndicator(minHeight: 6),
        ],
      ),
    ),
  );
}
