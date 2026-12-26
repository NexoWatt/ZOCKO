package org.zocko.launcher;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.pm.LauncherApps;
import android.content.pm.ShortcutInfo;
import android.os.Bundle;
import android.widget.Toast;

/** Dedicated confirmation task. Incoming intents are never passed to the WebView. */
public final class PinGameActivity extends Activity {
    private AlertDialog dialog;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        LauncherApps.PinItemRequest pin = PcShortcuts.request(this, getIntent());
        if (pin == null) {
            finish();
            return;
        }
        try {
            ShortcutInfo info = pin.getShortcutInfo();
            String app = "winlator".equals(PcShortcuts.runtime(info)) ? "Winlator" : "GameNative";
            dialog = new AlertDialog.Builder(this, android.R.style.Theme_Material_Dialog_Alert)
                    .setTitle("Spiel zu ZOCKO hinzufügen?")
                    .setMessage("„" + PcShortcuts.label(info) + "“ über " + app
                            + " starten. Das Spiel bleibt in " + app + " installiert.")
                    .setNegativeButton("Abbrechen", (d, which) -> finish())
                    .setPositiveButton("Hinzufügen", (d, which) -> {
                        boolean added = PcShortcuts.accept(this, pin);
                        Toast.makeText(this, added ? "Verknüpfung in ZOCKO gespeichert."
                                : "Verknüpfung abgelaufen. Bitte erneut anfordern.", Toast.LENGTH_SHORT).show();
                        finish();
                    })
                    .setOnCancelListener(d -> finish()).show();
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setFilterTouchesWhenObscured(true);
        } catch (RuntimeException invalid) {
            finish();
        }
    }

    @Override protected void onDestroy() {
        if (dialog != null) dialog.dismiss();
        super.onDestroy();
    }
}
