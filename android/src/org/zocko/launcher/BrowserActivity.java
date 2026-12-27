package org.zocko.launcher;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.net.http.SslError;
import android.os.Build;
import android.os.Bundle;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ServiceWorkerClient;
import android.webkit.ServiceWorkerController;
import android.webkit.SslErrorHandler;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Toast;

import java.io.ByteArrayInputStream;
import java.net.URI;

/** External websites never enter the launcher's WebView or receive its Pad bridge. */
public class BrowserActivity extends Activity {
    /** API 26/27 must keep WebViews in one process. Its separate view shares the WebView profile. */
    public static final class Legacy extends BrowserActivity {}
    static final int REQUEST = 39;
    private static boolean profileReady;
    private WebView web;
    private BrowserDownloads downloads;
    private Button address, back, forward;
    private String current;
    private boolean left, right, chord;

    static boolean open(MainActivity host, String url) {
        URI entry = BrowserPolicy.parse(url);
        if (entry == null) return false;
        host.runOnUiThread(() -> {
            if (!host.canUpdate()) return;
            Class<?> screen = Build.VERSION.SDK_INT >= 28 ? BrowserActivity.class : Legacy.class;
            host.startActivityForResult(new Intent(host, screen).putExtra("site", entry.toASCIIString()), REQUEST);
            host.overridePendingTransition(0, 0);
        });
        return true;
    }

    private static WebResourceResponse intercept(WebResourceRequest request) {
        if (BrowserPolicy.parse(request.getUrl().toString()) != null) return null;
        return new WebResourceResponse("text/plain", "UTF-8", 403, "Blocked", null,
                new ByteArrayInputStream(new byte[0]));
    }

