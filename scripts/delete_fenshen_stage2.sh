#!/bin/bash
# 第二阶段：真正删除分身工程（备份已在 /root/fenshen_backup_20261206_134224.tar.gz）
set -uo pipefail

systemctl stop body-client.service camera-feed.service camfw.service kws-maix.service 2>/dev/null
systemctl disable body-client.service camera-feed.service camfw.service kws-maix.service 2>/dev/null

rm -f /etc/systemd/system/body-client.service \
      /etc/systemd/system/camera-feed.service \
      /etc/systemd/system/camera-feed.service.bak \
      /etc/systemd/system/camfw.service \
      /etc/systemd/system/kws-maix.service
rm -rf /etc/systemd/system/body-client.service.d
rm -f /etc/body-client.env

rm -f /root/body_client.py /root/body_client.log /root/body_client.bak \
      /root/body-client.service /root/body_photo.jpg /root/camera-feed.service \
      /root/clone.log /root/key_log.txt /root/key_probe.py /root/kw_child.py \
      /root/lradc_probe.py /root/lradc_probe2.py /root/lradc_probe3.py \
      /root/lradc_log.txt /root/lradc2_log.txt /root/lradc3_log.txt \
      /root/maixspeech.tgz /root/photo.log
rm -f /root/body_client.py.bak.*

for d in /root/body_frames /root/emoji_cache /root/kw /root/Maix-Speech \
         /root/mem_frames /root/vosk-model-small-cn /root/__pycache__; do
  [[ -d "$d" ]] && rm -rf "$d" && echo "rm -rf $d"
done

systemctl daemon-reload
systemctl reset-failed 2>/dev/null || true

echo "=== 剩余分身服务 ==="
systemctl list-unit-files --type=service --no-legend 2>/dev/null \
  | awk '{print $1}' | grep -Ei '^(body|camera|camfw|kws|fenshen)' || echo SERVICES_CLEAN

echo "=== /root ==="
ls /root
echo "=== pet / lradc ==="
systemctl is-active pet; systemctl is-active lradc-keys 2>/dev/null
echo "=== 内存 ==="
free -m | head -2
