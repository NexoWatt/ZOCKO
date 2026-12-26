package org.zocko.launcher;

import android.app.ProgressDialog;
import android.view.WindowManager;
import android.os.SystemClock;
import java.io.*;

/** Single activity-owned progress UI. The data copy and cancellation run on the worker. */
final class Transfer implements GameIO.Progress {
    private final MainActivity host;
    private final String label;
    private ProgressDialog dialog;
    private volatile boolean cancelled;
    private long next;
    Transfer(MainActivity host,String label) {
        this.host=host;
        this.label=label;
        host.runOnUiThread(()->{
            if(host.isDestroyed()||host.isFinishing())return;
            dialog=new ProgressDialog(host);
            dialog.setTitle(label);
            dialog.setMessage("Speicher wird geprüft …");
            dialog.setCanceledOnTouchOutside(false);
            dialog.setOnCancelListener(d->cancelled=true);
            dialog.setButton(ProgressDialog.BUTTON_NEGATIVE,"Abbrechen",(d,w)->cancelled=true);
            dialog.show();
            dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        });
    }
    public void bytes(long n) throws IOException {
        long now=SystemClock.uptimeMillis();
        if(cancelled||host.isDestroyed()||host.isFinishing())throw new IOException("Vorgang abgebrochen.");
        if(now<next)return;
        next=now+350;
        host.runOnUiThread(()->{
            if(dialog!=null&&dialog.isShowing())dialog.setMessage((n/GameIO.MIB)+" MiB verarbeitet");
        });
    }
    void close() {
        host.runOnUiThread(()->{if(dialog!=null&&!host.isDestroyed())dialog.dismiss();dialog=null;});
    }
}
