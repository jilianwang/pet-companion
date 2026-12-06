# PROGRESS —— pet-companion 执行黑板

> **状态：已完成，等待大哥验收。**
> 完成时间：2026-12-06 05:20 CST

## 交付物

| 类型 | 位置 |
|---|---|
| 代码 | `~/.hermes/projects/pet-companion/`（git 仓库，2 个 commit） |
| 验收 GIF | `out/gifs/{idle,happy,annoyed,sleep}.gif` |
| 表情九宫格 | `out/expression_sheet.png` |
| 验收脚本 | `python3 -m pet.verify` → 12/12 PASS |
| 单测 | `python3 -m pytest -q` → 22 passed |
| OpenSpec | 已归档：`~/.hermes/openspec/archive/2026-12-05-2026-12-06-pet-companion/` |
| 板子部署 | `bash install_board.sh --dry-run`；真机清单见 `README_BOARD.md` |

## 验收结果

12 条 REQ 全部 PASS，详见 validation.md。

## 已知不足（诚实记录）

1. 可爱度自评 8/10，未到"姨母笑"顶级水准，可继续迭代脸颊圆润度和高光形状
2. GUI 模式未实测（服务器无 DISPLAY）
3. 声音未实现（接口未落地，Non-goals）
4. 板子未真机验证（离线 92 天）

## 后续可做

- [ ] 声音：合成叫声（正弦扫频 + 包络）
- [ ] 摄像头感知：有人靠近抬头
- [ ] 面板调参工具（实时改呼吸/眨眼参数）
- [ ] 真机验收后校准 KEYMAP
