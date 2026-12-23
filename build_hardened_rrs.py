import argparse
import os
import shutil
import zipfile

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ORIG_DIR = os.path.join(BASE_DIR, "rrs-1.5.0-orig")
OUT_DIR = os.path.join(BASE_DIR, "rrs-1.5.0-hardened")
OUT_ZIP = os.path.join(BASE_DIR, "全局_动态高刷-1.5.0-185锁死加固整合版.zip")

SYSTEM_PROP = r"""# 由 resetprop 读取
ro.vendor.display.fod_monitor_default_fps=
ro.vendor.mi_sf.ltpo.support=true
ro.vendor.mi_sf.aod_mode_ddic_refresh_rate=1

# === 185Hz 锁死防抢加固（可在 WebUI「185Hz 防抢加固」卡片逐项开关） ===
persist.sys.smartpower.limit.max.refresh.rate=185
persist.sys.smartpower.limit.normal.max.refresh.rate.enable=false
ro.vendor.mi_sf.ticket_grab_lock_refresh_rate=185
ro.vendor.fps.switch.thermal=false
ro.vendor.display.video_or_camera_fps.support=false
"""

SERVICE_SH = r"""#!/system/bin/sh
MODDIR=$(cd "$(dirname "$0")" && pwd)
DAEMON="$MODDIR/system/bin/RRS_Daemon"
GUARD_PIDFILE="/data/adb/RRS/guard.pid"
GUARD_OFF="/data/adb/RRS/guard.off"

[ -x "$DAEMON" ] || exit 0

# 先清理可能残留的旧守护进程与旧 RRS_Daemon
if [ -f "$GUARD_PIDFILE" ]; then
    OLD_GPID=$(cat "$GUARD_PIDFILE" 2>/dev/null)
    [ -n "$OLD_GPID" ] && kill "$OLD_GPID" 2>/dev/null
    rm -f "$GUARD_PIDFILE"
fi

killall -TERM RRS_Daemon 2>/dev/null
for i in 1 2; do
    [ -z "$(pidof RRS_Daemon)" ] && break
    sleep 1
done
killall -9 RRS_Daemon 2>/dev/null
sleep 1

for i in $(seq 120); do
    [ "$(getprop sys.boot_completed)" = "1" ] && break
    sleep 1
done

n=0
while [ "$n" -lt 3 ]; do
    setsid "$DAEMON" </dev/null >/dev/null 2>&1 &
    sleep 6
    [ -n "$(pidof RRS_Daemon)" ] && break
    n=$((n + 1))
done

# 启动轻量防掉锁守护（后台独立运行，不阻塞开机；WebUI 开关或创建 /data/adb/RRS/guard.off 可随时暂停）
setsid sh -c '
DAEMON="$1"
GUARD_PIDFILE="$2"
GUARD_OFF="$3"
echo $$ > "$GUARD_PIDFILE"

align_framework_185() {
    [ "$(settings get system min_refresh_rate 2>/dev/null)" = "185" ] || settings put system min_refresh_rate 185 2>/dev/null
    [ "$(settings get system peak_refresh_rate 2>/dev/null)" = "185" ] || settings put system peak_refresh_rate 185 2>/dev/null
    [ "$(settings get system user_refresh_rate 2>/dev/null)" = "185" ] || settings put system user_refresh_rate 185 2>/dev/null
    [ "$(settings get system miui_refresh_rate 2>/dev/null)" = "185" ] || settings put system miui_refresh_rate 185 2>/dev/null
    [ "$(settings get system is_smart_fps 2>/dev/null)" = "0" ] || settings put system is_smart_fps 0 2>/dev/null
}

# 读取 185Hz 对应的 sfModeId（默认回退为 1）
get_185_sf_id() {
    SFID=$("$DAEMON" --probe 2>/dev/null | sed -n "s/.*sf=\([0-9][0-9]*\).*fps=185.*/\1/p" | head -n 1)
    echo "${SFID:-1}"
}

sleep 2
[ -f "$GUARD_OFF" ] || align_framework_185

while true; do
    sleep 30
    [ -f "$GUARD_OFF" ] && continue

    # 1. RRS_Daemon 保活：若意外退出则自动拉起
    if [ -z "$(pidof RRS_Daemon)" ] && [ -x "$DAEMON" ]; then
        setsid "$DAEMON" </dev/null >/dev/null 2>&1 &
        sleep 3
    fi

    # 2. 仅在亮屏 Awake 状态下核查，息屏/AOD 时绝不干扰
    WAKE=$(dumpsys power 2>/dev/null | grep -m1 "mWakefulness=" | tr -d "\r")
    case "$WAKE" in
        *Awake*)
            align_framework_185
            if ! dumpsys SurfaceFlinger 2>/dev/null | grep -q "debugDisplayModeSetByDebugEnhance=true"; then
                SFID=$(get_185_sf_id)
                service call SurfaceFlinger 1035 i32 "$SFID" >/dev/null 2>&1
            fi
            ;;
    esac
done
' _ "$DAEMON" "$GUARD_PIDFILE" "$GUARD_OFF" </dev/null >/dev/null 2>&1 &

exit 0
"""

