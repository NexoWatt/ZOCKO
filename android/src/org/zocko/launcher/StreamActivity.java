package org.zocko.launcher;

import android.content.Intent;
import android.graphics.Color;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.net.URI;

/** Separate, non-exported screen. It has no native JS bridge and launches no intents. */
public final class StreamActivity extends WebScreen {
    private WebView web;
    private TextView site;
    private LinearLayout tools;
    private Button exit, expand;
    private boolean eligible, fullscreen, automatic = true;
    private boolean resumed, directStick;
    private static final int FILL = ViewGroup.LayoutParams.MATCH_PARENT;

    static boolean open(MainActivity host, String url, boolean pc, String kind) {
        URI u = StreamPolicy.parse(url);
        if (u == null || (pc && !StreamPolicy.pcOrigin(u))) return false;
        host.runOnUiThread(() -> {
            if (host.canUpdate()) { host.startActivity(new Intent(host, StreamActivity.class)
                    .putExtra("site", url).putExtra("pc", pc).putExtra("kind", kind)); host.overridePendingTransition(0,0); }
        });
        return true;
    }

    private Button button(String text, View.OnClickListener click) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setTextSize(21);
        b.setPadding(0, 0, 0, 0);
        b.setTextColor(Color.WHITE);
        b.setSingleLine(true);
        b.setBackgroundResource(android.R.drawable.list_selector_background);
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setOnClickListener(click);
        return b;
    }

    private void note(String text) {
        Toast.makeText(this, text, Toast.LENGTH_LONG).show();
    }

    @SuppressWarnings("deprecation")
    private void systemBars(boolean hide) {
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController control = getWindow().getInsetsController();
            if (control == null) return;
            if (hide) {
                control.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
                control.hide(WindowInsets.Type.systemBars());
            } else {
                control.show(WindowInsets.Type.systemBars());
                control.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_BARS_BY_SWIPE);
            }
        } else {
            getWindow().getDecorView().setSystemUiVisibility(hide
                    ? View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN
                        | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION : View.SYSTEM_UI_FLAG_VISIBLE);
        }
    }

    private void updateStickDispatch() {
        // Android normally batches axis changes until a frame callback.
        // Only request immediate joystick motion for a focused game. Leave
        // touch scrolling, mouse input and button dispatch to the WebView.
        if (Build.VERSION.SDK_INT < 30 || web == null || !web.isAttachedToWindow()) return;
        boolean direct = fullscreen && resumed && web.hasWindowFocus() && web.isFocused();
        if (direct == directStick) return;
        web.requestUnbufferedDispatch(direct ? InputDevice.SOURCE_CLASS_JOYSTICK
                : InputDevice.SOURCE_CLASS_NONE);
        directStick = direct;
    }

    private void gamingPage(boolean trusted) {
        eligible = trusted;
        expand.setVisibility(trusted ? View.VISIBLE : View.GONE);
        boolean hide = trusted && automatic;
        if (hide == fullscreen) return;
        fullscreen = hide;
        tools.setVisibility(hide ? View.GONE : View.VISIBLE);
        exit.setVisibility(hide ? View.VISIBLE : View.GONE);
        systemBars(hide);
        if (web != null) web.requestFocus();
        updateStickDispatch();
    }

    private void toggle() {
        if (!eligible) return;
        automatic = !automatic;
        gamingPage(true);
    }

    @Override boolean pageKey(KeyEvent event) {
        int key = event.getKeyCode();
        if (eligible && (key == KeyEvent.KEYCODE_F11 || key == KeyEvent.KEYCODE_BUTTON_MODE
                || key == KeyEvent.KEYCODE_GUIDE)) {
            if (event.getAction() == KeyEvent.ACTION_DOWN && event.getRepeatCount() == 0) {
                if (key == KeyEvent.KEYCODE_F11) toggle();
                else onBackPressed();
            }
            return true;
        }
        return super.pageKey(event);
    }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (focused && fullscreen) systemBars(true);
        updateStickDispatch();
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        final URI entry = StreamPolicy.parse(getIntent().getStringExtra("site"));
        final boolean pc = getIntent().getBooleanExtra("pc", false);
        final String kind = pc ? "" : getIntent().getStringExtra("kind");
        if (entry == null || (pc && !StreamPolicy.pcOrigin(entry))) { finish(); return; }
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        LinearLayout layout = body();
        tools = toolbar(layout);
        site = new TextView(this);
        site.setTextColor(Color.WHITE);
        site.setTextSize(13);
        site.setSingleLine(true);
        site.setEllipsize(android.text.TextUtils.TruncateAt.START);
        site.setTextDirection(View.TEXT_DIRECTION_LTR);
        site.setText(entry.getRawAuthority());
        site.setPadding(dp(8), 0, dp(4), 0);
        tools.addView(site, new LinearLayout.LayoutParams(0, -2, 1));
        Button previous = button("←", v -> { if (web != null && web.canGoBack()) web.goBack(); });
        previous.setContentDescription("Vorherige Webseite");
        tools.addView(previous, dp(48), -1);
        Button next = button("→", v -> { if (web != null && web.canGoForward()) web.goForward(); });
        next.setContentDescription("Nächste Webseite");
        tools.addView(next, dp(48), -1);
        Button reload = button("↻", v -> { if (web != null) web.reload(); });
        reload.setContentDescription("Seite neu laden");
        tools.addView(reload, dp(48), -1);
        expand = button("⛶", v -> toggle());
        expand.setContentDescription("Vollbild · F11");
        expand.setVisibility(View.GONE);
        tools.addView(expand, dp(44), -1);
        FrameLayout player = new FrameLayout(this);
        layout.addView(player, new LinearLayout.LayoutParams(FILL, 0, 1));
        web = new WebView(this);
        web.setOnFocusChangeListener((view, focused) -> updateStickDispatch());
        player.addView(web, FILL, FILL);
        // This touch target belongs to ZOCKO, outside the WebView and its DOM.
        exit = button("‹ GALAXIO", v -> onBackPressed());
        exit.setTextSize(13);
        exit.setFocusable(false);
        exit.setBackgroundColor(0xa0111926);
        exit.setContentDescription("Zurück zu GALAXIO OS · Halten für die Navigationsleiste");
        exit.setOnLongClickListener(v -> { toggle(); return true; });
        exit.setVisibility(View.GONE);
        player.addView(exit, new FrameLayout.LayoutParams(dp(92), dp(48), Gravity.START | Gravity.TOP));
        WebSettings s = web.getSettings();
        s.setAllowContentAccess(false);
        s.setAllowFileAccess(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setGeolocationEnabled(false);
        s.setJavaScriptCanOpenWindowsAutomatically(false);
        s.setSupportMultipleWindows(false);
        s.setMediaPlaybackRequiresUserGesture(false);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false);
        web.setDownloadListener((url, agent, disposition, mime, size) -> note("Downloads und App-Installationen sind hier gesperrt."));
        web.setWebViewClient(new WebViewClient() {
            private boolean committed, failed;

            private void visible(WebView w, String url) {
                URI current = StreamPolicy.parse(w.getUrl());
                URI target = StreamPolicy.parse(url);
                if (current != null) site.setText(current.getRawAuthority());
                gamingPage(committed && !failed && current != null && current.equals(target)
                        && StreamPolicy.fullscreen(kind, entry, current));
            }

            private boolean allowed(String url) {
                URI to = StreamPolicy.parse(url);
                return to != null && (!pc || StreamPolicy.sameOrigin(entry, to));
            }
            @Override public boolean shouldOverrideUrlLoading(WebView w, WebResourceRequest r) {
                if (!r.isForMainFrame()) return !"https".equals(r.getUrl().getScheme());
                if (allowed(r.getUrl().toString())) {
                    if (!StreamPolicy.fullscreen(kind, entry, StreamPolicy.parse(r.getUrl().toString())))
                        gamingPage(false);
                    return false;
                }
                note("Dieser Link ist in GALAXIO OS nicht verfügbar.");
                return true;
            }
            @Override public void onPageStarted(WebView w, String url, android.graphics.Bitmap image) {
                committed = failed = false;
                gamingPage(false);
                if (!allowed(url)) { w.stopLoading(); finish(); return; }
                site.setText(URI.create(url).getRawAuthority());
            }
            @Override public void onPageCommitVisible(WebView w, String url) {
                committed = true;
                visible(w, url);
            }
            @Override public void doUpdateVisitedHistory(WebView w, String url, boolean reload) {
                visible(w, url);
            }
            @Override public void onReceivedHttpError(WebView w, WebResourceRequest req, WebResourceResponse error) {
                if (req.isForMainFrame()) { failed = true; gamingPage(false); }
            }
            @Override public void onReceivedError(WebView w, WebResourceRequest req, WebResourceError error) {
                if (req.isForMainFrame()) {
                    failed = true;
                    gamingPage(false);
                    note("Seite nicht erreichbar. Prüfe Verbindung, Adresse und Zertifikat.");
                }
            }
            @Override public boolean onRenderProcessGone(WebView w, RenderProcessGoneDetail d) {
                destroyWeb(); finish(); return true;
            }
        });
        web.setWebChromeClient(new InlineVideo());
        web.requestFocus();
        web.loadUrl(entry.toString());
    }

    private void destroyWeb() {
        if (web == null) return;
        ((ViewGroup)web.getParent()).removeView(web);
        web.destroy();
        web = null;
    }

    @Override protected void onPause() {
        resumed = false;
        updateStickDispatch();
        if (web != null) web.onPause();
        super.onPause();
    }

    @Override protected void onResume() {
        super.onResume();
        if (web != null) web.onResume();
        resumed = true;
        updateStickDispatch();
    }

    @Override protected void onDestroy() { destroyWeb(); super.onDestroy(); }
}
