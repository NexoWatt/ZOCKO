extends SceneTree
# Run with Godot 4.8 --headless --script /absolute/path/to/test_profiles.gd.
func _initialize():
    var core = GDScript.new()
    var path = get_script().resource_path.get_base_dir().path_join("core.gd")
    core.source_code = FileAccess.get_file_as_string(path)
    if core.reload() != OK:
        quit(2)
        return
    var checks := 0
    var cpu := "Intel(R) Celeron(R) CPU J3455 @ 1.50GHz"
    var policy = core.new()
    for test in [
        ["Mesa Intel(R) HD Graphics 500 (APL 2)",cpu,7900,"compact"],
        ["Intel(R) HD Graphics 500","",8192,"compact"],
        ["Intel(R) Broxton",cpu,8192,"compact"],
        ["",cpu,8192,"compact"],
        ["Intel(R) UHD Graphics 600","",8192,"compact"],
        ["Intel UHD Graphics 630","",8192,"balanced"],
        ["Intel(R) Iris(R) Xe Graphics (TGL GT2)","",8192,"balanced"],
        ["Mesa Intel(R) Arc(tm) A750 Graphics (DG2)",cpu,8192,"high"],
        ["AMD Radeon(TM) Vega 3 Graphics","",8192,"compact"],
        ["AMD Radeon RX 550 (POLARIS12)","",8192,"balanced"],
        ["AMD Radeon RX 6700 XT (radeonsi, navi22)",cpu,8192,"high"],
        ["AMD Radeon 780M Graphics","",16384,"high"],
        ["AMD Radeon 780M Graphics","",2048,"compact"],
        ["llvmpipe (LLVM 19, 256 bits)","",16384,"compact"],
        ["unknown","",8192,"balanced"]]:
        if policy.classify_pc(test[0],test[1],test[2]) != test[3]:
            printerr("Profile mismatch ",test)
            quit(1)
            return
        checks+=1
    for i in 16:policy.frame(1./30.)
    if policy.level != 3 or policy.ABI != 1:
        quit(1)
        return
    policy.resume()
    for i in 950:policy.frame(1./60.)
    if policy.level != 0:
        quit(1)
        return
    print("ZGE ",policy.VERSION," profiles ",checks,", governor OK")
    quit()
