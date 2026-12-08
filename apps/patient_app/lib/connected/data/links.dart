import 'package:flutter/services.dart';

const _channel = MethodChannel('carelink/links');

/// Opens an https page in the phone's browser. Returns false if it could not.
Future<bool> openLink(String url) async {
  try {
    return await _channel.invokeMethod<bool>('open', {'url': url}) ?? false;
  } on PlatformException {
    return false;
  } on MissingPluginException {
    return false;
  }
}
