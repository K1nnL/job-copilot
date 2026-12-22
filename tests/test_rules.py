# -*- coding: utf-8 -*-
"""Unit tests for the pure rule modules (no browser needed)."""
import unittest

from job_copilot import classify
from job_copilot import filter as rules


class TestSalary(unittest.TestCase):
    def test_decode_glyphs(self):
        enc = "".join(chr(0xE031 + int(c)) for c in "1218")
        self.assertEqual(rules.decode_glyph_digits(enc + "K"), "1218K")

    def test_min_k(self):
        self.assertTrue(rules.is_good_salary("12-18K", 12))
        self.assertFalse(rules.is_good_salary("6-9K", 12))
        self.assertFalse(rules.is_good_salary("15-25元/时", 12))
        self.assertFalse(rules.is_good_salary("150-200元/天", 12))
        self.assertFalse(rules.is_good_salary("500-1000元/月", 12))
        self.assertTrue(rules.is_good_salary("1.5-2.5万", 12))
        self.assertFalse(rules.is_good_salary("0.8-1.0万", 12))
        self.assertTrue(rules.is_good_salary("", 12))


class TestFreshness(unittest.TestCase):
    def test_buckets(self):
        self.assertTrue(rules.is_fresh("在线"))
        self.assertTrue(rules.is_fresh("刚刚活跃"))
        self.assertTrue(rules.is_fresh("3日内活跃"))
        self.assertTrue(rules.is_fresh("今日活跃"))
        self.assertFalse(rules.is_fresh("本月活跃"))
        self.assertFalse(rules.is_fresh("3月内活跃"))
        self.assertFalse(rules.is_fresh("2026.11.02"))
        self.assertIsNone(rules.is_fresh(""))


class TestDedupe(unittest.TestCase):
    def test_pairs_and_cap(self):
        d = rules.Dedupe({
            "1": {"company": "甲公司", "title": "用户增长", "salary": "15-20K", "status": "applied"},
        }, max_per_company=2)
        self.assertTrue(d.is_dup("甲公司", "用户增长", "15-20K"))
        self.assertTrue(d.is_dup("乙公司", "用户增长", "15-20K"))
        self.assertFalse(d.is_dup("甲公司", "内容运营", "18-25K"))
        d.mark("2", "甲公司", "内容运营", "18-25K")
        self.assertTrue(d.is_dup("甲公司", "活动运营", "12-16K"))  # cap reached
        self.assertIn("1", d.applied_ids)


class TestIndustry(unittest.TestCase):
    BL = {"ecommerce": ["独立站", "跨境"], "finance": ["保险"], "big_firms": ["腾讯"]}

    def test_company_only(self):
        self.assertEqual(rules.industry_reason("某某跨境科技", "用户运营", self.BL), "ecommerce")
        # title mentions the product industry, company does not -> allowed
        self.assertEqual(rules.industry_reason("好公司", "抖音运营", self.BL), "")
        self.assertEqual(rules.industry_reason("腾讯", "运营", self.BL), "big_firms")


class TestClassify(unittest.TestCase):
    def test_categories(self):
        self.assertEqual(classify.classify("感谢投递，暂不符合岗位招录要求")["category"], "reject")
        self.assertEqual(classify.classify("我想要一份您的附件简历，您是否同意")["category"], "resume_request")
        self.assertEqual(classify.classify("你好啊，可以聊一聊~")["category"], "greeting")
        self.assertEqual(classify.classify("你上一份工作带多大的团队？")["category"], "question")
        self.assertEqual(classify.classify("")["needs_reply"], False)
        self.assertEqual(classify.classify("感谢投递，暂不符合岗位招录要求")["needs_reply"], False)


if __name__ == "__main__":
    unittest.main()
