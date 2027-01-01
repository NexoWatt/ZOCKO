extends RefCounted
## ZOCKO Game Engine 1.1.0 • shared Pi 5 and x86-64 frame governor.
## Once per presented gameplay frame, not once per simulation substep.
## Graphics quality only. Changing the video mode, clocks or game speed is forbidden here.
const VERSION := "1.1.0"
const ABI := 1
const BINS := 1002
var level := 0
var target := 60
# Four missed refreshes in sequence deserve a quick response. A single
# shader upload should remain visible in telemetry without triggering a cut.
var _consecutive := 0
var _late := 0
var _time_since_raise := 99999999
var _retry_windows := 10
var _probes_lost := 0
var _hist := PackedInt32Array()
var _warm := 0
var _duration := 0
var _frames := 0
var _hitches := 0
var _worst := 0
var _changes := 0
var _resumes := 0
var _levels := PackedInt32Array([0,0,0,0])
var _n := 0
var _slow := 0
var _span := 0
var _bad := 0
var _good := 0

# Detect the actual OpenGL device in the running process, not the first PCI
# controller on a hybrid PC. No GPU probing subprocess or per-frame IO.
static func classify_pc(adapter: String, cpu: String, memory_mb: int) -> String:
    var name := adapter.to_lower().replace("(r)", "").replace("(tm)", "").replace("®","").strip_edges()
    var model := cpu.to_lower()
    name = " ".join(name.split(" ",false)) + " "
    for tag in ["llvmpipe", "softpipe", "swrast", "software rasterizer", "swiftshader", "basic render"]:
        if name.contains(tag):
            return "compact"
    if memory_mb > 0 and memory_mb < 3800:
        return "compact"
    for tag in ["hd graphics 500 ", "hd graphics 505 ", "uhd graphics 600 ",
                "uhd graphics 605 ", "hd graphics 400 ", "hd graphics 4000 ", "broxton", "bay trail", "cherryview",
                "radeon r2 ", "radeon r3 ", "radeon r4 ", "vega 3 ", "radeon 610m"]:
        if name.contains(tag):
            return "compact"
    var intel := name.contains("intel")
    var radeon := name.contains("radeon") or name.contains("amd ")
    if model.contains("j3455") and ((intel and not name.contains("arc ")) or name in [" ", "unknown "]):
        return "compact"
    if memory_mb == 0 or memory_mb >= 6000:
        if intel and (name.contains("arc a5") or name.contains("arc a7") or name.contains("arc b5") or name.contains("arc graphics")):
            return "high"
        if radeon:
            if "rx 550 " in name or "rx 560 " in name:
                return "balanced"
            for tag in ["radeon rx 55", "radeon rx 56", "radeon rx 57", "radeon rx 58",
                        "radeon rx 6", "radeon rx 7", "radeon rx 9",
                        "radeon 680m", "radeon 780m", "radeon 880m", "radeon 890m", "radeon 8060s"]:
                if name.contains(tag):
                    return "high"
    return "balanced"

func pc_profile() -> String:
    if Engine.get_architecture_name() != "x86_64":
        return ""
    if DisplayServer.get_name() == "headless":
        # Automated tests may supply a profile only without a display.
        var fixture := OS.get_environment("ZOCKO_PC_PROFILE")
        if fixture in ["compact","balanced","high"]:
            return fixture
    var renderer := RenderingServer.get_video_adapter_name()
    var mem_mb := int(OS.get_memory_info().get("physical",0)) >> 20
    return classify_pc(renderer, OS.get_processor_name(), mem_mb)

func _init() -> void:
    _hist.resize(BINS)
    reset()

func reset(fps: int=60) -> void:
    target = clampi(fps, 20, 120)
    level = 0
    _duration = 0
    _frames = 0
    _hitches = 0
    _worst = 0
    _changes = 0
    _resumes = 0
    _hist.fill(0)
    _levels.fill(0)
    _late = 0
    _retry_windows = 10
    _probes_lost = 0
    _clear_window()

func _clear_window() -> void:
    _warm = 4
    _retry_windows = 10
    _consecutive = 0
    _time_since_raise = 99999999
    _span = 0
    _slow = 0
    _n = 0
    _good = 0
    _bad = 0

func resume() -> void:
    _resumes += 1
    _clear_window()

func frame(seconds: float) -> int:
    if not is_finite(seconds) or seconds<=0.0:
        return level
    if _warm > 0:
        _warm -= 1
        return level
    var usec := clampi(roundi(minf(seconds, 60.0) * 1000000.0), 1, 60000000)
    _duration += usec
    _frames += 1
    _levels[level] += 1
    _worst = maxi(_worst, usec)
    _hist[mini(BINS-1, ceili(usec * 0.01))] += 1
    if usec > 50000:
        _hitches += 1
    var prev := level
    _decide(usec)
    if prev != level:
        _changes += 1
    return level

func _decide(usec: int) -> void:
    # Clamp outliers only in the controller. Raw times remain in the report.
    # A single upload stall must not make all subsequent scenes cheaper.
    var elapsed := mini(usec,100000)
    _span += elapsed
    _n += 1
    if _time_since_raise < 99000000:
        _time_since_raise += elapsed
    var cost := elapsed * target
    if cost > 1100000:
        _late += 1
        _slow += 1
    _consecutive = _consecutive+1 if cost > 1700000 else 0
    # After an emergency change reset the streak and the partial window.
    # This avoids counting the same long frames twice.
    var emergency := _consecutive >= 4 and level < 3
    if not emergency and _span < 500000:
        return
    var pressure := _slow*5 >= _n or _span*target > _n*1120000
    var severe := _slow*2 >= _n and _span*target > _n*1420000
    var steady := _slow*25 <= _n and _span*target <= _n*1030000
    _bad = _bad+1 if pressure else 0
    _good = _good+1 if steady else 0
    if emergency or severe or _bad>=2:
        if _time_since_raise <= 1600000 and level < 3:
            # Failing a quality probe repeatedly used to cause a sawtooth at
            # the VSync boundary. Double the wait, bounded to twenty seconds.
            _retry_windows = mini(40, _retry_windows*2)
            _probes_lost += 1
        _time_since_raise = 99999999
        level = mini(3,level+1)
        _bad = 0
        _good = 0
    elif _good>=_retry_windows:
        if level>0:
            level -= 1
            _time_since_raise = 0
        _good = 0
    if _time_since_raise < 99000000 and _time_since_raise > 3000000:
        _retry_windows = 10
        _time_since_raise = 99999999
    _consecutive = 0
    _n = 0
    _slow = 0
    _span = 0

func _percentile(num: int) -> float:
    if _frames == 0:
        return 0.0
    var remaining := ceili(float(_frames*num)/100.0)
    for i in BINS:
        remaining -= _hist[i]
        if remaining <= 0:
            return -1.0 if i==BINS-1 else i/10.0
    return -1.0

func stats() -> Dictionary:
    return {"version":VERSION, "backend":"zocko-os", "abi":ABI,
        "late_10pct":_late, "failed_probes":_probes_lost, "recovery_windows":_retry_windows,
        "target_fps":target, "level":level, "level_changes":_changes,
        "frames_by_level":Array(_levels), "frames":_frames, "resumes":_resumes,
        "fps":snappedf(1000000.0*_frames/_duration,0.01) if _duration > 0 else 0.0,
        "p95_ms":_percentile(95), "p99_ms":_percentile(99),
        "over_100ms":_hist[BINS-1], "over_50ms":_hitches, "worst_ms":_worst/1000.0}
