package com.velas.ek10.ek10_monitor

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private val channelName = "ek10_monitor/notifications"
    private val progressChannelId = "ek10_live_progress"
    private val alertChannelId = "ek10_alerts"
    private val statusNotifId = 1010
    private val alertNotifId = 1011

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        ensureChannels()

        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, channelName)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "requestPermission" -> {
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                            if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS)
                                != PackageManager.PERMISSION_GRANTED
                            ) {
                                requestPermissions(
                                    arrayOf(Manifest.permission.POST_NOTIFICATIONS),
                                    2001
                                )
                            }
                        }
                        result.success(true)
                    }
                    "showStatus" -> {
                        val title = call.argument<String>("title") ?: "EK10"
                        val body = call.argument<String>("body") ?: ""
                        val progress = call.argument<Int>("progress") ?: 0
                        val max = call.argument<Int>("max") ?: 0
                        val ongoing = call.argument<Boolean>("ongoing") ?: false
                        val alert = call.argument<Boolean>("alert") ?: false
                        showNotification(title, body, progress, max, ongoing, alert)
                        result.success(true)
                    }
                    "cancelStatus" -> {
                        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
                        nm.cancel(statusNotifId)
                        result.success(true)
                    }
                    else -> result.notImplemented()
                }
            }
    }

    private fun ensureChannels() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            val liveCh = NotificationChannel(
                progressChannelId,
                "Progreso EK10 en vivo",
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = "Muestra progreso de auditoría y latencia de Aryve en la barra de estado"
            }
            val alertCh = NotificationChannel(
                alertChannelId,
                "Alertas críticas EK10",
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = "Alertas de Circuit Breaker y saturación de red"
            }
            nm.createNotificationChannel(liveCh)
            nm.createNotificationChannel(alertCh)
        }
    }

    private fun showNotification(
        title: String,
        body: String,
        progress: Int,
        max: Int,
        ongoing: Boolean,
        alert: Boolean
    ) {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val intent = Intent(this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_SINGLE_TOP or Intent.FLAG_ACTIVITY_CLEAR_TOP
        }
        val piFlags = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        } else {
            PendingIntent.FLAG_UPDATE_CURRENT
        }
        val pendingIntent = PendingIntent.getActivity(this, 0, intent, piFlags)

        val channelId = if (alert) alertChannelId else progressChannelId
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, channelId)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }

        builder
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentTitle(title)
            .setContentText(body)
            .setContentIntent(pendingIntent)
            .setOngoing(ongoing)
            .setOnlyAlertOnce(!alert)

        if (max > 0) {
            builder.setProgress(max, progress.coerceIn(0, max), false)
        }

        nm.notify(if (alert) alertNotifId else statusNotifId, builder.build())
    }
}
