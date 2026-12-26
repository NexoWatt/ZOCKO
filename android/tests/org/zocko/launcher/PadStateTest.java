package org.zocko.launcher;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/** JVM-only tests for the Android event buffer. */
public final class PadStateTest {
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError("Unexpected controller state");
    }

    public static void main(String[] args) {
        List<String> edges = new ArrayList<>();
        PadState pad = new PadState((id, key, down) -> edges.add(id + key + (down ? "+" : "-")));
        pad.axis(1, 0, -.62f, "left", "right");
        pad.axis(1, 0, -.48f, "left", "right");
        pad.axis(1, 11, .77f, "axis2-", "axis2+");
        pad.axis(1, 17, .7f, null, "lt");
        pad.button(1, 101, "lt", true);
        pad.axis(1, 17, .1f, null, "lt");
        pad.axis(2, 0, 1f, "left", "right");
        check(edges.equals(Arrays.asList("1left+", "1axis2++", "1lt+", "2right+")));
        pad.sample(1, -1, 1, 1, 0, 0, .7f);
        pad.sample(1, -.48f, .4f, .77f, -.3f, .1f, .2f);
        pad.sample(2, 1, 0, 0, 0, 0, 0);
        pad.sample(3, Float.NaN, Float.POSITIVE_INFINITY, 2, -2, -.3f, 4);
        pad.releaseDevice(2);
        check(edges.get(4).equals("2right-"));
        Map<Integer, float[]> samples = new HashMap<>();
        pad.flush((id, axes) -> check(samples.put(id, axes) == null));
        check(samples.size() == 2 && !samples.containsKey(2));
        check(Arrays.equals(samples.get(1), new float[]{-.48f, .4f, .77f, -.3f, .1f, .2f}));
        check(Arrays.equals(samples.get(3), new float[]{0, 0, 1, -1, 0, 1}));
        pad.flush((id, axes) -> check(false));
        pad.sample(1, 1, 1, 0, 0, 0, 0);
        pad.releaseAll();
        check(edges.size() == 8 && edges.containsAll(Arrays.asList("1lt-", "1axis2+-", "1left-")));
        pad.flush((id, axes) -> check(false));
        System.out.println("OK · Android controller samples, coalescing, independent digital inputs and release");
    }
}
