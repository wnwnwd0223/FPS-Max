# FPS Max

> **声明与致谢**：本项目基于 [@huime180](https://github.com/huime180/rrs) 开源的 KernelSU / Magisk 模块 **「全局/动态高刷 (RRS 1.5.0)」** 二次修改与加固整合而来，保留原作者核心守护程序（`RRS_Daemon`）、WebUI 与全部原有功能。

## 为什么做这个二改？

在澎湃 OS（HyperOS，如 185Hz 面板机型）上，原版 `RRS` 已经通过底层 `SurfaceFlinger 1035` 覆盖实现了极稳的 185Hz 锁定，但仍存在几个可进一步完善的地方：
1. 系统上层框架（`min_refresh_rate=60` / `miui_refresh_rate=120`）、`SmartPower`（120Hz 上限）、温控降刷新率、视频/相机切刷新率策略仍在后台残留；
2. `RRS_Daemon` 意外退出或 `1035` 锁被系统动作冲掉时缺少自动保活与补锁；
3. 原版 WebUI `parseGameList()` 存在一处小 Bug：写在 `# 应用（单独刷新率）` 段里带 `game` 排除标记的 App，重新打开 WebUI 时会被误判回「游戏」分组。

**FPS Max** 将以上加固和修复直接整合进原 `RRS` 单模块内（不增加额外模块数量），并把所有有风险的加固项做成了 **WebUI 可独立开关的按钮**，遇到任何不适都能随时关掉。

---

## 主要改动一览（相对原版 RRS 1.5.0）

| 文件 | 改动内容 |
|---|---|
| `system.prop` | 保留原版 3 行（FOD / LTPO / 息屏 1Hz），新增 3 组可开关的防抢刷新率属性（SmartPower/抢票 185Hz、解除温控降刷、解除视频/相机切刷） |
| `service.sh` | 保留原版启动逻辑，在后台独立拉起轻量防掉锁守护（每 30 秒保活 `RRS_Daemon`；仅在亮屏 `Awake` 时对齐上层 185Hz 并在掉锁时补发 `1035`；**息屏/AOD 绝不干扰**） |
| `webroot/index.html` | ① 新增 **「185Hz 防抢加固」** 4 项独立开关卡片；② 修复原版 `parseGameList()` 将已排除应用误显示在游戏分组的 Bug |
| `uninstall.sh` | 卸载时同步停止防掉锁守护，并还原 `min_refresh_rate=60.0` / `miui_refresh_rate=120` |
| `module.prop` | 版本号标记为 `1.5.0-lock185`，便于在 KSU 管理器中区分 |

---

## WebUI 新增的 4 项开关（设置 → 185Hz 防抢加固）

1. **防掉锁守护与框架 185Hz 对齐**（**免重启实时生效**）
   - 关闭后立即创建 `/data/adb/RRS/guard.off` 暂停守护，并恢复上层 `min=60 / miui=120`。
2. **解除温控降刷新率**（需重启生效）
   - 控制 `ro.vendor.fps.switch.thermal=false`。重负载游戏发热明显时可直接在 WebUI 关闭。
3. **解除视频/相机场景切刷新率**（需重启生效）
   - 控制 `ro.vendor.display.video_or_camera_fps.support=false`。若拍照/录视频取景不同步可随时关闭。
4. **解除 SmartPower / 抢票 120Hz 上限**（需重启生效）
   - 控制 `persist.sys.smartpower.limit.max.refresh.rate=185`、`...normal.max.refresh.rate.enable=false`、`ro.vendor.mi_sf.ticket_grab_lock_refresh_rate=185`。

---

## 安装与使用

### 方式一：直接刷入整合包（推荐）
1. 下载仓库根目录的 `全局_动态高刷-1.5.0-185锁死加固整合版.zip`；
2. 在 KernelSU / Magisk 管理器中直接刷入并重启（已有 `/data/adb/RRS/config` 与 `AppList` 会自动保留）；
3. 配合 **KernelSU 元模块（推荐 `hybrid_mount`）** 使用，确保 `/odm/firmware` 与 `/product/etc/device_features` 正常挂载。

### 方式二：未来官方 RRS 更新后一键重新整合
```bash
python build_hardened_rrs.py --src-zip path/to/官方新版RRS.zip
```
脚本会自动解包官方新版、重新注入加固补丁与 WebUI 开关并生成新的整合刷机包。

### 方式三：通过 ADB Root 覆盖部署到已装 RRS 的手机
```bash
python deploy_to_phone.py
# 若连接多台设备：python deploy_to_phone.py --serial <设备号>
```
脚本会自动把原版文件备份至手机 `/data/adb/RRS/orig_150_bak/` 后再覆盖写入。

---

## 目录说明

- `rrs-1.5.0-orig/`：原版 RRS 1.5.0 基准文件
- `rrs-1.5.0-hardened/`：二改加固后的完整模块源码
- `全局_动态高刷-1.5.0-185锁死加固整合版.zip`：可直接刷入的成品整合包
- `build_hardened_rrs.py`：一键构建与重打包脚本
- `deploy_to_phone.py`：ADB Root 备份并覆盖部署脚本
- `计划书.md` / `进度.md`：项目交接书

---

## 风险提示与回退方案
- 本模块不修改任何原厂系统分区与 SELinux 策略，所有加固项均通过 `system.prop` 与轻量后台守护实现；
- **免重启停守护**：在 WebUI 关闭第 1 项开关（或创建 `/data/adb/RRS/guard.off`）；
- **完整还原原版**：在 KSU 管理器覆盖刷回官方原版 `RRS` 或从 `/data/adb/RRS/orig_150_bak/` 拷回原文件后重启即可。
