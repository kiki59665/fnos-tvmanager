# 飞牛电视管家（fnos-tvmanager）

飞牛 fnOS 原生应用：把飞牛接电视的 HDMI 输出做成可视化控制面板。适合 HDMI 直连电视、需要长期稳定显示同一个飞牛桌面/网页的场景。

## 下载安装包

- **直接下载 FPK**：[Releases 最新版](https://github.com/kiki59665/fnos-tvmanager/releases/latest) → 下载 `tvmanager.fpk`
- 当前版本：**v1.1.8**（未签名，手动安装时如提示缺少可信签名，选择继续安装即可）

## 一键自动部署（v1.1.0 起）

只需要安装 `tvmanager.fpk`，**不需要手动部署底层环境**：

- 应用启动后会在后台自动安装缺失依赖（Xorg、xfwm4、firefox-esr、yad、xdotool、xbindkeys、alsa-utils 等）
- 自动写入电视画面脚本、看门狗脚本、浏览器守护脚本、热键、systemd 服务和 udev 插拔规则
- 自动配置 Xorg 防黑屏、HDMI ALSA 音频和 Firefox 全屏 kiosk 配置
- 自动识别 HDMI 接口（不再写死 `card1-HDMI-A-1` / `HDMI-1`）
- 首次部署通常需要 1~3 分钟；面板会显示实时部署进度和日志
- 覆盖升级时会自动结束旧版后台脚本，避免旧进程残留导致闪屏或抢鼠标
- 若失败，可点击面板里的「重新部署 / 修复环境」，或等 5 分钟后自动重试

安装完成后打开电视并切到飞牛的 HDMI 口即可自动出画面；电视关闭时显示未连接属于正常待机。

## 功能

- **状态总览**：HDMI 连接状态、Xorg 画面服务、全屏浏览器、看门狗、当前分辨率、HDMI 音频、自检时间。
- **快捷操作**：重新拉起电视画面、重启看门狗、查看运行日志。
- **过扫描校正**：90%~100% 安全画面滑块与实时预览；HDMI 保持原生 720P 1:1 直出，通过 Firefox 渲染层缩小网页并居中留黑边，解决电视过扫描裁边问题；支持 RGB Full 减少发灰；设置持久化，重启/重连后自动生效。
- **自愈巡检**：看门狗每 5 秒只读检查 HDMI 信号与进程，防黑屏 `xset` 每 120 秒兜底一次；浏览器守护每 30 秒巡检，避免频繁打扰显示输出。
- **日志面板**：画面日志、看门狗/浏览器守护日志、部署日志、systemd 服务日志、管家自身日志分栏查看。
- **底部自动隐藏按钮条**：电视画面底部有一条小按钮条，包含「桌面 / 后退 / 退全屏 / 退出」。平时完全隐藏，不遮挡画面也不干扰鼠标；把鼠标移到屏幕最下沿会自动滑出，移开约 1.5 秒后自动收起。点击「桌面」回到飞牛桌面，点击「后退」切换浏览器上一页，点击「退全屏」发送 Esc，解决飞牛影视等应用在新标签页打开后没有关闭按钮的问题；按钮条会自动适配电视安全画面，不会被过扫描裁掉。

## 界面

打开后是 fnOS 桌面窗口（iframe 同源 CGI 入口），在手机/窄屏下会自动变成单列布局。

## 安装

1. 在飞牛「应用中心 → 手动安装」上传构建好的 `tvmanager.fpk`。
2. 安装完成后，桌面/应用中心会出现「飞牛电视管家」图标，点击打开。
3. 若覆盖安装后桌面入口没有刷新，可执行或重启 `trim_app_center.service`，或手动刷新桌面。

> 安装包为本地调试用的未签名包，手动安装时会提示缺少可信签名，确认继续即可。

## 常见问题：自动部署失败怎么办

v1.1.0 起安装包会自动部署，正常情况不需要手动操作。如果界面显示「自动部署未完成」：

1. 确认飞牛 NAS 可以访问互联网（自动安装依赖需要 `apt-get`）。
2. 点击面板里的「重新部署 / 修复环境」。
3. 查看「运行日志 → 部署」里的具体报错。

自动部署会写入以下位置：

- `/usr/local/bin/tv-gui.sh`
- `/usr/local/bin/tv-guard.sh`
- `/usr/local/bin/tv-bar.sh`
- `/usr/local/bin/tv-nav.sh`
- `/usr/local/bin/tv-ff-watchdog.sh`
- `tv-gui.service`、`tv-guard.service`
- `/etc/X11/xorg.conf.d/10-no-blank.conf`
- `/etc/udev/rules.d/99-tv-gui.rules`

## 环境前提

- fnOS（Debian 12 基础，支持 `apt-get`）且可联网安装依赖
- 电视通过 HDMI 直连 NAS；支持多 HDMI 口自动识别
- 后端以 root 运行，才能自动部署 systemd 服务和 Xorg 配置

## 技术结构

| 路径 | 说明 |
| --- | --- |
| `tvmanager/manifest` | fnOS 应用元信息（appname=tvmanager，端口 18787） |
| `tvmanager/cmd/main` | 应用启停脚本，以 root 运行 Python 服务 |
| `tvmanager/app/tvmanager/server.py` | 后端：状态采集、xrandr/systemctl 操作、Firefox 安全边距配置、日志读取、自动部署与守护线程 |
| `tvmanager/app/tvmanager/assets/` | 自动部署资源：电视脚本、看门狗、浏览器守护、热键、systemd、udev、防黑屏、Firefox 配置、`deploy.sh` |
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
