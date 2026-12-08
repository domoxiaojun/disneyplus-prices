#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Disney+ 价格变化检测器
检测最新价格与上次价格的变化，生成changelog
"""

import json
import os
import re
from datetime import datetime
from typing import Dict, List, Tuple, Optional
from decimal import Decimal, InvalidOperation

import glob

class DisneyPriceChangeDetector:
    def __init__(self):
        self.current_file = "disneyplus_prices_processed.json"
        self.changelog_file = "CHANGELOG.md"
        self.summary_dir = "summaries"

    def _archive_sort_key(self, file_path: str) -> str:
        match = re.search(r'disneyplus_prices_processed_(\d{8})_(\d{6})\.json$', os.path.basename(file_path))
        if match:
            return f"{match.group(1)}{match.group(2)}"
        return ""

    def _parse_cny_value(self, value) -> Optional[float]:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            match = re.search(r'-?\d+(?:\.\d+)?', value.replace(',', ''))
            if match:
                return float(match.group(0))
        return None

    def _extract_price_entries(self, data: Dict) -> Dict:
        prices = {}

        for country, country_data in data.items():
            if str(country).startswith('_') or not isinstance(country_data, dict):
                continue

            plans = country_data.get('plans', [])
            if not isinstance(plans, list):
                continue

            country_name = country_data.get('name_cn') or country_data.get('country_name') or country

            for plan in plans:
                if not isinstance(plan, dict):
                    continue

                plan_name = plan.get('plan_name') or plan.get('plan')
                if not plan_name:
                    continue

                candidates = [
                    ('monthly', '月付', plan.get('monthly_price_cny'), plan.get('monthly_price_original'), plan.get('currency_code')),
                    ('annual', '年付', plan.get('annual_price_cny'), plan.get('annual_price_original'), plan.get('currency_code')),
                ]

                if 'price_cny' in plan:
                    candidates.append((
                        'price',
                        '',
                        plan.get('price_cny'),
                        plan.get('price_original'),
                        plan.get('currency'),
                    ))

                for period, period_label, price_cny, price_original, currency in candidates:
                    native = self._native_price(price_original, currency)
                    if native is None:
                        continue
                    display_plan = f"{plan_name}（{period_label}）" if period_label else plan_name
                    key = (country, " ".join(plan_name.casefold().split()), period)
                    prices[key] = {
                        'country': country,
                        'country_name': country_name,
                        'plan': display_plan,
                        'price_cny': self._parse_cny_value(price_cny),
                        'price_original': f"{native[0]} {native[1]}",
                        'native': native,
                        'currency': native[0],
                    }

        return prices

    def find_latest_archive_file(self) -> Optional[str]:
        """查找最新的归档价格文件"""
        # 查找archive目录下的所有processed文件
        pattern = "archive/**/disneyplus_prices_processed_*.json"
        archive_files = glob.glob(pattern, recursive=True)
        
        if not archive_files:
            print("没有找到历史归档文件")
            return None

        # 按完整时间戳倒序查找，跳过只有 _top_10 空壳的无效归档。
        archive_files.sort(key=self._archive_sort_key, reverse=True)
        for archive_file in archive_files:
            archive_data = self.load_price_data(archive_file)
            if self._extract_price_entries(archive_data):
                print(f"找到最新有效归档文件: {archive_file}")
                return archive_file
            print(f"跳过无有效套餐价格的归档文件: {archive_file}")

        print("没有找到包含有效套餐价格的历史归档文件")
        return None
    
    def load_price_data(self, file_path: str) -> Dict:
        """加载价格数据"""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            print(f"文件不存在: {file_path}")
            return {}
        except json.JSONDecodeError:
            print(f"JSON格式错误: {file_path}")
            return {}
    
    @staticmethod
    def _native_price(value, currency):
        if value is None:
            return None
        text = str(value).strip()
        explicit = re.fullmatch(r"([A-Za-z]{3})\s+(.+)", text)
        if explicit:
            currency, text = explicit.groups()
        if not isinstance(currency, str) or not re.fullmatch(r"[A-Za-z]{3}", currency):
            return None
        try:
            amount = Decimal(text.replace(",", ""))
        except InvalidOperation:
            return None
        return (currency.upper(), amount) if amount.is_finite() and amount > 0 else None

    def compare_prices(self, old_data: Dict, new_data: Dict, previous_raw: Dict | None = None) -> List[Dict]:
        """用本币金额判断调价；只把 CNY 变化计入折算项。"""
        old_prices = self._extract_price_entries(old_data)
        if previous_raw:
            from disney_rate_converter import process_prices

            # 重解析旧原始快照，避免解析修复被误报为促销或新方案。
            reparsed = self._extract_price_entries(process_prices(previous_raw, {}))
            for key, price in reparsed.items():
                original = old_prices.get(key)
                if original and original["native"] == price["native"]:
                    price["price_cny"] = original["price_cny"]
            old_prices = reparsed

        new_prices = self._extract_price_entries(new_data)
        changes = []
        for key in sorted(old_prices.keys() | new_prices.keys()):
            old, new = old_prices.get(key), new_prices.get(key)
            current = new or old
            old_cny = old['price_cny'] if old else None
            new_cny = new['price_cny'] if new else None
            previous = old['native'] if old else None
            latest = new['native'] if new else None
            change_amount = None
            change_percent = None
            if not old:
                kind = 'new_plan'
            elif not new:
                kind = 'removed_plan'
            elif previous[0] != latest[0]:
                kind = 'currency_change'
            elif previous[1] != latest[1]:
                kind = 'price_change'
                change_amount = float(latest[1] - previous[1])
                change_percent = float((latest[1] / previous[1] - 1) * 100)
            elif old_cny is not None and new_cny is not None and old_cny != new_cny:
                kind = 'fx_change'
            else:
                continue
            changes.append({
                'country': current['country'],
                'country_name': current['country_name'],
                'plan': current['plan'],
                'type': kind,
                'old_price_cny': old_cny,
                'new_price_cny': new_cny,
                'old_price_original': old['price_original'] if old else None,
                'price_original': new['price_original'] if new else None,
                'currency': current['currency'],
                'change_amount': change_amount,
                'change_percent': change_percent,
            })
        return changes

    def generate_changelog_content(self, changes: List[Dict], date: str) -> str:
        if not changes:
            return f"## {date}\n\n✅ **无价格变化** - 未发现当地报价或人民币折算变化\n\n"
        groups = [
            ("📈 本币涨价", [c for c in changes if c['type'] == 'price_change' and c['change_amount'] > 0]),
            ("📉 本币降价", [c for c in changes if c['type'] == 'price_change' and c['change_amount'] < 0]),
            ("🔄 报价币种变化（不计作涨跌）", [c for c in changes if c['type'] == 'currency_change']),
            ("🆕 新收录报价", [c for c in changes if c['type'] == 'new_plan']),
            ("❌ 不再收录的报价", [c for c in changes if c['type'] == 'removed_plan']),
        ]
        fx = sum(c['type'] == 'fx_change' for c in changes)
        content = f"## {date}\n\n📊 **变化概览**: {len(changes)} 项变化\n"
        if fx:
            content += f"- 💱 仅人民币折算变化: {fx} 项（本币未变，明细见 JSON）\n"
        for title, items in groups:
            if items:
                content += f"- {title}: {len(items)} 项\n"
        for title, items in groups:
            if items:
                content += f"\n### {title}\n\n"
                for c in items:
                    old = c['old_price_original'] or "—"
                    new = c['price_original'] or "—"
                    content += f"- **{c['country_name']} ({c['country']}) - {c['plan']}**: {old} → {new}\n"
        return content + "\n"

    def update_changelog(self, new_content: str):
        """更新changelog文件"""
        if not os.path.exists(self.changelog_file):
            # 如果文件不存在，创建初始模板
            initial_content = """# Disney+ 价格变化记录

