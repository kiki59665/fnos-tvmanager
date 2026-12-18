# 飞牛电视管家（fnos-tvmanager）

飞牛 fnOS 原生应用：把飞牛接电视的 HDMI 输出做成可视化控制面板。适合 HDMI 直连电视、需要长期稳定显示同一个飞牛桌面/网页的场景。

## 下载安装包

- **直接下载 FPK**：[Releases 最新版](https://github.com/kiki59665/fnos-tvmanager/releases/latest) → 下载 `tvmanager.fpk`
- 当前版本：**v1.0.4**（未签名，手动安装时如提示缺少可信签名，选择继续安装即可）

## 功能

- **状态总览**：HDMI 连接状态、Xorg 画面服务、全屏浏览器、看门狗、当前分辨率、HDMI 音频、自检时间。
- **快捷操作**：重新拉起电视画面、重启看门狗、查看运行日志。
- **过扫描校正**：90%~100% 画面缩放滑块与实时预览，使用 `xrandr --transform` 缩小画面；支持 RGB Full 减少发灰；Xorg 重建后自动重新应用。
- **自愈巡检**：检查电视脚本、Xorg 防黑屏配置、每 5 秒巡检的看门狗服务。
- **日志面板**：画面日志、看门狗日志、systemd 服务日志、管家自身日志分栏查看。

## 界面

打开后是 fnOS 桌面窗口（iframe 同源 CGI 入口），在手机/窄屏下会自动变成单列布局。

## 安装

1. 在飞牛「应用中心 → 手动安装」上传构建好的 `tvmanager.fpk`。
2. 安装完成后，桌面/应用中心会出现「飞牛电视管家」图标，点击打开。
3. 若覆盖安装后桌面入口没有刷新，可执行或重启 `trim_app_center.service`，或手动刷新桌面。

> 安装包为本地调试用的未签名包，手动安装时会提示缺少可信签名，确认继续即可。

## 常见问题：安装后显示「环境未就绪 / 电视脚本未检测到」

飞牛电视管家只是一个**可视化管理面板**，不会自动安装底层的电视输出环境。如果你的飞牛 NAS 没有提前部署下面这些内容，界面就会显示「环境未就绪 / 画面服务未启动 / 看门狗已停止」：

- `/usr/local/bin/tv-gui.sh`
- `/usr/local/bin/tv-guard.sh`
- `tv-gui.service`、`tv-guard.service`
- `/etc/X11/xorg.conf.d/10-no-blank.conf`
- Xorg + 全屏浏览器（Kiosk）电视桌面环境

处理方式：先按「环境前提」在 NAS 上部署好底层电视输出环境，再回到电视管家查看；仅安装 FPK 不足以让 HDMI 自动出画面。也可以把下面的内容发给对方用于自查：

```bash
ls -l /usr/local/bin/tv-gui.sh /usr/local/bin/tv-guard.sh \
      /etc/X11/xorg.conf.d/10-no-blank.conf
systemctl status tv-gui.service tv-guard.service --no-pager
```

如果缺少这些文件或服务，点击「重新拉起画面」不会生效；请先完成底层环境部署。

## 环境前提

本应用管理的是「飞牛系统原生 Xorg 桌面直接输出到电视」这一套方案，默认约定：

- HDMI 输出口：`HDMI-1`（对应 DRM connector `card1-HDMI-A-1`）
- 已有电视画面脚本：`/usr/local/bin/tv-gui.sh`
- 已有看门狗脚本：`/usr/local/bin/tv-guard.sh`
- 已有 systemd 服务：`tv-gui.service`、`tv-guard.service`
- Xorg 防黑屏配置：`/etc/X11/xorg.conf.d/10-no-blank.conf`
- HDMI 音频使用系统 ALSA 直出

如果脚本路径或输出口不同，修改 `tvmanager/app/tvmanager/server.py` 顶部常量即可。

## 技术结构

| 路径 | 说明 |
| --- | --- |
| `tvmanager/manifest` | fnOS 应用元信息（appname=tvmanager，端口 18787） |
| `tvmanager/cmd/main` | 应用启停脚本，以 root 运行 Python 服务 |
| `tvmanager/app/tvmanager/server.py` | 后端：状态采集、xrandr/systemctl 操作、日志读取、守护线程 |
| `tvmanager/app/ui/` | 前端 HTML/CSS/JS、桌面图标配置、同源 CGI 入口 |
| `tvmanager/app/ui/index.cgi` | 静态文件直出 + `/api/*` 反代到 `127.0.0.1:18787` |
| `tvmanager/config/privilege` | 权限声明：`run-as: root` |
| `scripts/make_icons.py` | 纯标准库生成 256/64 图标（仓库不存放二进制 PNG） |

后端只监听 `127.0.0.1:18787`，通过飞牛自带 nginx 的 `/cgi/ThirdParty/tvmanager/index.cgi/` 同源访问，因此内网和公网远程访问都无需额外开放端口或配置反代。

## 构建

### Windows 一键构建

安装 Python 3 和 PowerShell 7，然后：

```powershell
.\build.ps1
```

脚本会自动下载官方 `fnpack 1.3.4`（如不存在）、生成图标、执行 `fnpack build --nosign`，再用 `fix_fpk_modes.py` 补齐 Linux 可执行权限，产物为 `tvmanager\tvmanager.fpk`。

### 其他平台

1. 从飞牛开放平台安装 `fnpack`：<https://developer.fnnas.com/docs/cli/fnpack>
2. 生成图标：`python3 scripts/make_icons.py assets`，并将 `assets/icon-256.png`、`assets/icon-64.png` 复制到：
   - `tvmanager/ICON_256.PNG`、`tvmanager/ICON.PNG`
   - `tvmanager/app/ui/images/icon_256.png`、`tvmanager/app/ui/images/icon_64.png`
3. 在 `tvmanager/` 目录执行：
   ```bash
   fnpack build --nosign
   ```

## 安全说明

- 后端以 root 运行，才能调用 `xrandr`、`systemctl` 并读取宿主机 `/tmp` 与 systemd 日志。
- 后端只监听 `127.0.0.1`，所有请求经过飞牛登录鉴权后的 nginx CGI 入口，不直接暴露端口。
- 不访问外网、不收集任何数据；所有配置保存在本机应用数据目录。
