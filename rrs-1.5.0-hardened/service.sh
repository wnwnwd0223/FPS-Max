#!/system/bin/sh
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
