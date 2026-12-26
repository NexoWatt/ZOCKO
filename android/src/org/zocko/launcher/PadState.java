package org.zocko.launcher;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.Map;

/** Track every physical source separately. Some controllers report both a key and an axis. */
final class PadState {
    interface Sink { void changed(int device, String key, boolean pressed); }
    interface AnalogSink { void changed(int device, float[] axes); }

    private final Map<Long, String> held = new HashMap<>();
    private final Map<Integer, float[]> pending = new HashMap<>();
    private final Sink sink;

    PadState(Sink listener) { sink = listener; }

    private long channel(int device, int control) {
        return ((long) device << 32) | (control & 0xffffffffL);
    }

    private boolean active(int device, String value) {
        for (Map.Entry<Long, String> item : held.entrySet()) {
            if ((int) (item.getKey() >> 32) == device && value.equals(item.getValue())) return true;
        }
        return false;
    }

    private void update(long source, String value) {
        int device = (int) (source >> 32);
        String previous = held.get(source);
        if (previous != null) {
            if (previous.equals(value)) return;
            held.remove(source);
            if (!active(device, previous)) sink.changed(device, previous, false);
        }
        if (value != null) {
            boolean first = !active(device, value);
            held.put(source, value);
            if (first) sink.changed(device, value, true);
        }
    }

    void button(int device, int code, String value, boolean pressed) {
        update(channel(device, code), pressed ? value : null);
    }

    void axis(int device, int axis, float sample, String negative, String positive) {
        // Axis channels use negative control IDs. Separate X and Y permit diagonals.
        long id = channel(device, ~axis);
        String previous = held.get(id);
        float threshold = previous == null ? 0.60f : 0.30f;
        String next = sample >= threshold ? positive : sample <= -threshold ? negative : null;
        if (previous != null && !previous.equals(next) && Math.abs(sample) < 0.60f) next = null;
        update(id, next);
    }

    // Buttons keep their immediate edges. For continuous values, only the newest
    // sample per device is needed at the next display refresh.
    void sample(int device, float lx, float ly, float rx, float ry, float lt, float rt) {
        float[] axes = pending.get(device);
        if (axes == null) {
            axes = new float[6];
            pending.put(device, axes);
        }
        axes[0] = bounded(lx, -1);
        axes[1] = bounded(ly, -1);
        axes[2] = bounded(rx, -1);
        axes[3] = bounded(ry, -1);
        axes[4] = bounded(lt, 0);
        axes[5] = bounded(rt, 0);
    }

    private static float bounded(float v, float min) {
        return Float.isNaN(v) || Float.isInfinite(v) ? 0f : Math.max(min, Math.min(1f, v));
    }

    void flush(AnalogSink output) {
        for (Map.Entry<Integer, float[]> pad : pending.entrySet())
            output.changed(pad.getKey(), pad.getValue());
        pending.clear();
    }

    void releaseDevice(int device) {
        pending.remove(device);
        for (long id : new ArrayList<>(held.keySet())) {
            if ((int) (id >> 32) == device) update(id, null);
        }
    }

    void releaseAll() {
        pending.clear();
        for (long id : new ArrayList<>(held.keySet())) update(id, null);
    }
}
