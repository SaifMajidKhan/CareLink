import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../../core/theme/app_theme.dart';
import '../data/api_client.dart';
import '../screens/photo_crop_screen.dart';

/// Profile photos, fetched once per version and kept in memory.
///
/// The server keeps one small photo per account and shows it only to the
/// owner and to approved connections. A new upload gets a new version, so a
/// changed photo is fetched again everywhere.
class ProfilePhotos {
  ProfilePhotos._();

  static final _cache = <String, Uint8List?>{};

  /// Largest photo the server accepts.
  static const maxBytes = 300000;

  static String _key(String userId, String version) => '$userId|$version';

  static Uint8List? cached(String userId, String? version) =>
      version == null || version.isEmpty ? null : _cache[_key(userId, version)];

  static Future<Uint8List?> load(ApiClient api, String userId, String? version) async {
    if (version == null || version.isEmpty || userId.isEmpty) return null;
    final key = _key(userId, version);
    if (_cache.containsKey(key)) return _cache[key];
    try {
      final result = await api.call('GET', '/users/$userId/photo');
      final bytes = result is Map ? base64Decode('${result['image_base64']}') : null;
      _cache[key] = bytes;
      return bytes;
    } catch (_) {
      return null; // The initials are shown instead.
    }
  }

  /// Saves the photo and returns its new version.
  static Future<String?> upload(ApiClient api, String userId, Uint8List bytes) async {
    final result = await api.call('PUT', '/me/photo', {'image_base64': base64Encode(bytes)});
    final version = result is Map ? result['photo'] as String? : null;
    if (version != null) _cache[_key(userId, version)] = bytes;
    return version;
  }

  static Future<void> remove(ApiClient api) => api.call('DELETE', '/me/photo');
}

/// A round photo, or [fallback] while loading or when there is none.
class PhotoAvatar extends StatefulWidget {
  const PhotoAvatar({
    super.key,
    required this.api,
    required this.userId,
    required this.version,
    required this.size,
    required this.fallback,
  });

  final ApiClient? api;
  final String userId;
  final String? version;
  final double size;
  final Widget fallback;

  @override
  State<PhotoAvatar> createState() => _PhotoAvatarState();
}

class _PhotoAvatarState extends State<PhotoAvatar> {
  Uint8List? _bytes;

  @override
  void initState() {
    super.initState();
    _fetch();
  }

  @override
  void didUpdateWidget(PhotoAvatar old) {
    super.didUpdateWidget(old);
    if (old.version != widget.version || old.userId != widget.userId) _fetch();
  }

  Future<void> _fetch() async {
    _bytes = ProfilePhotos.cached(widget.userId, widget.version);
    final api = widget.api;
    if (_bytes != null || api == null) {
      if (mounted) setState(() {});
      return;
    }
    final bytes = await ProfilePhotos.load(api, widget.userId, widget.version);
    if (mounted) setState(() => _bytes = bytes);
  }

  @override
  Widget build(BuildContext context) {
    final bytes = widget.version == null ? null : _bytes;
    if (bytes == null) return widget.fallback;
    return ClipOval(
      child: Image.memory(
        bytes,
        width: widget.size,
        height: widget.size,
        fit: BoxFit.cover,
        gaplessPlayback: true,
        errorBuilder: (_, _, _) => widget.fallback,
      ),
    );
  }
}

/// Picks a photo with the camera or gallery. Replaceable in tests.
typedef PhotoPicker = Future<Uint8List?> Function(ImageSource source);

/// Lets the person zoom and place the photo. Replaceable in tests.
typedef PhotoCropper = Future<Uint8List?> Function(BuildContext context, Uint8List bytes);

/// Picks a photo large enough to zoom into; the crop screen then saves a
/// 384 × 384 JPEG of about 20–40 KB.
Future<Uint8List?> pickSmallPhoto(ImageSource source) async {
  final file = await ImagePicker().pickImage(
    source: source,
    maxWidth: 1600,
    maxHeight: 1600,
    imageQuality: 90,
    preferredCameraDevice: CameraDevice.front,
  );
  return file?.readAsBytes();
}

enum _PhotoAction { camera, gallery, remove }

/// The big avatar on a profile page, with a camera button to change it.
class ProfilePhotoEditor extends StatefulWidget {
  const ProfilePhotoEditor({
    super.key,
    required this.api,
    required this.userId,
    required this.version,
    required this.fallback,
    required this.onChanged,
    this.size = 96,
    this.picker = pickSmallPhoto,
    this.cropper = showPhotoCrop,
  });

  final ApiClient api;
  final String userId;
  final String? version;
  final Widget fallback;
  final double size;

