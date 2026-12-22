package io.github.attamishwani.sarkarinaukri;

import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Intent;
import android.os.Build;

import androidx.core.app.NotificationCompat;

import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;

/** Shows the "new jobs" message when it arrives while the app is open (Android shows it itself otherwise). */
public class JobsMessagingService extends FirebaseMessagingService {
    @Override public void onMessageReceived(RemoteMessage msg) {
        RemoteMessage.Notification n = msg.getNotification();
        if (n == null) return;
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                != android.content.pm.PackageManager.PERMISSION_GRANTED) return;
        Intent open = new Intent(this, MainActivity.class).setAction("OPEN_JOBS").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        PendingIntent pi = PendingIntent.getActivity(this, 0, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        NotificationCompat.Builder b = new NotificationCompat.Builder(this, App.CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setColor(getColor(R.color.brand))
            .setContentTitle(n.getTitle())
            .setContentText(n.getBody())
            .setStyle(new NotificationCompat.BigTextStyle().bigText(n.getBody()))
            .setContentIntent(pi)
            .setAutoCancel(true);
        getSystemService(NotificationManager.class).notify(1, b.build());
    }

    @Override public void onNewToken(String token) {
        // Topic messages need no server-side token list; re-joining the topic is enough.
        if (BuildConfig.HAS_FIREBASE) com.google.firebase.messaging.FirebaseMessaging.getInstance().subscribeToTopic(App.TOPIC);
    }
}
