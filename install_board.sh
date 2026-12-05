#!/usr/bin/env bash
# 分身工程 · 赛博电子宠物 —— 板子安装脚本
# 用法：
#   bash install_board.sh --dry-run        # 只打印步骤，不动板子
#   bash install_board.sh                  # 实际安装（需要板子在线）
#
# 已知板子：Sipeed MaixSense R329 / Armbian 21.08 / 240x240 RGB565
set -euo pipefail

BOARD_HOST="${BOARD_HOST:-root@100.125.242.104}"
BOARD_DIR="${BOARD_DIR:-/root/pet-companion}"
PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
DRY_RUN=0
[[ "${1:-}" == "--dry-run" ]] && DRY_RUN=1

step() { echo "[$1] $2"; }
run() {
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "    \$ $*"
  else
    "$@"
  fi
}

step 1 "检查本机项目完整性"
run test -f "$PROJECT_DIR/pet/sim.py"
run test -d "$PROJECT_DIR/assets"

step 2 "检查板子连通性（$BOARD_HOST）"
if [[ $DRY_RUN -eq 0 ]]; then
  run ssh -o ConnectTimeout=5 "$BOARD_HOST" "echo ok" || {
    echo "板子不可达，先开机并确认 Tailscale 在线"; exit 1; }
else
  echo "    \$ ssh -o ConnectTimeout=5 $BOARD_HOST 'echo ok'"
fi

step 3 "板子环境检查：python3 / Pillow / framebuffer"
echo "    \$ ssh $BOARD_HOST 'python3 -c \"import PIL; print(PIL.__version__)\"'"
echo "    \$ ssh $BOARD_HOST 'cat /sys/class/graphics/fb0/virtual_size /sys/class/graphics/fb0/bits_per_pixel'"
echo "    \$ ssh $BOARD_HOST 'ls /dev/input/event*'"

step 4 "同步代码与素材"
echo "    \$ rsync -az --delete $PROJECT_DIR/pet $PROJECT_DIR/assets $BOARD_HOST:$BOARD_DIR/"

step 5 "安装依赖（如缺 Pillow）"
echo "    \$ ssh $BOARD_HOST 'apt-get install -y python3-pil python3-numpy alsa-utils || true'"

step 6 "安装 systemd 服务"
echo "    \$ ssh $BOARD_HOST 'cp $BOARD_DIR/deploy/pet.service /etc/systemd/system/ && systemctl daemon-reload && systemctl enable --now pet'"

step 7 "真机自检"
echo "    \$ ssh $BOARD_HOST 'python3 $BOARD_DIR/pet/adapters/probe.py'"
echo "    \$ ssh $BOARD_HOST 'systemctl status pet --no-pager'"

echo
echo "完成后验收清单见 README_BOARD.md"
echo "回滚：ssh $BOARD_HOST 'systemctl disable --now pet && rm -rf $BOARD_DIR'"
