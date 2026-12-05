# 板子部署与真机验收清单

目标板：**矽速 MaixSense R329**（Armbian 21.08 / 5.14.0-rc4-sun50iw11）
地址：`root@100.125.242.104`（Tailscale，主机名 maixsense）
屏幕：240×240 RGB565

## 一、部署

```bash
cd ~/.hermes/projects/pet-companion
bash install_board.sh --dry-run     # 先看步骤
bash install_board.sh               # 板子在线时执行
```

脚本做四件事：同步代码到 `/root/pet-companion`、检查 Pillow/NumPy、
安装 `deploy/pet.service`、跑一次自检。

## 二、真机验收清单（开机后 10 分钟）

| # | 检查项 | 命令 | 期望 |
|---|---|---|---|
| 1 | 板子可达 | `ssh root@100.125.242.104 'echo ok'` | 输出 ok |
| 2 | framebuffer 参数 | `cat /sys/class/graphics/fb0/virtual_size` | `240,240` |
| 3 | 位深 | `cat /sys/class/graphics/fb0/bits_per_pixel` | `16` 或 `32` |
| 4 | 显示通路 | `python3 -m pet.adapters.probe` | 屏幕出现一条粉色横线 + `pet probe ok` |
| 5 | 按键设备 | `cat /sys/class/input/event*/device/name` | 找到 LRADC 相关设备 |
| 6 | 按键码 | `evtest /dev/input/eventX` | 按键产生 EV_KEY 事件，记录 code |
| 7 | 修正键映射 | 编辑 `pet/adapters/board.py` 的 `KEYMAP` | code → '1'..'4' |
| 8 | 启动服务 | `systemctl start pet` | 屏幕出现小兽，会呼吸眨眼 |
| 9 | 按键反应 | 按四个键 | 延迟约 0.1–0.2s，有看/开心/烦躁反应 |
| 10 | 拒绝行为 | 快速连按 5 次 | 第 4–5 次开始不理人（耳朵后压、半眯眼） |
| 11 | 睡眠 | 静置 45 秒 | 闭眼、呼吸变慢 |
| 12 | 帧率 | `journalctl -u pet -n 50` | 无异常堆栈 |

## 三、已知注意事项

1. **framebuffer 位深**：`board.py` 同时支持 16bpp（RGB565）和 32bpp（BGRA）。
   如果画面颜色不对（红蓝互换/花屏），先确认 `bits_per_pixel`，再调 `_to_fb_bytes`。
2. **按键码**：`KEYMAP` 里预置了 `2/3/4/5`（KEY_1..4）、`155/310/463/599`（历史 LRADC 扫描码）、
   `28/57/42/44`（enter/space/f/g）三组。真机用 `evtest` 确认后删掉多余项。
3. **Pillow**：板子上需要 `python3-pil`；如果没有，`apt-get install -y python3-pil`。
   NumPy 可选（有则 RGB565 转换快 10 倍以上）。
4. **性能**：服务器实测 2–3ms/帧，板子（双核 A53）预计 15–25ms/帧。
   `board_main.py` 默认 15fps；如果卡，改 `--fps 10`。
5. **依赖**：本 change 不依赖网络、不依赖 Hermes gateway，纯本地运行。

## 四、回滚

```bash
ssh root@100.125.242.104 'systemctl disable --now pet && rm -rf /root/pet-companion'
```

对板子原有系统零影响（只新增一个目录和一个 service）。
