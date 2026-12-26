package org.zocko.launcher;

import android.app.Activity;
import android.os.Build;
import android.os.Bundle;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

/** An offline, single-document UI. Nothing from an incoming Intent is loaded. */
public final class MainActivity extends Activity {
    private static final String INDEX = "https://appassets.androidplatform.net/index.html";
    private WebView ui;
    private boolean ready;
    private boolean resumed;
    private String heldAxis;
    private String lastDirection;
    private long directionTime;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        ui = new WebView(this);
        ui.setBackgroundColor(0xff0b0b11);
        ui.setOverScrollMode(View.OVER_SCROLL_NEVER);
        ui.setHorizontalScrollBarEnabled(false);
        ui.setVerticalScrollBarEnabled(false);

        WebSettings settings = ui.getSettings();
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setBlockNetworkLoads(true);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        settings.setSupportMultipleWindows(false);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setGeolocationEnabled(false);
        settings.setDomStorageEnabled(true);
        settings.setJavaScriptEnabled(true);

        ui.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                // Native launches leave the WebView. Never navigate this document.
                return true;
            }

            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest r) {
                return new WebResourceResponse("text/plain", "UTF-8", 403, "Blocked",
                        null, new ByteArrayInputStream(new byte[0]));
            }

            @Override public void onPageFinished(WebView v, String url) {
                ready = true; // Only the app-supplied offline document is allowed.
                if (ready && resumed) notifyResume();
            }

            @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail detail) {
                ready = false;
                detach();
                finish();
                return true;
            }
        });
        ui.addJavascriptInterface(new Pad(this), "Pad");
        setContentView(ui);
        immersive();
        // The entire UI, including fonts, ships in one document. Never request it over HTTPS.
        try (InputStream stream = getAssets().open("index.html");
             ByteArrayOutputStream bytes = new ByteArrayOutputStream()) {
            byte[] buf = new byte[8192];
            int len;
            while ((len = stream.read(buf)) != -1) bytes.write(buf, 0, len);
            String html = new String(bytes.toByteArray(), StandardCharsets.UTF_8);
            ui.loadDataWithBaseURL(INDEX, html, "text/html", "UTF-8", INDEX);
        } catch (IOException missingAsset) {
            finish();
        }
    }

    private void immersive() {
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController c = getWindow().getInsetsController();
            if (c != null) {
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                c.hide(WindowInsets.Type.systemBars());
            }
        } else {
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY |
                    View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION |
                    View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN |
                    View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused) immersive();
    }

    private void notifyResume() {
        if (ready && ui != null) ui.evaluateJavascript("window.padResume && window.padResume()", null);
    }

    @Override protected void onResume() {
        super.onResume();
        resumed = true;
        if (ui != null) ui.onResume();
        notifyResume();
    }

    @Override protected void onPause() {
        resumed = false;
        heldAxis = null;
        lastDirection = null;
        if (ui != null) ui.onPause();
        super.onPause();
    }

    private void detach() {
        if (ui == null) return;
        if (ui.getParent() instanceof ViewGroup) ((ViewGroup)ui.getParent()).removeView(ui);
        ui.destroy();
        ui = null;
    }

    @Override protected void onDestroy() {
        detach();
        super.onDestroy();
    }

    // Only the constant tokens below ever enter the JS source.
    private void send(String key) {
        if (!ready || !resumed || ui == null) return;
        ui.evaluateJavascript("window.padKey && window.padKey('" + key + "')", null);
    }

    @Override public void onBackPressed() {
        if (ready) send("b");
        else finish();
    }

    private void direction(String key, long time) {
        // Some controllers emit both a HAT motion and a D-pad key for the same press.
        if (key.equals(lastDirection) && Math.abs(time - directionTime) < 55) return;
        lastDirection = key;
        directionTime = time;
        send(key);
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        int code = event.getKeyCode();
        boolean pad = event.isFromSource(InputDevice.SOURCE_DPAD)
                || event.isFromSource(InputDevice.SOURCE_GAMEPAD)
                || event.isFromSource(InputDevice.SOURCE_JOYSTICK);
        String key;
        boolean arrow = false;
        switch (code) {
            case KeyEvent.KEYCODE_DPAD_UP: key = "up"; arrow = true; break;
            case KeyEvent.KEYCODE_DPAD_DOWN: key = "down"; arrow = true; break;
            case KeyEvent.KEYCODE_DPAD_LEFT: key = "left"; arrow = true; break;
            case KeyEvent.KEYCODE_DPAD_RIGHT: key = "right"; arrow = true; break;
            case KeyEvent.KEYCODE_DPAD_CENTER:
            case KeyEvent.KEYCODE_BUTTON_A: key = "a"; break;
            case KeyEvent.KEYCODE_BACK:
            case KeyEvent.KEYCODE_BUTTON_B: key = "b"; break;
            case KeyEvent.KEYCODE_BUTTON_X: key = "x"; break;
            case KeyEvent.KEYCODE_BUTTON_Y: key = "y"; break;
            case KeyEvent.KEYCODE_BUTTON_L1: key = "l"; break;
            case KeyEvent.KEYCODE_BUTTON_R1: key = "r"; break;
            case KeyEvent.KEYCODE_BUTTON_START: key = "start"; break;
            case KeyEvent.KEYCODE_BUTTON_SELECT: key = "select"; break;
            default: return super.dispatchKeyEvent(event);
        }
        if (arrow && !pad && event.isFromSource(InputDevice.SOURCE_KEYBOARD))
            return super.dispatchKeyEvent(event);
        if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0) {
            if (arrow) direction(key, event.getEventTime());
            else if (code == KeyEvent.KEYCODE_BACK) onBackPressed();
            else send(key);
        }
        return true;
    }

    @Override public boolean dispatchGenericMotionEvent(MotionEvent e) {
        if (!e.isFromSource(InputDevice.SOURCE_JOYSTICK) || e.getActionMasked() != MotionEvent.ACTION_MOVE)
            return super.dispatchGenericMotionEvent(e);
        float x = e.getAxisValue(MotionEvent.AXIS_HAT_X);
        float y = e.getAxisValue(MotionEvent.AXIS_HAT_Y);
        if (x == 0 && y == 0) {
            x = e.getAxisValue(MotionEvent.AXIS_X);
            y = e.getAxisValue(MotionEvent.AXIS_Y);
        }
        float magnitude = Math.max(Math.abs(x), Math.abs(y));
        if (magnitude < 0.30f) heldAxis = null;
        if (magnitude > 0.60f) {
            String key = Math.abs(x) > Math.abs(y)
                    ? (x < 0 ? "left" : "right") : (y < 0 ? "up" : "down");
            if (!key.equals(heldAxis)) {
                heldAxis = key;
                direction(key, e.getEventTime());
            }
        }
        return true;
    }
}
