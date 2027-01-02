package org.zocko.launcher;

import android.app.Activity;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Build;
import android.text.SpannableString;
import android.text.Spanned;
import android.text.style.RelativeSizeSpan;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.WebChromeClient;
import android.widget.Button;
import android.widget.LinearLayout;

/** The native return control is outside the site, page history and scrolling containers. */
abstract class WebScreen extends Activity {
    private int left = -1, right = -1;

    final int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }

    final LinearLayout body() {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setBackgroundColor(0xff0b0b11);
        if (Build.VERSION.SDK_INT >= 30) {
            // Reserve the actual system bars, cutout and keyboard on edge-to-edge displays.
            getWindow().setDecorFitsSystemWindows(false);
            layout.setOnApplyWindowInsetsListener((view, insets) -> {
                android.graphics.Insets safe = insets.getInsets(WindowInsets.Type.systemBars()
                        | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                view.setPadding(safe.left, safe.top, safe.right, safe.bottom);
                return WindowInsets.CONSUMED;
            });
        } else {
            layout.setFitsSystemWindows(true);
        }
        setContentView(layout);
        return layout;
    }

    final LinearLayout toolbar(LinearLayout layout) {
        LinearLayout bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setBackgroundColor(0xff141e2e);
        layout.addView(bar, -1, dp(52));
        Button home = new Button(this);
        home.setAllCaps(false);
        home.setTypeface(Typeface.DEFAULT_BOLD);
        home.setTextColor(0xff0b1521);
        home.setSingleLine(false);
        home.setMaxLines(2);
        home.setIncludeFontPadding(false);
        home.setPadding(dp(4), 0, dp(4), 0);
        home.setAutoSizeTextTypeUniformWithConfiguration(10, 15, 1, TypedValue.COMPLEX_UNIT_DIP);
        String label = "‹ Zurück zu GALAXIO OS";
        SpannableString caption = new SpannableString(label + "\nL1 + R1 + Start   ·   F10");
        caption.setSpan(new RelativeSizeSpan(.78f), label.length() + 1, caption.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        home.setText(caption);
        home.setContentDescription("Zurück zu GALAXIO OS · F10 oder L1 + R1 + Start");
        home.setBackgroundTintList(new ColorStateList(
                new int[][]{{android.R.attr.state_pressed}, {android.R.attr.state_focused}, {}},
                new int[]{0xffa4c73a, Color.WHITE, 0xffdfff54}));
        home.setOnClickListener(v -> onBackPressed());
        bar.addView(home, dp(156), -1);
        return bar;
    }

    /** Do not mount a site-controlled view above the toolbar, including for video. */
    static final class InlineVideo extends WebChromeClient {
        @Override public void onShowCustomView(View view, CustomViewCallback callback) {
            callback.onCustomViewHidden();
        }
        @Override public void onShowCustomView(View view, int orientation, CustomViewCallback callback) {
            callback.onCustomViewHidden();
        }
    }

    @Override public void onBackPressed() {
        finish();
        overridePendingTransition(0, 0);
    }

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        int key = event.getKeyCode(), id = event.getDeviceId();
        boolean down = event.getAction() == KeyEvent.ACTION_DOWN;
        boolean first = down && event.getRepeatCount() == 0;
        if (key == KeyEvent.KEYCODE_BUTTON_L1) left = down ? id : -1;
        if (key == KeyEvent.KEYCODE_BUTTON_R1) right = down ? id : -1;
        // Intercept before the focused page. Normal game controls still reach the stream.
        if (key == KeyEvent.KEYCODE_BACK || key == KeyEvent.KEYCODE_F10
                || (key == KeyEvent.KEYCODE_BUTTON_START && id >= 0 && left == id && right == id)) {
            if (first) onBackPressed();
            return true;
        }
        return pageKey(event);
    }

    boolean pageKey(KeyEvent event) { return super.dispatchKeyEvent(event); }

    @Override public void onWindowFocusChanged(boolean focused) {
        super.onWindowFocusChanged(focused);
        if (!focused) left = right = -1;
    }
}
