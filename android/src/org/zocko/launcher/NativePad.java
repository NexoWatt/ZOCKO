package org.zocko.launcher;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.util.SparseIntArray;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;

/** Player one. Digital button numbers and axes match the libretro ABI. */
final class NativePad extends View {
    private static final int LEFT_STICK = 16, RIGHT_STICK = 17, DPAD = 18;
    private static final String[] PS = {"×","□","SELECT","START","▲","▼","◀","▶","○","△","L1","R1","L2","R2","L3","R3"};
    private static final String[] N64 = {"A","B","","START","▲","▼","◀","▶","","","L","R","Z","","",""};
    private final String[] labels;
    private final Paint ink = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final float[] x = new float[19], y = new float[19];
    private final SparseIntArray drags = new SparseIntArray();
    private final int[] physical = new int[4], touch = new int[4];
    private int buttons, hats, fingers;
    private float unit;
    private boolean shown = true;
    private final boolean n64;

    NativePad(Context context, boolean n64) {
        super(context);
        this.n64 = n64;
        labels = n64 ? N64 : PS;
        ink.setTextAlign(Paint.Align.CENTER);
        ink.setTypeface(Typeface.DEFAULT_BOLD);
        setFocusable(false);
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    synchronized int sample(int[] out) {
        for (int i = 0; i < 4; i++) out[i] = touch[i] != 0 ? touch[i] : physical[i];
        return fingers | buttons | hats;
    }

    synchronized void clear() {
        drags.clear();
        buttons = fingers = hats = 0;
        for (int i = 0; i < 4; i++) physical[i] = touch[i] = 0;
        invalidate();
    }

    boolean showing() { return shown; }
    boolean menuChord() { return (buttons & 12) == 12; }
    void toggle() { clear(); shown = !shown; }

    private int map(int code) {
        switch (code) {
            case KeyEvent.KEYCODE_BUTTON_A: case KeyEvent.KEYCODE_Z: case KeyEvent.KEYCODE_DPAD_CENTER: return 0;
            case KeyEvent.KEYCODE_BUTTON_X: case KeyEvent.KEYCODE_A: return 1;
            case KeyEvent.KEYCODE_BUTTON_SELECT: case KeyEvent.KEYCODE_SPACE: return 2;
            case KeyEvent.KEYCODE_BUTTON_START: case KeyEvent.KEYCODE_ENTER: return 3;
            case KeyEvent.KEYCODE_DPAD_UP: return 4;
            case KeyEvent.KEYCODE_DPAD_DOWN: return 5;
            case KeyEvent.KEYCODE_DPAD_LEFT: return 6;
            case KeyEvent.KEYCODE_DPAD_RIGHT: return 7;
            case KeyEvent.KEYCODE_BUTTON_B: case KeyEvent.KEYCODE_X: return n64 ? 1 : 8;
            case KeyEvent.KEYCODE_BUTTON_Y: case KeyEvent.KEYCODE_S: return 9;
            case KeyEvent.KEYCODE_BUTTON_L1: case KeyEvent.KEYCODE_Q: return 10;
            case KeyEvent.KEYCODE_BUTTON_R1: case KeyEvent.KEYCODE_E: return 11;
            case KeyEvent.KEYCODE_BUTTON_L2: return 12;
            case KeyEvent.KEYCODE_BUTTON_R2: return 13;
            case KeyEvent.KEYCODE_BUTTON_THUMBL: return 14;
            case KeyEvent.KEYCODE_BUTTON_THUMBR: return 15;
            default: return -1;
        }
    }

    synchronized boolean key(KeyEvent event) {
        int position = map(event.getKeyCode());
        if (position < 0) return false;
        int bit = 1 << position;
        if (event.getAction() == KeyEvent.ACTION_DOWN) buttons |= bit;
        else buttons &= ~bit;
        if (shown) invalidate();
        return true;
    }

    private static int axis(float value) {
        float magnitude = Math.abs(value);
        return magnitude <= .14f ? 0 : Math.round(Math.copySign(
                Math.min(1f, (magnitude - .14f) / .86f) * 32767, value));
    }

    synchronized boolean motion(MotionEvent event) {
        if (!event.isFromSource(InputDevice.SOURCE_JOYSTICK)) return false;
        physical[0] = axis(event.getAxisValue(MotionEvent.AXIS_X));
        physical[1] = axis(event.getAxisValue(MotionEvent.AXIS_Y));
        InputDevice device = event.getDevice();
        boolean rz = device != null && device.getMotionRange(MotionEvent.AXIS_Z, event.getSource()) != null;
        physical[2] = axis(event.getAxisValue(rz ? MotionEvent.AXIS_Z : MotionEvent.AXIS_RX));
        physical[3] = axis(event.getAxisValue(rz ? MotionEvent.AXIS_RZ : MotionEvent.AXIS_RY));
        float dx = event.getAxisValue(MotionEvent.AXIS_HAT_X);
        float dy = event.getAxisValue(MotionEvent.AXIS_HAT_Y);
        hats = direction(dx, dy);
        if (Math.max(event.getAxisValue(MotionEvent.AXIS_LTRIGGER), event.getAxisValue(MotionEvent.AXIS_BRAKE)) > .42f)
            hats |= 1 << 12;
        if (Math.max(event.getAxisValue(MotionEvent.AXIS_RTRIGGER), event.getAxisValue(MotionEvent.AXIS_GAS)) > .42f)
            hats |= 1 << 13;
        if (shown) invalidate();
        return true;
    }

    private void place(int id, float cx, float cy) { x[id] = cx; y[id] = cy; }

    @Override protected void onSizeChanged(int width, int height, int oldWidth, int oldHeight) {
        unit = Math.min(width / 17f, height / 8.2f);
        float u = unit, left = 2.15f * u, right = width - left, middle = height * .56f;
        place(10, u, .88f * u); place(11, width - u, .88f * u);
        place(12, 2.68f * u, .88f * u); place(13, width - 2.68f * u, .88f * u);
        place(14, 4.36f * u, .88f * u); place(15, width - 4.36f * u, .88f * u);
        place(2, width / 2f - 1.15f * u, height - .8f * u);
        place(3, width / 2f + (n64 ? 0 : 1.15f * u), height - .8f * u);
        float low = height - 1.5f * u;
        place(LEFT_STICK, n64 ? left : 4.65f * u, n64 ? middle : low);
        place(RIGHT_STICK, width - 4.65f * u, low);
        float dx = n64 ? 4.65f * u : left, dy = n64 ? low : middle;
        place(DPAD, dx, dy);
        float gap = n64 ? .86f * u : 1.17f * u;
        place(4, dx, dy - gap); place(5, dx, dy + gap);
        place(6, dx - gap, dy); place(7, dx + gap, dy);
        place(0, n64 ? right + .48f * u : right, middle + (n64 ? .5f : 1.22f) * u);
        place(1, right - (n64 ? .82f : 1.22f) * u, middle - (n64 ? .46f * u : 0));
        place(8, right + 1.22f * u, middle); place(9, right, middle - 1.22f * u);
        clear();
    }

    private static int direction(float dx, float dy) {
        return (dx < -.32f ? 1 << 6 : dx > .32f ? 1 << 7 : 0)
             | (dy < -.32f ? 1 << 4 : dy > .32f ? 1 << 5 : 0);
    }

    private int hit(float px, float py) {
        float nearest = .88f * unit;
        int best = -1;
        for (int i = 0; i < 16; i++) {
            if (labels[i].isEmpty()) continue;
            float distance = (float)Math.hypot(px - x[i], py - y[i]);
            if (distance < nearest) { best = i; nearest = distance; }
        }
        if (best >= 0) return best >= 4 && best <= 7 ? DPAD : best;
        for (int i = LEFT_STICK; i <= DPAD; i++)
            if (Math.hypot(px - x[i], py - y[i]) < unit * 1.38f) return i;
        return -1;
    }

    @Override public synchronized boolean onTouchEvent(MotionEvent event) {
        if (!shown || unit == 0) return false;
        int action = event.getActionMasked(), index = event.getActionIndex();
        if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN) {
            int target = hit(event.getX(index), event.getY(index));
            if (target >= LEFT_STICK) drags.put(event.getPointerId(index), target);
        }
        fingers = 0;
        for (int i = 0; i < 4; i++) touch[i] = 0;
        if (action == MotionEvent.ACTION_CANCEL || action == MotionEvent.ACTION_UP) drags.clear();
        else for (int i = 0; i < event.getPointerCount(); i++) {
            int pointer = event.getPointerId(i);
            if (i == index && action == MotionEvent.ACTION_POINTER_UP) { drags.delete(pointer); continue; }
            float px = event.getX(i), py = event.getY(i);
            int id = drags.get(pointer, hit(px, py));
            if (id < 0) continue;
            float dx = (px - x[id]) / unit, dy = (py - y[id]) / unit;
            if (id == DPAD) fingers |= direction(dx, dy);
            else if (id == LEFT_STICK || id == RIGHT_STICK) {
                int offset = id == LEFT_STICK ? 0 : 2;
                touch[offset] = axis(dx); touch[offset + 1] = axis(dy);
            } else fingers |= 1 << id;
        }
        invalidate();
        return true;
    }

