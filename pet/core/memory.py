"""模糊记忆：不记流水账，只记关系性的事，而且记不准。"""
from __future__ import annotations

import random
from dataclasses import dataclass, field


@dataclass
class Memory:
    last_interaction_at: float | None = None
    interaction_count: int = 0
    gaps: list[float] = field(default_factory=list)

    # 交互动词计数（关系性记忆，不是流水账）
    touches: int = 0
    rejected_count: int = 0

    # 认生阈值：超过这个间隔，第一次反应会变慢
    RECOGNITION_GAP = 600.0  # 10 分钟

    def record_interaction(self, now: float) -> None:
        if self.last_interaction_at is not None:
            gap = max(0.0, now - self.last_interaction_at)
            self.gaps.append(gap)
            self.gaps = self.gaps[-12:]
        self.last_interaction_at = now
        self.interaction_count += 1

    def gap_since_last(self, now: float) -> float | None:
        if self.last_interaction_at is None:
            return None
        return max(0.0, now - self.last_interaction_at)

    def recognition_delay(self, now: float, rng: random.Random) -> float:
        """离开很久后的第一眼，会"愣一下"。返回额外延迟（秒）。"""
        gap = self.gap_since_last(now)
        if gap is None or gap < self.RECOGNITION_GAP:
            return 0.0
        # 越久越愣，上限 500ms
        return rng.uniform(0.30, 0.50)

    def fuzzy_last_seen(self, now: float) -> str:
        """记不清的"上次见面"。故意带 ±20% 误差。"""
        gap = self.gap_since_last(now)
        if gap is None:
            return "第一次见"
        approx = gap * random.uniform(0.8, 1.2)
        if approx < 60:
            return "刚刚"
        if approx < 3600:
            return f"大概 {int(approx // 60)} 分钟前"
        if approx < 86400:
            return f"大概 {int(approx // 3600)} 小时前"
        return f"大概 {int(approx // 86400)} 天前"

    def snapshot(self) -> dict:
        return {
            "interaction_count": self.interaction_count,
            "gaps_tail": [round(g, 2) for g in self.gaps[-5:]],
            "touches": self.touches,
            "rejected": self.rejected_count,
        }
