#!/bin/bash
# 从 R329 板子上彻底移除「分身工程」，保留 pet（赛博宠物）与它依赖的按键驱动。
#
# 用法（在板子上）：
#   bash remove_fenshen.sh --dry-run    # 只看会删什么
#   bash remove_fenshen.sh              # 真删（先自动备份）
#
# 保留项（宠物依赖，绝不能删）：
#   pet.service / pet-companion/ / lradc-keys.service / sun4i-lradc-keys.ko
#   tailscaled / 网络配置
set -uo pipefail

DRY=0
[[ "${1:-}" == "--dry-run" ]] && DRY=1
TS=$(date +%Y%m%d_%H%M%S)

# 分身相关服务（lradc-keys 不在内：它是按键驱动，宠物要用）
SERVICES=$(systemctl list-unit-files --type=service --no-legend 2>/dev/null \
  | awk '{print $1}' \
  | grep -Ei '^(body|camera|camfw|kws|fenshen|maixsense)' || true)

# 分身相关文件/目录（.ko 与 lradc-keys.service 刻意排除）
PATHS=(
  /root/body_client.py /root/body_client.py.bak* /root/body_client.bak /root/body_client.log
  /root/body-client.service /root/body_frames /root/body_photo.jpg
  /root/camera-feed.service /root/clone.log
  /root/emoji_cache /root/key_log.txt /root/key_probe.py
  /root/kw /root/kw_child.py
  /root/lradc_probe.py /root/lradc_probe2.py /root/lradc_probe3.py
  /root/lradc_log.txt /root/lradc2_log.txt /root/lradc3_log.txt
  /root/Maix-Speech /root/maixspeech.tgz /root/mem_frames
  /root/photo.log /root/vosk-model-small-cn /root/__pycache__
  /etc/body-client.env
)

FOUND=()
for p in "${PATHS[@]}"; do
  for f in $p; do
    [[ -e "$f" ]] && FOUND+=("$f")
  done
done

UNITS=$(ls /etc/systemd/system/ 2>/dev/null | grep -Ei '^(body|camera|camfw|kws|fenshen)' || true)

echo "===== 1. 将停止并禁用的服务 ====="
[[ -z "$SERVICES" ]] && echo "（无）" || echo "$SERVICES"

echo
echo "===== 2. 将删除的文件/目录 ====="
if [[ ${#FOUND[@]} -eq 0 ]]; then echo "（无）"; else ls -ld "${FOUND[@]}"; fi

echo
echo "===== 3. 将删除的单元文件 ====="
[[ -z "$UNITS" ]] && echo "（无）" || echo "$UNITS"

echo
echo "===== 4. 保留（宠物依赖） ====="
ls -l /etc/systemd/system/pet.service /root/sun4i-lradc-keys.ko 2>/dev/null
ls -d /root/pet-companion 2>/dev/null

if [[ $DRY -eq 1 ]]; then
  echo
  echo "（dry-run：以上是全部将被移除的内容，未做任何修改）"
  exit 0
fi

echo
echo "===== 5. 备份 ====="
BK="/root/fenshen_backup_${TS}.tar.gz"
TAR_LIST=()
for p in "${FOUND[@]}"; do TAR_LIST+=("$p"); done
for u in $UNITS; do TAR_LIST+=("/etc/systemd/system/$u"); done
if [[ ${#TAR_LIST[@]} -gt 0 ]]; then
  tar czf "$BK" "${TAR_LIST[@]}" 2>/dev/null || true
  echo "备份 -> $BK ($(du -h "$BK" 2>/dev/null | cut -f1))"
else
  echo "没有需要备份的内容"
fi

echo
echo "===== 6. 停止并禁用 ====="
for s in $SERVICES; do
  systemctl stop "$s" 2>/dev/null && echo "stopped $s" || echo "skip stop $s"
  systemctl disable "$s" 2>/dev/null && echo "disabled $s" || echo "skip disable $s"
done

echo
echo "===== 7. 删除 ====="
for u in $UNITS; do rm -rf "/etc/systemd/system/$u" && echo "rm $u"; done
for p in "${FOUND[@]}"; do rm -rf "$p" && echo "rm $p"; done

systemctl daemon-reload
systemctl reset-failed 2>/dev/null || true

echo
echo "===== 8. 验证 ====="
echo "-- 剩余分身服务 --"
systemctl list-unit-files --type=service --no-legend 2>/dev/null \
  | awk '{print $1}' | grep -Ei '^(body|camera|camfw|kws|fenshen)' || echo "（已清空）"
echo "-- 宠物与驱动 --"
systemctl is-enabled pet; systemctl is-active pet
systemctl is-active lradc-keys 2>/dev/null || true
echo "-- 内存 --"
free -m | head -2
echo
echo "完成。备份在 $BK"