    @Override protected void onDraw(Canvas canvas) {
        if (!shown) return;
        float u = unit;
        for (int i = 0; i < 16; i++) {
            if (labels[i].isEmpty()) continue;
            boolean held = ((fingers | buttons | hats) & (1 << i)) != 0;
            float radius = i >= 4 && i <= 7 ? (n64 ? .39f : .52f) * u : .61f * u;
            ink.setColor(held ? 0xeff1ff81 : 0x97202a40);
            if (i == 2 || i == 3)
                canvas.drawRoundRect(x[i] - u, y[i] - .44f * u, x[i] + u, y[i] + .44f * u, u, u, ink);
            else canvas.drawCircle(x[i], y[i], radius, ink);
            ink.setColor(held ? 0xff12200b : i == 0 ? 0xffe0ff62 : 0xf0f0f3ff);
            ink.setTextSize((labels[i].length() > 2 ? .27f : i >= 10 ? .38f : .5f) * u);
            canvas.drawText(labels[i], x[i], y[i] - (ink.ascent() + ink.descent()) / 2f, ink);
        }
        for (int i = LEFT_STICK; i <= RIGHT_STICK; i++) {
            int offset = i == LEFT_STICK ? 0 : 2;
            ink.setColor(0x93202a40);
            canvas.drawCircle(x[i], y[i], u * 1.13f, ink);
            float dx = (touch[offset] != 0 ? touch[offset] : physical[offset]) / 32767f;
            float dy = (touch[offset + 1] != 0 ? touch[offset + 1] : physical[offset + 1]) / 32767f;
            ink.setColor(0x9898a5bd);
            canvas.drawCircle(x[i] + dx * .58f * u, y[i] + dy * .58f * u, .55f * u, ink);
            ink.setTextSize(.34f * u);
            ink.setColor(0xfaf0f3ff);
            canvas.drawText(i == LEFT_STICK ? "L" : n64 ? "C" : "R", x[i] + dx * .58f * u,
                    y[i] + dy * .58f * u + .11f * u, ink);
        }
    }
}
