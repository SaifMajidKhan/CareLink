package com.carelinkteam.patient

import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import io.flutter.embedding.android.FlutterFragmentActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

// Health Connect permission screens need a FragmentActivity.
class MainActivity : FlutterFragmentActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        NativeAuthConfiguration.install(flutterEngine, resources)
        // Opens a web page (such as the privacy policy) in the phone's browser.
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "carelink/links")
            .setMethodCallHandler { call, result ->
                val url = call.argument<String>("url")
                if (call.method != "open" || url == null || !url.startsWith("https://")) {
                    result.success(false)
                    return@setMethodCallHandler
                }
                try {
                    startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
                    result.success(true)
                } catch (error: ActivityNotFoundException) {
                    result.success(false)
                }
            }
    }

    // Health Connect opens CareLink with these actions to show its privacy
    // policy (required by Google Play). Start Flutter on the policy page.
    override fun getInitialRoute(): String? {
        val action = intent?.action
        if (action == "androidx.health.ACTION_SHOW_PERMISSIONS_RATIONALE" ||
            action == "android.intent.action.VIEW_PERMISSION_USAGE"
        ) {
            return "/privacy"
        }
        return super.getInitialRoute()
    }
}
