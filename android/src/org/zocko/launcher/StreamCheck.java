package org.zocko.launcher;

import java.net.URL;
import java.util.concurrent.atomic.AtomicBoolean;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONArray;

/** Explicit fixed-destination HTTP response check. Never a ping or packet loss measurement. */
final class StreamCheck {
    private static final AtomicBoolean busy = new AtomicBoolean();

    static boolean run(MainActivity host) {
        if (!busy.compareAndSet(false, true)) return false;
        new Thread(() -> {
            JSONArray results = new JSONArray();
            try {
                for (int i = 0; i < 6 && !host.isDestroyed(); i++) {
                    HttpsURLConnection c = null;
                    long ms = -1;
                    try {
                        c = (HttpsURLConnection) new URL("https://www.xbox.com/").openConnection();
                        c.setRequestMethod("HEAD");
                        c.setInstanceFollowRedirects(false);
                        c.setUseCaches(false);
                        c.setConnectTimeout(2500);
                        c.setReadTimeout(2500);
                        long start = System.nanoTime();
                        int response = c.getResponseCode();
                        if (response >= 200 && response < 400) ms = (System.nanoTime() - start) / 1000000;
                    } catch (Exception ignore) { /* Unreachable or no suitable response */ }
                    finally { if (c != null) c.disconnect(); }
                    results.put(ms);
                }
            } finally {
                busy.set(false);
                host.runOnUiThread(() -> host.probeResult(results));
            }
        }, "ZockoStreamCheck").start();
        return true;
    }
}