此文件记录 Disney+ 各国套餐价格的变化历史。

> 📊 **说明**：价格变化自动检测功能已启用，每次爬虫运行后都会对比上次的价格数据，生成详细的变化报告。

## 📁 历史归档

| 年月 | 归档文件 | 变化次数 |
|------|----------|----------|
| - | 暂无归档 | - |

---

## 📅 当前月份记录

### """ + datetime.now().strftime('%Y年%m月') + """

"""
            with open(self.changelog_file, 'w', encoding='utf-8') as f:
                f.write(initial_content + new_content + "\n")
            print(f"✅ 创建新的 Changelog: {self.changelog_file}")
            return
        
        # 读取现有内容
        with open(self.changelog_file, 'r', encoding='utf-8') as f:
            existing_content = f.read()
        
        # 查找当前月份记录的位置
        current_month = datetime.now().strftime('%Y年%m月')
        month_header_pattern = f"### {current_month}"
        
        if month_header_pattern in existing_content:
            # 在当前月份标题后插入新内容
            parts = existing_content.split(month_header_pattern, 1)
            if len(parts) == 2:
                # 查找下一个月份标题或文件结束
                after_header = parts[1]
                next_month_match = re.search(r'\n### \d{4}年\d{2}月', after_header)
                
                if next_month_match:
                    # 在下一个月份标题前插入
                    insert_pos = next_month_match.start()
                    before_next = after_header[:insert_pos]
                    after_next = after_header[insert_pos:]
                    updated_content = parts[0] + month_header_pattern + "\n\n" + new_content + before_next + after_next
                else:
                    # 在文件末尾插入
                    # 清理现有的"暂无记录"文本
                    cleaned_after = re.sub(r'\n\*本月暂无价格变化记录\*\s*', '\n', after_header)
                    updated_content = parts[0] + month_header_pattern + "\n\n" + new_content + cleaned_after
            else:
                updated_content = existing_content + "\n" + new_content
        else:
            # 添加新月份标题和内容
            updated_content = existing_content + f"\n### {current_month}\n\n" + new_content
        
        with open(self.changelog_file, 'w', encoding='utf-8') as f:
            f.write(updated_content)
        
        print(f"✅ Changelog已更新: {self.changelog_file}")
    
    def generate_summary_json(self, changes: List[Dict], date: str):
        """生成变化摘要JSON文件"""
        summary = {
            'date': date,
            'timestamp': datetime.now().isoformat(),
            'total_changes': len(changes),
            'price_increases': len([c for c in changes if c['type'] == 'price_change' and c['change_amount'] > 0]),
            'price_decreases': len([c for c in changes if c['type'] == 'price_change' and c['change_amount'] < 0]),
            'new_plans': len([c for c in changes if c['type'] == 'new_plan']),
            'removed_plans': len([c for c in changes if c['type'] == 'removed_plan']),
            'fx_changes': sum(c['type'] == 'fx_change' for c in changes),
            'currency_changes': sum(c['type'] == 'currency_change' for c in changes),
            'changes': changes
        }
        
        summary_file = os.path.join(
            self.summary_dir,
            f"disney_price_changes_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
        )
        os.makedirs(self.summary_dir, exist_ok=True)
        with open(summary_file, 'w', encoding='utf-8') as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)

        print(f"✅ 变化摘要已生成: {summary_file}")
        return summary_file
    
    def detect_and_report_changes(self) -> Tuple[int, str]:
        """主函数：检测价格变化并生成报告"""
        print("🔍 开始检测 Disney+ 价格变化...")
        
        # 检查当前价格文件是否存在
        if not os.path.exists(self.current_file):
            print(f"❌ 当前价格文件不存在: {self.current_file}")
            return 0, ""
        
        # 查找最新的归档文件
        latest_archive = self.find_latest_archive_file()
        if not latest_archive:
            print("⚠️ 没有历史数据，跳过价格对比")
            # 即使没有历史数据，也生成一个空的摘要文件
            date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            summary = {
                'date': date,
                'timestamp': datetime.now().isoformat(),
                'total_changes': 0,
                'price_increases': 0,
                'price_decreases': 0,
                'new_plans': 0,
                'removed_plans': 0,
                'changes': [],
                'note': '首次运行或无历史数据，跳过价格对比'
            }
            summary_file = os.path.join(
                self.summary_dir,
                f"disney_price_changes_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json",
            )
            os.makedirs(self.summary_dir, exist_ok=True)
            with open(summary_file, 'w', encoding='utf-8') as f:
                json.dump(summary, f, ensure_ascii=False, indent=2)
            print(f"✅ 生成初始摘要文件: {summary_file}")
            return 0, summary_file
        
        # 加载数据
        old_data = self.load_price_data(latest_archive)
        new_data = self.load_price_data(self.current_file)
        
        if not old_data or not new_data:
            print("❌ 数据加载失败")
            return 0, ""

        if not self._extract_price_entries(old_data):
            print("❌ 历史 processed 数据没有可对比的套餐价格")
            return 0, ""

        if not self._extract_price_entries(new_data):
            print("❌ 当前 processed 数据没有可对比的套餐价格")
            return 0, ""
        
        # 对比价格
        raw_archive = latest_archive.replace("disneyplus_prices_processed_", "disneyplus_prices_")
        previous_raw = self.load_price_data(raw_archive) if os.path.isfile(raw_archive) else None
        changes = self.compare_prices(old_data, new_data, previous_raw)
        
        # 生成报告
        date = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        changelog_content = self.generate_changelog_content(changes, date)
        
        # 更新changelog
        self.update_changelog(changelog_content)
        
        # 生成摘要JSON
        summary_file = self.generate_summary_json(changes, date)
        
        print(f"✅ Disney+ 价格变化检测完成，发现 {len(changes)} 项变化")
        return len(changes), summary_file


if __name__ == "__main__":
    detector = DisneyPriceChangeDetector()
    changes_count, summary_file = detector.detect_and_report_changes()
    
    # 检查是否需要执行 CHANGELOG 归档
    now = datetime.now()
    if now.day <= 3:  # 每月前3天检查归档
        print("\n🗂️ 检查 CHANGELOG 归档需求...")
        try:
            import subprocess
            import sys
            
            # 使用当前 Python 解释器来运行归档脚本
            result = subprocess.run([sys.executable, 'disney_changelog_archiver.py'], 
                                  capture_output=True, text=True, encoding='utf-8')
            if result.returncode == 0:
                print("✅ CHANGELOG 归档检查完成")
                if result.stdout.strip():
                    print(result.stdout.strip())
            else:
                print(f"⚠️ CHANGELOG 归档失败: {result.stderr}")
        except Exception as e:
            print(f"⚠️ 执行 CHANGELOG 归档时出错: {e}")
    
    # 输出结果供GitHub Actions使用
    github_output = os.environ.get('GITHUB_OUTPUT')
    if github_output and github_output != '/dev/stdout':
        with open(github_output, 'a') as f:
            f.write(f"changes_count={changes_count}\n")
            f.write(f"summary_file={summary_file}\n")
    else:
        # 如果不在 GitHub Actions 环境中，输出到标准输出
        print(f"changes_count={changes_count}")
        print(f"summary_file={summary_file}")
