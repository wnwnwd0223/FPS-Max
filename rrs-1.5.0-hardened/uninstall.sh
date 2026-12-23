#!/system/bin/sh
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
