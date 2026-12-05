# 赛博电子宠物 · pet-companion

一只住在矽速 MaixSense R329（240×240 / RGB565）上的电子宠物。
主打**活物感**与**陪伴**：没有成长、没有生死、不惩罚玩家。

## 它是什么

不是养成游戏，是一个"在那儿活着"的小东西：

- **慢一拍**：按键后 120–220ms 才反应，不是即时
- **有盲区**：它会发呆、会走神，不是每时每刻都在等你
- **会拒绝**：烦躁度 ≥ 0.7 时，你按它它不理你
- **有惯性**：情绪是连续变化的，不会瞬间切换
- **记不清**：离开十分钟以上，第一眼会"愣一下"（额外 300–500ms）
- **会主动**：没人理它时，它会自己眨眼、张望、打哈欠

猫狗混合：closeness 低时像猫（看你一眼，不一定过来），closeness 高时像狗（会开心、会跳）。

## 快速开始

```bash
cd ~/.hermes/projects/pet-companion

# 无头跑 10 秒，输出帧率
python3 -m pet.sim --headless --seconds 10

# 窗口模式（需要有显示器）
python3 -m pet.sim

# 生成验收 GIF（out/gifs/）
python3 -m pet.demo gifs

# 生成表情九宫格（out/expression_sheet.png）
python3 -m pet.demo sheet

# 单元测试
python3 -m pytest -q
```

窗口模式按键：`A/B/C/D` = 四个按键，`ESC` 退出。

## 架构

```
pet/
├── core/            # 纯逻辑，无 IO，可测试
│   ├── clock.py     # 可注入时钟（RealClock / FakeClock）
│   ├── mood.py      # 四维连续心情：energy / curiosity / closeness / irritation
│   ├── memory.py    # 模糊记忆：互动间隔、认生延迟
│   ├── behavior.py  # 行为状态机 + 反应延迟 + 自发行为
│   └── params.py    # AnimParams：行为层与渲染层的唯一契约
├── render/
│   ├── palette.py   # 暖奶油色系（RGB565 友好）
│   ├── sprites.py   # 程序化绘制的 26 个部件
│   ├── animator.py  # 曲线：正弦（呼吸/摆尾）、脉冲（眨眼）、状态映射
│   ├── compositor.py# 图层合成 -> 240×240
│   └── rgb565.py    # RGB565 小端 bytes
└── adapters/
    ├── board.py     # framebuffer / LRADC / ALSA
    ├── board_main.py# 板子主循环
    └── probe.py     # 真机自检
```

数据流：`按键 → Mood 更新 → Behavior 决策 → AnimParams → Renderer → Frame`

## 调参

所有节奏参数都在两处：

- `pet/core/behavior.py`：`BLINK_MEAN_GAP`（眨眼均值）、`IDLE_TO_SLEEP`（多久发呆会睡着）、`REJECT_THRESHOLD`
- `pet/render/animator.py`：呼吸周期/幅度、摆尾角度、跳跃高度

改完跑 `python3 -m pet.demo gifs` 看效果，节奏必须用眼睛调。

## 美术

程序化绘制，不用位图素材。改 `pet/render/sprites.py` 里的坐标和 `palette.py` 的颜色即可。

**为什么不做像素风**：这块 240×240 屏在约 1.5 寸上 PPI ≈ 220，肉眼感知不到像素颗粒；
实测 16 色量化的像素化版本会崩坏（眼睛糊成黑块），高质量降采样反而更细腻。

## 上板

见 `README_BOARD.md`。板子离线时可以先跑 `bash install_board.sh --dry-run` 看安装步骤。

## 状态

- 第一阶段（本 change）：核心逻辑 + 渲染 + 模拟器 + 板子适配层
- 未做：声音（接口已留）、摄像头、AI 台词