UNINSTALL_SH = r"""#!/system/bin/sh
# 先停止防掉锁守护，再让 daemon 正常退出（恢复它改过的 peak/min），最后清理配置与运行时文件。

if [ -f /data/adb/RRS/guard.pid ]; then
    GPID=$(cat /data/adb/RRS/guard.pid 2>/dev/null)
    [ -n "$GPID" ] && kill "$GPID" 2>/dev/null
    rm -f /data/adb/RRS/guard.pid
fi

killall -TERM RRS_Daemon 2>/dev/null
for i in 1 2 3 4; do
    [ -z "$(pidof RRS_Daemon)" ] && break
    sleep 1
done
killall -9 RRS_Daemon 2>/dev/null

# 还原被加固脚本调整过的系统刷新率设置
settings put system min_refresh_rate 60.0 2>/dev/null
settings put system miui_refresh_rate 120 2>/dev/null

rm -rf /data/adb/RRS
rm -f /sdcard/Android/Game/RRS_GameList 2>/dev/null
rm -f /storage/emulated/0/Android/Game/RRS_GameList 2>/dev/null
rmdir /sdcard/Android/Game 2>/dev/null
rmdir /storage/emulated/0/Android/Game 2>/dev/null
rm -f /data/local/tmp/RRS_Daemon 2>/dev/null

exit 0
"""

WEBUI_CARD_HTML = r"""
    <div class="section">185Hz 防抢加固</div>
    <div class="card">
      <div class="row"><div class="txt"><div class="lbl">防掉锁守护与框架 185Hz 对齐</div><div class="hint">实时生效 · 保活 daemon、对齐上层 185Hz 并在亮屏掉锁时自动补锁（息屏不干扰）</div></div>
        <label class="switch"><input type="checkbox" id="hd_guard"><span class="track"></span><span class="knob"></span></label></div>
      <div class="row"><div class="txt"><div class="lbl">解除温控降刷新率</div><div class="hint">需重启生效 · 关闭 ro.vendor.fps.switch.thermal（重负载游戏发烫时可随时关闭）</div></div>
        <label class="switch"><input type="checkbox" id="hd_thermal"><span class="track"></span><span class="knob"></span></label></div>
      <div class="row"><div class="txt"><div class="lbl">解除视频/相机场景切刷新率</div><div class="hint">需重启生效 · 关闭 video_or_camera_fps.support（若拍照/录视频取景不同步可关闭）</div></div>
        <label class="switch"><input type="checkbox" id="hd_cam"><span class="track"></span><span class="knob"></span></label></div>
      <div class="row"><div class="txt"><div class="lbl">解除 SmartPower / 抢票 120Hz 上限</div><div class="hint">需重启生效 · 将 smartpower 与 ticket_grab 刷新率上限拉高至 185Hz</div></div>
        <label class="switch"><input type="checkbox" id="hd_smartpower"><span class="track"></span><span class="knob"></span></label></div>
      <div class="note" id="hdNote" style="margin-top:8px">第 1 项免重启即时生效；后 3 项修改 system.prop，切换后重启手机生效。</div>
    </div>
"""

