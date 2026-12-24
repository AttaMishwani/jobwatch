package io.github.attamishwani.sarkarinaukri;

import android.app.Activity;
import android.net.Uri;
import android.os.Bundle;
import android.widget.Toast;

/**
 * The app's page opens sarkarinaukri://prefs?p=sindh&c=law,tech when someone saves their choices.
 * This screen has no window: it updates the alert topics and closes at once.
 */
public class PrefsActivity extends Activity {
    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        Uri u = getIntent().getData();
        if (u != null && "prefs".equals(u.getHost())) {
            String p = u.getQueryParameter("p"), c = u.getQueryParameter("c");
            App.applyTopics(this, p == null ? "any" : p, c == null ? "any" : c);
            Toast.makeText(this, R.string.alerts_updated, Toast.LENGTH_SHORT).show();
        }
        finish();
    }
}
