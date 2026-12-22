package io.github.attamishwani.sarkarinaukri;

import android.app.Application;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.os.Build;
import android.util.Log;

/** Creates the "New jobs" notification channel and joins the topic that the job checker sends to. */
public class App extends Application {
    public static final String CHANNEL = "new_jobs";
    public static final String TOPIC = "new_jobs";

    @Override public void onCreate() {
        super.onCreate();
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, getString(R.string.channel_name), NotificationManager.IMPORTANCE_DEFAULT);
            ch.setDescription(getString(R.string.channel_desc));
            getSystemService(NotificationManager.class).createNotificationChannel(ch);
        }
        if (BuildConfig.HAS_FIREBASE) {
            try {
                com.google.firebase.messaging.FirebaseMessaging.getInstance().subscribeToTopic(TOPIC)
                    .addOnCompleteListener(t -> Log.i("SarkariNaukri", "topic subscribed: " + t.isSuccessful()));
            } catch (Exception e) { Log.w("SarkariNaukri", "Firebase not ready", e); }
        }
    }
}