WEBUI_JS_SNIPPET = r"""
/* ---------- 185Hz 防抢加固开关 ---------- */
var HD_GUARD_OFF = "/data/adb/RRS/guard.off";
var HD_PROP_GROUPS = {
  thermal: [
    ["ro.vendor.fps.switch.thermal", "false"]
  ],
  cam: [
    ["ro.vendor.display.video_or_camera_fps.support", "false"]
  ],
  smartpower: [
    ["persist.sys.smartpower.limit.max.refresh.rate", "185"],
    ["persist.sys.smartpower.limit.normal.max.refresh.rate.enable", "false"],
    ["ro.vendor.mi_sf.ticket_grab_lock_refresh_rate", "185"]
  ]
};
function hdHasProp(txt, k, v){
  var lines = String(txt || "").split(/\r?\n/);
  for (var i = 0; i < lines.length; i++){
    var l = lines[i].trim();
    if (!l || l[0] === "#") continue;
    if (l === k + "=" + v) return true;
  }
  return false;
}
async function loadHardened(){
  if (!$("hd_guard")) return;
  var r = await exec(
    "[ -f " + shq(HD_GUARD_OFF) + " ] && echo GUARD=0 || echo GUARD=1; " +
    "echo '---PROP---'; cat " + shq(MOD + "/system.prop") + " 2>/dev/null"
  );
  var out = r.stdout || "";
  var idx = out.indexOf("---PROP---");
  var head = idx >= 0 ? out.slice(0, idx) : out;
  var propTxt = idx >= 0 ? out.slice(idx + 10) : "";
  $("hd_guard").checked = head.indexOf("GUARD=1") >= 0;
  $("hd_thermal").checked = hdHasProp(propTxt, "ro.vendor.fps.switch.thermal", "false");
  $("hd_cam").checked = hdHasProp(propTxt, "ro.vendor.display.video_or_camera_fps.support", "false");
  $("hd_smartpower").checked = hdHasProp(propTxt, "persist.sys.smartpower.limit.max.refresh.rate", "185");
}
async function toggleHdGuard(on){
  var cmd;
  if (on){
    cmd = "rm -f " + shq(HD_GUARD_OFF) + " && " +
      "settings put system min_refresh_rate 185 2>/dev/null; " +
      "settings put system peak_refresh_rate 185 2>/dev/null; " +
      "settings put system user_refresh_rate 185 2>/dev/null; " +
      "settings put system miui_refresh_rate 185 2>/dev/null; " +
      "settings put system is_smart_fps 0 2>/dev/null; " +
      "if [ ! -f /data/adb/RRS/guard.pid ] || ! kill -0 $(cat /data/adb/RRS/guard.pid 2>/dev/null) 2>/dev/null; then " +
      "sh " + shq(MOD + "/service.sh") + " >/dev/null 2>&1 & fi";
  } else {
    cmd = "touch " + shq(HD_GUARD_OFF) + " && " +
      "settings put system min_refresh_rate 60.0 2>/dev/null; " +
      "settings put system miui_refresh_rate 120 2>/dev/null";
  }
  var r = await exec(cmd);
  if (r.errno === 0){
    toast(on ? "已开启防掉锁守护与上层 185Hz 对齐" : "已暂停防掉锁守护（已还原上层 min=60 / miui=120）");
    setTimeout(refreshStatus, 700);
  } else {
    toast("切换失败：" + (r.stderr || r.errno));
    loadHardened();
  }
}
async function toggleHdProp(groupKey, on, label){
  var pairs = HD_PROP_GROUPS[groupKey] || [];
  var r = await exec("cat " + shq(MOD + "/system.prop") + " 2>/dev/null");
  var lines = (r.stdout || "").split(/\r?\n/);
  var keys = pairs.map(function(p){ return p[0]; });
  lines = lines.filter(function(l){
    var t = l.trim();
    for (var i = 0; i < keys.length; i++){
      if (t.indexOf(keys[i] + "=") === 0) return false;
    }
    return true;
  });
  while (lines.length && !lines[lines.length - 1].trim()) lines.pop();
  if (on){
    pairs.forEach(function(p){ lines.push(p[0] + "=" + p[1]); });
  }
  var content = lines.join("\n") + "\n";
  var w = await exec(
    "for p in " + shq(MOD + "/system.prop") + " " + shq("/data/adb/modules_update/RRS/system.prop") + "; do " +
    "[ -f \"$p\" ] || continue; echo " + b64(content) + " | base64 -d > \"$p\" && chmod 644 \"$p\"; done"
  );
  if (w.errno === 0){
    toast((on ? "已开启「" : "已关闭「") + label + "」，重启手机后生效");
  } else {
    toast("写入 system.prop 失败：" + (w.stderr || w.errno));
    loadHardened();
  }
}
function bindHardened(){
  if (!$("hd_guard")) return;
  $("hd_guard").onchange = function(){ toggleHdGuard(this.checked); };
  $("hd_thermal").onchange = function(){ toggleHdProp("thermal", this.checked, "解除温控降刷新率"); };
  $("hd_cam").onchange = function(){ toggleHdProp("cam", this.checked, "解除视频/相机场景切刷新率"); };
  $("hd_smartpower").onchange = function(){ toggleHdProp("smartpower", this.checked, "解除 SmartPower / 抢票 120Hz 上限"); };
}
"""


