#!/bin/bash
# 宠物系统无头验收：不需要板子，全部在本地跑真实 Player。
#
# --keys 格式是「秒:按键码」，多个用逗号分隔。
# 例：--keys "2:2,9:1,15:3" = 第2秒按2键、第9秒按1键、第15秒按3键
#
# 用法：bash scripts/selftest.sh [输出目录]
set -u
cd "$(dirname "$0")/.." || exit 1
OUT="${1:-/home/agentuser/pet_out/selftest}"
mkdir -p "$OUT"
PY="env -u PYTHONPATH python3"
FAIL=0

run() {
  local name="$1" secs="$2" keys="$3" seed="$4"
  echo ""
  echo "========== $name =========="
  if $PY -m pet.headless --seconds "$secs" --keys "$keys" --seed "$seed" \
        --out "$OUT/${name}.mp4" 2>&1 | tail -20; then
    echo "✔ $name"
  else
    echo "✘ $name"
    FAIL=$((FAIL+1))
  fi
}

# 1. 纯待机：只呼吸 + 自发事件
run "01_idle"        15 "" 3

# 2. 喂食：单次 / 多次
run "02_feed_once"   12 "1:2"               5
run "03_feed_head"   12 "1:2"               11
run "04_feed_many"   25 "2:2,6:2,11:2,16:2" 21

# 3. 按键三个情绪池（第 1 秒按对应的键）
run "05_key1_happy"  12 "1:1"   7
run "06_key3_play"   12 "1:3"   7
run "07_key4_annoy"  12 "1:4"   7

# 4. 混合场景：喂食 + 三个情绪键
run "08_mixed"       30 "2:2,9:1,15:3,22:2,27:4" 13

echo ""
echo "=========================================="
if [ "$FAIL" -eq 0 ]; then
  echo "✅ 全部场景通过（输出在 $OUT）"
  exit 0
else
  echo "❌ $FAIL 个场景失败"
  exit 1
fi
