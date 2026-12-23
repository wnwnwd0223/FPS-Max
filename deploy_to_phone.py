import argparse
import base64
import os
import subprocess

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
HARDENED = os.path.join(BASE_DIR, "rrs-1.5.0-hardened")
FILES = [
    ("module.prop", "/data/adb/modules/RRS/module.prop", "644"),
    ("system.prop", "/data/adb/modules/RRS/system.prop", "644"),
    ("service.sh", "/data/adb/modules/RRS/service.sh", "755"),
    ("uninstall.sh", "/data/adb/modules/RRS/uninstall.sh", "755"),
    (os.path.join("webroot", "index.html"), "/data/adb/modules/RRS/webroot/index.html", "644"),
]


def adb_su(script: str, serial: str = None) -> str:
    cmd = ["adb"]
    if serial:
        cmd += ["-s", serial]
    cmd += ["shell", "su"]
    proc = subprocess.run(cmd, input=script.encode("utf-8"), capture_output=True, check=True)
    out = proc.stdout.decode("utf-8", errors="replace")
    err = proc.stderr.decode("utf-8", errors="replace")
    if err.strip():
        print("STDERR:", err.strip())
    return out


def main():
    parser = argparse.ArgumentParser(description="Backup and deploy hardened RRS module files via ADB root")
    parser.add_argument("--serial", default=None, help="Optional ADB device serial")
    args = parser.parse_args()

    lines = [
        "set -e",
        "BAK=/data/adb/RRS/orig_150_bak",
        'mkdir -p "$BAK/webroot"',
        "for f in module.prop system.prop service.sh uninstall.sh webroot/index.html; do",
        '  if [ -f "/data/adb/modules/RRS/$f" ] && [ ! -f "$BAK/$f" ]; then',
        '    cp -f "/data/adb/modules/RRS/$f" "$BAK/$f"',
        "  fi",
        "done",
    ]

    for rel, dst, mode in FILES:
        src = os.path.join(HARDENED, rel)
        raw = open(src, "rb").read()
        assert b"\r\n" not in raw, f"CRLF found in {src}"
        b64 = base64.b64encode(raw).decode("ascii")
        lines.append(f"cat << 'B64EOF' | base64 -d > '{dst}'")
        for i in range(0, len(b64), 120):
            lines.append(b64[i : i + 120])
        lines.append("B64EOF")
        lines.append(f"chmod {mode} '{dst}'")

    lines.append("sh -n /data/adb/modules/RRS/service.sh")
    lines.append("sh -n /data/adb/modules/RRS/uninstall.sh")
    lines.append("echo DEPLOY_FILES_OK")

    print(adb_su("\n".join(lines) + "\n", args.serial))

    verify_script = r"""
sh /data/adb/modules/RRS/service.sh
sleep 3
echo "RRS_Daemon=$(pidof RRS_Daemon)"
GPID=$(cat /data/adb/RRS/guard.pid 2>/dev/null)
echo "GUARD_PID=$GPID"
[ -n "$GPID" ] && kill -0 "$GPID" 2>/dev/null && echo "GUARD_ALIVE=YES" || echo "GUARD_ALIVE=NO"
echo "min=$(settings get system min_refresh_rate) peak=$(settings get system peak_refresh_rate) user=$(settings get system user_refresh_rate) miui=$(settings get system miui_refresh_rate) smart=$(settings get system is_smart_fps)"
dumpsys SurfaceFlinger 2>/dev/null | grep -E 'activeMode=|debugDisplayModeSetByDebugEnhance' | head -n 4
echo -n "dynamic_fps="; cat /sys/class/mi_display/disp-DSI-0/dynamic_fps 2>/dev/null
"""
    print(adb_su(verify_script, args.serial))


if __name__ == "__main__":
    main()
