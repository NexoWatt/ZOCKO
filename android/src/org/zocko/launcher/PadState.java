package org.zocko.launcher;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.Map;

/** Track every physical source separately. Some controllers report both a key and an axis. */
final class PadState {
    interface Sink { void changed(int device, String key, boolean pressed); }

    private final Map<Long, String> held = new HashMap<>();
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

    void releaseDevice(int device) {
        for (long id : new ArrayList<>(held.keySet())) {
            if ((int) (id >> 32) == device) update(id, null);
        }
    }

    void releaseAll() {
        for (long id : new ArrayList<>(held.keySet())) update(id, null);
    }
}
