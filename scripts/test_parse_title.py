#!/usr/bin/env python3
"""Unit tests for parse_title.py (run: python3 -m unittest scripts/test_parse_title.py)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import parse_title as pt


class ParseTitleTests(unittest.TestCase):
    def test_dotted_time_and_kart(self):
        p = pt.parse_title("[跑跑卡丁车] 矿山曲折滑坡-AI-低音炮V1无改-1.00.06")
        self.assertEqual(p.record["track"], "矿山 曲折滑坡")
        self.assertEqual(p.record["record"], "1:00.06")
        self.assertEqual(p.record["kart"], "低音炮 V1")
        self.assertEqual(p.record["setup"], "无改")
        self.assertTrue(p.clean)

    def test_colon_centiseconds_and_no_collision(self):
        p = pt.parse_title("【太空蜿蜒跑道】1:33:39 AI无撞 纸箱车")
        self.assertEqual(p.record["track"], "太空 蜿蜒跑道")
        self.assertEqual(p.record["record"], "1:33.39")
        self.assertEqual(p.record["kart"], "纸箱车")
        self.assertEqual(p.record["group"], "纸箱车")
        self.assertIn("AI 无撞", p.record["setup"])
        self.assertIn("愚人节车（倒跑可达 420）", p.record["setup"])
        self.assertTrue(p.clean)

    def test_fxt_r_controversy_and_tas(self):
        p = pt.parse_title(
            "[跑跑AI+TAS] 必杀！闪电跑法！城镇高速公路 1:24.992｜等离子FXT-R 无改｜突破1分25秒！4K60FPS"
        )
        self.assertEqual(p.record["track"], "城镇 高速公路")
        self.assertEqual(p.record["record"], "1:24.992")
        self.assertEqual(p.record["kart"], "等离子 FXT-R")
        self.assertIn("非官方车 FXT-R（争议）", p.record["setup"])
        self.assertIn("TAS优化", p.record["setup"])
        self.assertNotIn("track_ambiguous", p.warnings)

    def test_alias_and_no_pet(self):
        p = pt.parse_title("AI跑跑 時隔4小時 成高 1:28進步到了1:27.84 等離子FXT-R")
        self.assertEqual(p.record["track"], "城镇 高速公路")
        self.assertEqual(p.record["record"], "1:27.84")
        self.assertEqual(p.record["kart"], "等离子 FXT-R")

    def test_unknown_track_needs_review(self):
        p = pt.parse_title("[AI跑跑] 某个新图 1:23.45 黄金风翼V1 无改无鸟")
        self.assertIsNone(p.record["track"])
        self.assertFalse(p.clean)
        self.assertIn("track_unknown", p.warnings)
        self.assertEqual(p.record["setup"], "无改、无飞宠")

    def test_cardboard_kart_special_category(self):
        p = pt.parse_title("【太空蜿蜒跑道】1:33:39 AI无撞 纸箱车")
        self.assertEqual(p.record["group"], "纸箱车")
        self.assertEqual(p.record["track"], "太空 蜿蜒跑道")
        self.assertIn("愚人节车（倒跑可达 420）", p.record["setup"])
        self.assertIn("倒跑可达 420", p.record["setup"])
        self.assertTrue(p.clean)

    def test_multiple_times_flagged(self):
        p = pt.parse_title("城镇高速公路 AI 1:31.536 提升到 1:30.984 疾影迅 无改无鸟")
        self.assertIn("time_ambiguous", p.warnings)
        self.assertEqual(p.record["track"], "城镇 高速公路")


if __name__ == "__main__":
    unittest.main()
