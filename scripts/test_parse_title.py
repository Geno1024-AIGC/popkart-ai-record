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
        self.assertNotIn("tags", p.record)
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
        self.assertEqual(p.record["setup"], "AI 无撞")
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
        self.assertNotIn("愚人节车", p.record["setup"] or "")
        self.assertTrue(p.clean)

    def test_reverse_track_category(self):
        p = pt.parse_title("【滑滑卡丁车】[反向] 森林 发夹 1:58.19 低音炮V1 无改无鸟【跑跑卡丁车AI】")
        self.assertEqual(p.record["group"], "反向")
        self.assertEqual(p.record["tags"], ["反向", "森林"])
        self.assertEqual(p.record["track"], "反向 森林 发夹")
        self.assertEqual(p.record["record"], "1:58.19")
        self.assertEqual(p.record["kart"], "低音炮 V1")
        self.assertTrue(p.clean)

        p2 = pt.parse_title("反向沙漠旋转工地 2.01.58丨破宰赫四秒【跑跑卡丁车AI】")
        self.assertEqual(p2.record["group"], "反向")
        self.assertEqual(p2.record["tags"], ["反向", "沙漠"])
        self.assertEqual(p2.record["track"], "反向 沙漠 旋转工地")
        self.assertEqual(p2.record["record"], "2:01.58")
        self.assertTrue(p2.clean)

    def test_personified_attribute(self):
        p = pt.parse_title("【拟人跑法】城镇 高速公路 1:33.98 摇摇木马 迅 无改无鸟【跑跑卡丁车AI】")
        self.assertEqual(p.record["setup"], "拟人；无改、无飞宠")
        self.assertTrue(p.clean)

        p2 = pt.parse_title(
            "[跑跑卡丁车] 海盗-宝藏迷宫-AI-低音炮V1无改-1.43.85",
            description="AI - 拟人跑法。地图记录：人类 1分55秒05",
        )
        self.assertEqual(p2.record["setup"], "拟人；无改")

        p3 = pt.parse_title(
            "破宰赫四秒！刀剑云中峡谷1.28.76【AI跑跑卡丁车】",
            description="在搞拟人训练了，但是在练出成效之前还是会把非人操作的素材清掉",
        )
        self.assertEqual(p3.record["setup"], None)
        self.assertNotIn("拟人", p3.record["setup"] or "")

    def test_sub_minute_time(self):
        p = pt.parse_title("只有AI敢这么贴！比萨斜塔58.28【AI跑跑卡丁车】")
        self.assertEqual(p.record["track"], "城镇 比萨斜塔")
        self.assertEqual(p.record["record"], "0:58.28")
        self.assertTrue(p.clean)

    def test_chinese_seconds_and_traditional_track(self):
        p = pt.parse_title("跑跑卡丁车AI 濱海大道賽道9 低音炮 40秒368_4K")
        self.assertEqual(p.record["track"], "滨海大道 赛道9")
        self.assertEqual(p.record["record"], "0:40.368")
        self.assertEqual(p.record["kart"], "低音炮 V1")
        self.assertTrue(p.clean)

        p2 = pt.parse_title("赛道9纸箱车：从零训练Ai2小时训练跑出44秒64！全程拖飘")
        self.assertEqual(p2.record["track"], "滨海大道 赛道9")
        self.assertEqual(p2.record["record"], "0:44.64")
        self.assertEqual(p2.record["group"], "纸箱车")
        self.assertTrue(p2.clean)

    def test_multiple_times_flagged(self):
        p = pt.parse_title("城镇高速公路 AI 1:31.536 提升到 1:30.984 疾影迅 无改无鸟")
        self.assertIn("time_ambiguous", p.warnings)
        self.assertEqual(p.record["track"], "城镇 高速公路")


if __name__ == "__main__":
    unittest.main()