    private static void prepareProfile() {
        if (Build.VERSION.SDK_INT < 28 || profileReady) return;
        WebView.setDataDirectorySuffix("browser");
        ServiceWorkerController workers = ServiceWorkerController.getInstance();
        workers.getServiceWorkerWebSettings().setAllowFileAccess(false);
        workers.getServiceWorkerWebSettings().setAllowContentAccess(false);
        workers.setServiceWorkerClient(new ServiceWorkerClient() {
            @Override public WebResourceResponse shouldInterceptRequest(WebResourceRequest request) {
                return intercept(request);
            }
        });
        profileReady = true;
    }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        URI entry = BrowserPolicy.parse(getIntent().getStringExtra("site"));
        if (entry == null || (this instanceof Legacy) != (Build.VERSION.SDK_INT < 28)) {
            finish();
            return;
        }
        prepareProfile();
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        LinearLayout tools = new LinearLayout(this);
        tools.setGravity(Gravity.CENTER_VERTICAL);
        tools.setBackgroundColor(0xff141e2e);
        layout.addView(tools, -1, dp(48));
        Button home = button("‹ ZOCKO", "Zurück zu ZOCKO · F10 oder L1 + R1 + Start", v -> leave());
        home.setTextColor(0xffdfff54);
        tools.addView(home, dp(88), -1);
        back = button("←", "Zurück · L1", v -> move(false));
        forward = button("→", "Vorwärts · R1", v -> move(true));
        tools.addView(back, dp(48), -1);
        tools.addView(forward, dp(48), -1);
        address = button("", "Adresse bearbeiten · Y", v -> edit());
        address.setTextDirection(View.TEXT_DIRECTION_LTR);
        address.setEllipsize(TextUtils.TruncateAt.START);
        address.setTextSize(14);
        tools.addView(address, new LinearLayout.LayoutParams(0, -1, 1));
        tools.addView(button("↻", "Neu laden · X", v -> reload()), dp(48), -1);
        web = new WebView(this);
        layout.addView(web, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(layout);
        WebSettings settings = web.getSettings();
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setAllowFileAccessFromFileURLs(false);
        settings.setAllowUniversalAccessFromFileURLs(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setGeolocationEnabled(false);
        settings.setSafeBrowsingEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(true);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setSupportMultipleWindows(false);
        settings.setDomStorageEnabled(true);
        settings.setJavaScriptEnabled(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);
        // No WebChromeClient, file chooser, JavaScript bridge or external intent handler.
        downloads = new BrowserDownloads(this);
        web.setDownloadListener(downloads::offer);
        web.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView w, WebResourceRequest request) {
                if (BrowserPolicy.parse(request.getUrl().toString()) != null) return false;
                if (request.isForMainFrame()) note("Diese Adresse ist im ZOCKO-Browser gesperrt.");
                return true;
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView w, WebResourceRequest request) {
                return intercept(request);
            }
            @Override public void onPageStarted(WebView w, String url, Bitmap image) {
                updateAddress(url);
            }
            @Override public void doUpdateVisitedHistory(WebView w, String url, boolean reload) {
                updateAddress(url);
            }
            @Override public void onPageFinished(WebView w, String url) {
                if (web != null && w.getUrl() != null) updateAddress(w.getUrl());
            }
            @Override public void onReceivedSslError(WebView w, SslErrorHandler handler, SslError error) {
                handler.cancel();
                note("Zertifikat ungültig. Verbindung abgebrochen.");
            }
            @Override public void onReceivedError(WebView w, WebResourceRequest r, WebResourceError error) {
                if (r.isForMainFrame()) note("Seite nicht erreichbar. Prüfe Adresse und Internetverbindung.");
            }
            @Override public boolean onRenderProcessGone(WebView w, RenderProcessGoneDetail detail) {
                destroyWeb();
                finish();
                return true;
            }
        });
        updateAddress(entry.toASCIIString());
        web.requestFocus();
        web.loadUrl(current);
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    private Button button(String text, String description, View.OnClickListener click) {
        Button b = new Button(this);
        b.setText(text);
        b.setContentDescription(description);
        b.setAllCaps(false);
        b.setSingleLine(true);
        b.setTextSize(text.length() == 1 ? 21 : 14);
        b.setTextColor(Color.WHITE);
        b.setPadding(dp(5), 0, dp(5), 0);
        b.setBackgroundResource(android.R.drawable.list_selector_background);
        b.setOnClickListener(click);
        return b;
    }

    private void updateAddress(String url) {
        if (web == null) return;
        URI site = BrowserPolicy.parse(url);
        if (site == null) {
            web.stopLoading();
            leave();
            return;
        }
        current = url;
        String origin = "https://" + site.getRawAuthority();
        address.setText(origin);
        address.setContentDescription("Adresse bearbeiten · " + origin);
        back.setEnabled(web.canGoBack());
        forward.setEnabled(web.canGoForward());
        back.setAlpha(back.isEnabled() ? 1f : .45f);
        forward.setAlpha(forward.isEnabled() ? 1f : .45f);
    }

    private void edit() {
        if (web == null || isFinishing()) return;
        EditText url = new EditText(this);
        url.setSingleLine(true);
        url.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        url.setImeOptions(EditorInfo.IME_ACTION_GO | EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        url.setTextDirection(View.TEXT_DIRECTION_LTR);
        url.setText(current);
        url.setSelectAllOnFocus(true);
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle("Webadresse").setView(url)
                .setNegativeButton("Abbrechen", null).setPositiveButton("Öffnen", null).show();
        Button go = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
        go.setOnClickListener(v -> {
            String input = url.getText().toString();
            if (!input.contains("://")) input = "https://" + input;
            URI site = BrowserPolicy.parse(input);
            if (site == null) { url.setError("Gültige HTTPS-Adresse eingeben"); return; }
            dialog.dismiss();
            if (web != null) web.loadUrl(site.toASCIIString());
        });
        url.setOnEditorActionListener((v, action, event) ->
                action == EditorInfo.IME_ACTION_GO && go.performClick());
        url.requestFocus();
    }

    private void note(String text) { Toast.makeText(this, text, Toast.LENGTH_SHORT).show(); }
    private void leave() { finish(); overridePendingTransition(0, 0); }
    private void reload() { if (web != null) web.reload(); }
    private void move(boolean next) {
        if (web != null && web.canGoBackOrForward(next ? 1 : -1)) web.goBackOrForward(next ? 1 : -1);
    }

    @Override public void onBackPressed() {
        if (web != null && web.canGoBack()) web.goBack();
        else leave();
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        int key = event.getKeyCode();
        boolean down = event.getAction() == KeyEvent.ACTION_DOWN;
        boolean first = down && event.getRepeatCount() == 0;
        switch (key) {
            case KeyEvent.KEYCODE_BUTTON_L1:
            case KeyEvent.KEYCODE_BUTTON_R1:
                if (key == KeyEvent.KEYCODE_BUTTON_L1) left = down;
                else right = down;
                if (left && right) chord = true;
                if (!down && !chord && !event.isCanceled()) move(key == KeyEvent.KEYCODE_BUTTON_R1);
                if (!left && !right) chord = false;
                return true;
            case KeyEvent.KEYCODE_BUTTON_START:
                if (first && left && right) leave();
                return true;
            case KeyEvent.KEYCODE_F10: if (first) leave(); return true;
            case KeyEvent.KEYCODE_ESCAPE:
            case KeyEvent.KEYCODE_BUTTON_B: if (first) onBackPressed(); return true;
            case KeyEvent.KEYCODE_F5:
            case KeyEvent.KEYCODE_BUTTON_X: if (first) reload(); return true;
            case KeyEvent.KEYCODE_BUTTON_Y: if (first) edit(); return true;
            default: return super.dispatchKeyEvent(event);
        }
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        if (request == BrowserDownloads.SAVE && downloads != null) downloads.result(result, data);
        else super.onActivityResult(request, result, data);
    }

    private void destroyWeb() {
        if (web == null) return;
        ((ViewGroup) web.getParent()).removeView(web);
        web.destroy();
        web = null;
    }
    @Override protected void onPause() {
        left = right = chord = false;
        if (web != null) web.onPause();
        super.onPause();
    }
    @Override protected void onResume() { super.onResume(); if (web != null) web.onResume(); }
    @Override protected void onDestroy() {
        if (downloads != null) downloads.close();
        destroyWeb();
        super.onDestroy();
    }
}
