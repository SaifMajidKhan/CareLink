package com.carelinkteam.patient

import io.flutter.embedding.android.FlutterFragmentActivity
import io.flutter.embedding.engine.FlutterEngine

// Health Connect permission screens need a FragmentActivity.
class MainActivity : FlutterFragmentActivity() {
    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        NativeAuthConfiguration.install(flutterEngine, resources)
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
