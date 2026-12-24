package io.github.attamishwani.sarkarinaukri;

import android.app.Application;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.Context;
import android.content.SharedPreferences;
import android.os.Build;
import android.util.Log;

import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Creates the "New jobs" notification channel and keeps the phone subscribed to the alert topics it chose.
 * Topics: p_sindh, p_punjab ... or p_any for the province, and c_law, c_tech ... or c_any for the fields.
 * The job checker sends one message per province and field, so each phone only gets the alerts it asked for.
 */
public class App extends Application {
    public static final String CHANNEL = "new_jobs";
    static final String PREFS = "alerts";
    private static final List<String> KNOWN = Arrays.asList("any", "federal", "sindh", "punjab", "kpk", "balochistan", "ajkgb",
            "law", "tech", "forces", "edu", "health", "money", "eng", "gov");

    @Override public void onCreate() {
        super.onCreate();
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationChannel ch = new NotificationChannel(CHANNEL, getString(R.string.channel_name), NotificationManager.IMPORTANCE_DEFAULT);
            ch.setDescription(getString(R.string.channel_desc));
            getSystemService(NotificationManager.class).createNotificationChannel(ch);
        }
        resubscribe(this);
    }

    /** Join the topics saved earlier (everything, until the person makes a choice in the app). */
    static void resubscribe(Context ctx) {
        SharedPreferences sp = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        applyTopics(ctx, sp.getString("prov", "any"), sp.getString("cats", "any"));
    }

    /** Subscribe to the chosen province and fields and leave the topics chosen before. */
    static void applyTopics(Context ctx, String prov, String cats) {
        SharedPreferences sp = ctx.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        Set<String> want = new HashSet<>();
        String p = clean(prov);
        want.add("p_" + (p.isEmpty() ? "any" : p));
        for (String c : cats.split(",")) { String v = clean(c); if (!v.isEmpty()) want.add("c_" + v); }
        if (want.size() == 1) want.add("c_any");
        if (BuildConfig.DEBUG) want.add("debug_test");      // test builds also get the "send test alert" message
        Set<String> had = new HashSet<>(sp.getStringSet("topics", new HashSet<>()));
        sp.edit().putString("prov", prov).putString("cats", cats).putStringSet("topics", want).apply();
        if (!BuildConfig.HAS_FIREBASE) return;
        try {
            com.google.firebase.messaging.FirebaseMessaging fm = com.google.firebase.messaging.FirebaseMessaging.getInstance();
            fm.unsubscribeFromTopic("new_jobs");
            for (String t : had) if (!want.contains(t)) fm.unsubscribeFromTopic(t);
            for (String t : want) fm.subscribeToTopic(t).addOnCompleteListener(r -> Log.i("SarkariNaukri", "topic " + t + ": " + r.isSuccessful()));
        } catch (Exception e) { Log.w("SarkariNaukri", "Firebase not ready", e); }
    }

    private static String clean(String s) {
        String v = s == null ? "" : s.trim().toLowerCase().replaceAll("[^a-z]", "");
        return KNOWN.contains(v) ? v : "";
    }
}