def write_lf(path, content):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(content)


def patch_webui(html_path):
    html = open(html_path, "r", encoding="utf-8").read()

    # 修复原版 WebUI parseGameList Bug：# 应用段（sect === 0）里带 game 排除标记的条目不应被误判成游戏
    old_isgame = '    var isGame = (sect === 1) || game || (sect < 0 && fps === "");'
    new_isgame = '    var isGame = (sect === 1) || (sect !== 0 && game) || (sect < 0 && fps === "");'
    if old_isgame in html:
        html = html.replace(old_isgame, new_isgame, 1)

    anchor_html = '    <div class="section">外观</div>'
    assert anchor_html in html, "HTML anchor not found"
    html = html.replace(anchor_html, WEBUI_CARD_HTML.lstrip("\n") + "\n" + anchor_html, 1)

    anchor_init_call = "  await loadCfg();"
    assert anchor_init_call in html, "init anchor not found"
    html = html.replace(
        anchor_init_call,
        "  await loadCfg();\n  bindHardened();\n  await loadHardened();",
        1,
    )

    anchor_script_end = 'document.addEventListener("DOMContentLoaded", init);'
    assert anchor_script_end in html, "script end anchor not found"
    html = html.replace(
        anchor_script_end,
        WEBUI_JS_SNIPPET.lstrip("\n") + "\n" + anchor_script_end,
        1,
    )

    write_lf(html_path, html)


def main():
    parser = argparse.ArgumentParser(description="Build FPS Max (RRS hardened edition)")
    parser.add_argument("--src-zip", help="Optional path to an official RRS zip to unpack & patch")
    parser.add_argument("--out-zip", default=OUT_ZIP, help="Output zip path")
    args = parser.parse_args()

    if args.src_zip:
        if os.path.exists(DEFAULT_ORIG_DIR):
            shutil.rmtree(DEFAULT_ORIG_DIR)
        os.makedirs(DEFAULT_ORIG_DIR, exist_ok=True)
        with zipfile.ZipFile(args.src_zip, "r") as zf:
            zf.extractall(DEFAULT_ORIG_DIR)

    if not os.path.isdir(DEFAULT_ORIG_DIR):
        raise SystemExit(f"Original module directory not found: {DEFAULT_ORIG_DIR}")

    if os.path.exists(OUT_DIR):
        shutil.rmtree(OUT_DIR)
    shutil.copytree(DEFAULT_ORIG_DIR, OUT_DIR)

    write_lf(os.path.join(OUT_DIR, "system.prop"), SYSTEM_PROP)
    write_lf(os.path.join(OUT_DIR, "service.sh"), SERVICE_SH)
    write_lf(os.path.join(OUT_DIR, "uninstall.sh"), UNINSTALL_SH)
    patch_webui(os.path.join(OUT_DIR, "webroot", "index.html"))

    mp_path = os.path.join(OUT_DIR, "module.prop")
    mp = open(mp_path, "r", encoding="utf-8").read()
    lines = []
    for line in mp.splitlines():
        if line.startswith("version=") and "-lock185" not in line:
            line = line + "-lock185"
        elif line.startswith("description=") and "185Hz防抢" not in line:
            line = line + "（FPS Max 二改：已整合185Hz防抢属性+防掉锁守护+WebUI开关）"
        lines.append(line)
    write_lf(mp_path, "\n".join(lines) + "\n")

    out_zip = args.out_zip
    if os.path.exists(out_zip):
        os.remove(out_zip)
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for dp, _, fns in os.walk(OUT_DIR):
            for fn in sorted(fns):
                full = os.path.join(dp, fn)
                rel = os.path.relpath(full, OUT_DIR).replace("\\", "/")
                zi = zipfile.ZipInfo(rel)
                zi.compress_type = zipfile.ZIP_DEFLATED
                if rel.endswith(".sh") or rel.startswith("system/bin/") or rel.startswith("tools/"):
                    zi.external_attr = 0o755 << 16
                else:
                    zi.external_attr = 0o644 << 16
                with open(full, "rb") as rf:
                    zf.writestr(zi, rf.read())

    print("Built:", out_zip, "size:", os.path.getsize(out_zip), "bytes")


if __name__ == "__main__":
    main()