  /// Called with the new photo version, or null after removing it.
  final ValueChanged<String?> onChanged;
  final PhotoPicker picker;
  final PhotoCropper cropper;

  @override
  State<ProfilePhotoEditor> createState() => _ProfilePhotoEditorState();
}

class _ProfilePhotoEditorState extends State<ProfilePhotoEditor> {
  late String? _version = widget.version;
  bool _busy = false;

  @override
  void didUpdateWidget(ProfilePhotoEditor old) {
    super.didUpdateWidget(old);
    if (old.version != widget.version) _version = widget.version;
  }

  void _say(String message) =>
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(message)));

  Future<void> _change() async {
    if (_busy) return;
    final action = await showModalBottomSheet<_PhotoAction>(
      context: context,
      showDragHandle: true,
      builder: (sheet) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 8),
              child: Text('Profile photo', style: Theme.of(sheet).textTheme.titleMedium),
            ),
            ListTile(
              key: const ValueKey('photo-camera'),
              leading: const Icon(Icons.photo_camera_outlined),
              title: const Text('Take a photo'),
              onTap: () => Navigator.pop(sheet, _PhotoAction.camera),
            ),
            ListTile(
              key: const ValueKey('photo-gallery'),
              leading: const Icon(Icons.photo_library_outlined),
              title: const Text('Choose from gallery'),
              onTap: () => Navigator.pop(sheet, _PhotoAction.gallery),
            ),
            if (_version != null)
              ListTile(
                key: const ValueKey('photo-remove'),
                leading: const Icon(Icons.delete_outline_rounded, color: AppTheme.danger),
                title: const Text('Remove photo', style: TextStyle(color: AppTheme.danger)),
                onTap: () => Navigator.pop(sheet, _PhotoAction.remove),
              ),
            const SizedBox(height: 8),
          ],
        ),
      ),
    );
    if (action == null || !mounted) return;
    try {
      if (action == _PhotoAction.remove) {
        setState(() => _busy = true);
        await ProfilePhotos.remove(widget.api);
        setState(() => _version = null);
        widget.onChanged(null);
        _say('Photo removed.');
        return;
      }
      final picked = await widget.picker(
        action == _PhotoAction.camera ? ImageSource.camera : ImageSource.gallery,
      );
      if (picked == null || !mounted) return;
      // Zoom and place the face in the circle before anything is uploaded.
      final bytes = await widget.cropper(context, picked);
      if (bytes == null || !mounted) return;
      setState(() => _busy = true);
      if (bytes.length > ProfilePhotos.maxBytes) {
        _say('That photo is too large. Please choose another.');
        return;
      }
      final version = await ProfilePhotos.upload(widget.api, widget.userId, bytes);
      if (!mounted) return;
      setState(() => _version = version);
      widget.onChanged(version);
      _say('Photo updated.');
    } on ApiFailure catch (failure) {
      if (mounted) {
        _say(failure.isOffline ? 'You are offline. Try again when connected.' : failure.message);
      }
    } catch (_) {
      if (mounted) _say('The photo could not be opened. Please try again.');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final size = widget.size;
    return Semantics(
      button: true,
      label: 'Change profile photo',
      child: InkWell(
        key: const ValueKey('photo-change'),
        customBorder: const CircleBorder(),
        onTap: _change,
        child: SizedBox(
          width: size + 4,
          height: size + 4,
          child: Stack(
            children: [
              PhotoAvatar(
                api: widget.api,
                userId: widget.userId,
                version: _version,
                size: size,
                fallback: widget.fallback,
              ),
              if (_busy)
                Positioned.fill(
                  child: DecoratedBox(
                    decoration: const BoxDecoration(color: Color(0x88FFFFFF), shape: BoxShape.circle),
                    child: Center(
                      child: SizedBox.square(
                        dimension: size * 0.3,
                        child: const CircularProgressIndicator(strokeWidth: 2.5),
                      ),
                    ),
                  ),
                ),
              Positioned(
                right: 0,
                bottom: 0,
                child: Container(
                  width: size * 0.32,
                  height: size * 0.32,
                  decoration: BoxDecoration(
                    color: AppTheme.tealDark,
                    shape: BoxShape.circle,
                    border: Border.all(color: Colors.white, width: 2.5),
                  ),
                  child: Icon(Icons.photo_camera_rounded, size: size * 0.16, color: Colors.white),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Where to find someone's photo: whose it is, its version and how to fetch it.
class PhotoRef {
  const PhotoRef(this.api, this.userId, this.version);
  final ApiClient? api;
  final String userId;
  final String? version;
}
