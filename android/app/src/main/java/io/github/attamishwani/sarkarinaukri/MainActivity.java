package io.github.attamishwani.sarkarinaukri;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;

import com.google.androidbrowserhelper.trusted.LauncherActivity;

/** Asks once for permission to show new-job notifications, then opens the jobs list full screen. */
public class MainActivity extends Activity {
    private static final int ASK = 7;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        boolean asked = getPreferences(MODE_PRIVATE).getBoolean("asked", false);
        if (Build.VERSION.SDK_INT >= 33 && !asked
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            getPreferences(MODE_PRIVATE).edit().putBoolean("asked", true).apply();
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, ASK);
        } else {
            openJobs();
        }
    }

    @Override public void onRequestPermissionsResult(int code, String[] perms, int[] results) {
        super.onRequestPermissionsResult(code, perms, results);
        openJobs();
    }

    private void openJobs() {
        Intent i = new Intent(this, LauncherActivity.class);
        String url = getString(R.string.start_url);
        if ("OPEN_JOBS".equals(getIntent().getAction())) url += "&from=notification";
        i.setData(Uri.parse(url));
        startActivity(i);
        overridePendingTransition(0, 0);
        finish();
    }
}
