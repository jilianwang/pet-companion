# PROGRESS —— pet-companion 执行黑板

> 每次上下文可能被压缩，回到这个文件即可恢复现场。**不要停，按"下一步"继续。**

## 当前阶段
- 阶段：实现中
- 开始时间：2026-12-06 02:45
- 目标交付：明天早上大哥起床能验收

## 已完成
- [x] OpenSpec change 立项（proposal / specs / design / tasks）
- [x] 美术路线决策：程序化绘制（不用 AI 图拆层）
- [x] 配色/造型参照：`~/.hermes/generated_images/pet/a_cream.png`（奶油白团子兽，大哥选定）

## 下一步（按顺序，不许跳）
1. 写 core：clock / params / mood / memory / behavior
2. 写 render：palette / sprites / animator / compositor / rgb565
3. 写 sim 入口 + demo（GIF 生成）
4. 写 tests，跑通 pytest
5. 视觉迭代：生成预览图 → 自己用 vision 看 → 调可爱度（至少 3 轮）
6. 生成 4 个验收 GIF + 表情九宫格
7. 写 board 适配层 + install_board.sh（dry-run 必须过）
8. validation.md 逐条填证据
9. git commit + openspec archive
10. 给大哥的验收说明（中文，含怎么看、怎么跑、板子怎么装）

## 关键约束（别忘）
- 240×240，RGB565，**不做像素风**，高质量降采样
- 纯本地，无网络依赖
- 六大活物原则：慢一拍 / 有盲区 / 会拒绝 / 有惯性 / 记不清 / 会主动
- 无成长、无生死、不惩罚玩家
- 板子离线，只能服务器验证 + 部署脚本
- 只用 Python 标准库 + Pillow（+ tkinter 可选）

## 已知坑
- 飞书发图不要用 MEDIA 指令（白名单不含 generated_images），用 `~/.hermes/scripts/feishu_send_image.py`，且传 `Path` 对象不是 str
- 缩略图文件会莫名消失，生成后立刻发，别等
- `PIL.Image.LANCZOS` 在新版本是 `Image.Resampling.LANCZOS`，用 `getattr` 兼容
