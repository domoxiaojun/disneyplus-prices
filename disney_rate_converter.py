import json
import logging
import requests
import re
import time
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from functools import lru_cache

import os

logger = logging.getLogger(__name__)

# --- Configuration ---

# 尝试加载 .env 文件（如果存在）
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    # dotenv 不是必需的依赖
    pass

# 从环境变量获取API密钥，如果没有则使用默认值（仅用于本地测试）
API_KEYS = []

# 读取API密钥
api_key = os.getenv('API_KEY')
if api_key:
    API_KEYS.append(api_key)

API_URL_TEMPLATE = "https://openexchangerates.org/api/latest.json?app_id={}"
INPUT_JSON_PATH = 'disneyplus_prices.json' # Input JSON file path
OUTPUT_JSON_PATH = 'disneyplus_prices_processed.json' # New output file path

# Static Country Information (Using the detailed map provided previously)
COUNTRY_INFO = {
    "ME": {"name_en": "Montenegro","name_cn": "黑山","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "GD": {"name_en": "Grenada","name_cn": "格林纳达","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "LC": {"name_en": "Saint Lucia","name_cn": "圣卢西亚","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "CO": {"name_en": "Colombia","name_cn": "哥伦比亚","currency": "COP","symbol": "COP","decimal": ",","thousand": "."},
    "VC": {"name_en": "Saint Vincent and the Grenadines","name_cn": "圣文森特和格林纳丁斯","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "NO": {"name_en": "Norway","name_cn": "挪威","currency": "NOK","symbol": "NOK","decimal": ".","thousand": ","},
    "IS": {"name_en": "Iceland","name_cn": "冰岛","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "AD": {"name_en": "Andorra","name_cn": "安道尔","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "NI": {"name_en": "Nicaragua","name_cn": "尼加拉瓜","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "SK": {"name_en": "Slovakia","name_cn": "斯洛伐克","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "LV": {"name_en": "Latvia","name_cn": "拉脱维亚","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "RS": {"name_en": "Serbia","name_cn": "塞尔维亚","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "PY": {"name_en": "Paraguay","name_cn": "巴拉圭","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "JM": {"name_en": "Jamaica","name_cn": "牙买加","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "FI": {"name_en": "Finland","name_cn": "芬兰","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "EE": {"name_en": "Estonia","name_cn": "爱沙尼亚","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "CR": {"name_en": "Costa Rica","name_cn": "哥斯达黎加","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "TT": {"name_en": "Trinidad and Tobago","name_cn": "特立尼达和多巴哥","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "BA": {"name_en": "Bosnia and Herzegovina","name_cn": "波斯尼亚和黑塞哥维那","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "HU": {"name_en": "Hungary","name_cn": "匈牙利","currency": "HUF","symbol": "HUF","decimal": ".","thousand": ","},
    "MK": {"name_en": "North Macedonia","name_cn": "北马其顿","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "CL": {"name_en": "Chile","name_cn": "智利","currency": "CLP","symbol": "CLP","decimal": ",","thousand": "."},
    "KR": {"name_en": "South Korea","name_cn": "韩国","currency": "KRW","symbol": "KRW","decimal": ".","thousand": ","},
    "SR": {"name_en": "Suriname","name_cn": "苏里南","currency": "USD","symbol": "$","decimal": ",","thousand": "."},
    "UY": {"name_en": "Uruguay","name_cn": "乌拉圭","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "US": {"name_en": "United States","name_cn": "美国","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "BO": {"name_en": "Bolivia","name_cn": "玻利维亚","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "CA": {"name_en": "Canada","name_cn": "加拿大","currency": "CAD","symbol": "CA$","decimal": ".","thousand": ","},
    "UK": {"name_en": "United Kingdom","name_cn": "英国","currency": "GBP","symbol": "£","decimal": ".","thousand": ","},
    "GI": {"name_en": "Gibraltar","name_cn": "直布罗陀","currency": "GBP","symbol": "£","decimal": ".","thousand": ","},
    "SG": {"name_en": "Singapore","name_cn": "新加坡","currency": "SGD","symbol": "S$","decimal": ".","thousand": ","},
    "TR": {"name_en": "Turkey","name_cn": "土耳其","currency": "TRY","symbol": "TL","decimal": ".","thousand": ","},
    "BZ": {"name_en": "Belize","name_cn": "伯利兹","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "AG": {"name_en": "Antigua and Barbuda","name_cn": "安提瓜和巴布达","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "MX": {"name_en": "Mexico","name_cn": "墨西哥","currency": "MXN","symbol": "MX$","decimal": ".","thousand": ","},
    "FR": {"name_en": "France","name_cn": "法国","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "LU": {"name_en": "Luxembourg","name_cn": "卢森堡","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "AU": {"name_en": "Australia","name_cn": "澳大利亚","currency": "AUD","symbol": "A$","decimal": ".","thousand": ","},
    "BS": {"name_en": "Bahamas","name_cn": "巴哈马","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "SI": {"name_en": "Slovenia","name_cn": "斯洛文尼亚","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "LI": {"name_en": "Liechtenstein","name_cn": "列支敦士登","currency": "CHF","symbol": "CHF","decimal": ".","thousand": ","},
    "AR": {"name_en": "Argentina","name_cn": "阿根廷","currency": "ARS","symbol": "ARS","decimal": ",","thousand": "."},
    "PL": {"name_en": "Poland","name_cn": "波兰","currency": "PLN","symbol": "zł","decimal": ".","thousand": ","},
    "EC": {"name_en": "Ecuador","name_cn": "厄瓜多尔","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "VE": {"name_en": "Venezuela","name_cn": "委内瑞拉","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "BG": {"name_en": "Bulgaria","name_cn": "保加利亚","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "BE": {"name_en": "Belgium","name_cn": "比利时","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "BR": {"name_en": "Brazil","name_cn": "巴西","currency": "BRL","symbol": "R$","decimal": ",","thousand": "."},
    "AT": {"name_en": "Austria","name_cn": "奥地利","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "PE": {"name_en": "Peru","name_cn": "秘鲁","currency": "PEN","symbol": "PEN","decimal": ",","thousand": "."},
    "GR": {"name_en": "Greece","name_cn": "希腊","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "RO": {"name_en": "Romania","name_cn": "罗马尼亚","currency": "RON","symbol": "Lei","decimal": ".","thousand": ","},
    "PA": {"name_en": "Panama","name_cn": "巴拿马","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "MT": {"name_en": "Malta","name_cn": "马耳他","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "IE": {"name_en": "Ireland","name_cn": "爱尔兰","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "NL": {"name_en": "Netherlands","name_cn": "荷兰","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "GT": {"name_en": "Guatemala","name_cn": "危地马拉","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "ES": {"name_en": "Spain","name_cn": "西班牙","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "CZ": {"name_en": "Czech Republic","name_cn": "捷克","currency": "CZK","symbol": "CZK","decimal": ".","thousand": ","},
    "PT": {"name_en": "Portugal","name_cn": "葡萄牙","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "AL": {"name_en": "Albania","name_cn": "阿尔巴尼亚","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "DO": {"name_en": "Dominican Republic","name_cn": "多米尼加共和国","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "LT": {"name_en": "Lithuania","name_cn": "立陶宛","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "DE": {"name_en": "Germany","name_cn": "德国","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "DK": {"name_en": "Denmark","name_cn": "丹麦","currency": "DKK","symbol": "kr","decimal": ".","thousand": ","},
    "SE": {"name_en": "Sweden","name_cn": "瑞典","currency": "SEK","symbol": "SEK","decimal": ".","thousand": ","},
    "BB": {"name_en": "Barbados","name_cn": "巴巴多斯","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "NZ": {"name_en": "New Zealand","name_cn": "新西兰","currency": "NZD","symbol": "NZ$","decimal": ".","thousand": ","},
    "KN": {"name_en": "Saint Kitts and Nevis","name_cn": "圣基茨和尼维斯","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "DM": {"name_en": "Dominica","name_cn": "多米尼克","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "MC": {"name_en": "Monaco","name_cn": "摩纳哥","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "HN": {"name_en": "Honduras","name_cn": "洪都拉斯","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "IT": {"name_en": "Italy","name_cn": "意大利","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "CH": {"name_en": "Switzerland","name_cn": "瑞士","currency": "CHF","symbol": "CHF","decimal": ".","thousand": ","},
    "HR": {"name_en": "Croatia","name_cn": "克罗地亚","currency": "EUR","symbol": "€","decimal": ".","thousand": ","},
    "GY": {"name_en": "Guyana","name_cn": "圭亚那","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "TW": {"name_en": "Taiwan","name_cn": "中国台湾","currency": "TWD","symbol": "NTD","decimal": ".","thousand": ","},
    "HT": {"name_en": "Haiti","name_cn": "海地","currency": "USD","symbol": "$","decimal": ",","thousand": "."},
    "SV": {"name_en": "El Salvador","name_cn": "萨尔瓦多","currency": "USD","symbol": "$","decimal": ".","thousand": ","},
    "JP": {"name_en": "Japan","name_cn": "日本","currency": "JPY","symbol": "¥","decimal": ".","thousand": ","},
    "HK": {"name_en": "Hong Kong","name_cn": "中国香港","currency": "HKD","symbol": "HK$","decimal": ".","thousand": ","},
    # Currency defaults reflect Disney+ quotes, not necessarily local legal tender.
    "AE": {"name_en": "United Arab Emirates", "name_cn": "阿联酋", "currency": "AED", "symbol": "AED", "decimal": ".", "thousand": ","},
    "BH": {"name_en": "Bahrain", "name_cn": "巴林", "currency": "USD", "symbol": "$", "decimal": ".", "thousand": ","},
    "DZ": {"name_en": "Algeria", "name_cn": "阿尔及利亚", "currency": "DZD", "symbol": "DZD", "decimal": ".", "thousand": ","},
    "EG": {"name_en": "Egypt", "name_cn": "埃及", "currency": "EGP", "symbol": "EGP", "decimal": ".", "thousand": ","},
    "ID": {"name_en": "Indonesia", "name_cn": "印度尼西亚", "currency": "IDR", "symbol": "Rp", "decimal": ",", "thousand": "."},
    "IL": {"name_en": "Israel", "name_cn": "以色列", "currency": "ILS", "symbol": "NIS", "decimal": ".", "thousand": ","},
    "IQ": {"name_en": "Iraq", "name_cn": "伊拉克", "currency": "IQD", "symbol": "IQD", "decimal": ".", "thousand": ","},
    "JO": {"name_en": "Jordan", "name_cn": "约旦", "currency": "JOD", "symbol": "JOD", "decimal": ".", "thousand": ","},
    "KW": {"name_en": "Kuwait", "name_cn": "科威特", "currency": "USD", "symbol": "$", "decimal": ".", "thousand": ","},
    "LB": {"name_en": "Lebanon", "name_cn": "黎巴嫩", "currency": "USD", "symbol": "$", "decimal": ".", "thousand": ","},
    "MA": {"name_en": "Morocco", "name_cn": "摩洛哥", "currency": "MAD", "symbol": "MAD", "decimal": ".", "thousand": ","},
    "MY": {"name_en": "Malaysia", "name_cn": "马来西亚", "currency": "MYR", "symbol": "RM", "decimal": ".", "thousand": ","},
    "OM": {"name_en": "Oman", "name_cn": "阿曼", "currency": "USD", "symbol": "$", "decimal": ".", "thousand": ","},
    "PH": {"name_en": "Philippines", "name_cn": "菲律宾", "currency": "PHP", "symbol": "₱", "decimal": ".", "thousand": ","},
    "PS": {"name_en": "Palestine", "name_cn": "巴勒斯坦", "currency": "USD", "symbol": "$", "decimal": ".", "thousand": ","},
    "QA": {"name_en": "Qatar", "name_cn": "卡塔尔", "currency": "QAR", "symbol": "QAR", "decimal": ".", "thousand": ","},
    "SA": {"name_en": "Saudi Arabia", "name_cn": "沙特阿拉伯", "currency": "SAR", "symbol": "SAR", "decimal": ".", "thousand": ","},
    "TH": {"name_en": "Thailand", "name_cn": "泰国", "currency": "THB", "symbol": "THB", "decimal": ".", "thousand": ","},
    "TN": {"name_en": "Tunisia", "name_cn": "突尼斯", "currency": "USD", "symbol": "$", "decimal": ".", "thousand": ","},
    "ZA": {"name_en": "South Africa", "name_cn": "南非", "currency": "ZAR", "symbol": "R", "decimal": ".", "thousand": ",",
           "currency_aliases": (("r", "ZAR"),)},
}


# Plan Name Standardization Mappings
PLAN_NAME_MAP = {
    # Spanish
    "disney+ estándar con anuncios": "Disney+ Standard with Ads", "disney+ estándar": "Disney+ Standard",
    "disney+ premium": "Disney+ Premium", "miembro extra": "Extra Member",
    # Portuguese
    "disney+ padrão com anúncios": "Disney+ Standard with Ads", "disney+ padrão": "Disney+ Standard",
    "membro extra": "Extra Member",
    # French
    "disney+ standard avec pub": "Disney+ Standard with Ads", "abonné supplémentaire": "Extra Member",
     # Turkish
    "disney+ with ads": "Disney+ Standard with Ads", "disney+ without ads": "Disney+ Premium",
    # Generic
    "disney+ basic": "Disney+ Basic",
    "disney+ standard with ads": "Disney+ Standard with Ads",
    "extra gebruiker": "Extra Member",
    "extra member": "Extra Member",
}

# Currency Symbols/Codes to Standard API Codes (e.g., TWD)
# Ensure specific symbols like HK$, S$ are present and mapped correctly
CURRENCY_SYMBOLS_TO_CODES = {
    '€': 'EUR', '£': 'GBP', 'usd': 'USD', 'cad': 'CAD', 'ars': 'ARS', 'aud': 'AUD',
    'brl': 'BRL', 'clp': 'CLP', 'cop': 'COP', 'czk': 'CZK', 'dkk': 'DKK', 'hkd': 'HKD',
    'huf': 'HUF', 'jpy': 'JPY', 'mxn': 'MXN', 'nok': 'NOK', 'nzd': 'NZD', 'pen': 'PEN',
    'pln': 'PLN', 'ron': 'RON', 'sek': 'SEK', 'sgd': 'SGD', 'chf': 'CHF', 'twd': 'TWD',
    'try': 'TRY', 'krw': 'KRW',
    'lei': 'RON', 'kr': 'DKK', 'tl': 'TRY', 'zł': 'PLN', 'r$': 'BRL', 'ca$': 'CAD',
    'a$': 'AUD', 'hk$': 'HKD', 's$': 'SGD', 'mx$': 'MXN', 'nz$': 'NZD',
    'ntd': 'TWD', # Special mapping for Taiwan Dollar
    '¥': 'JPY',
    '$': 'USD'    # Keep generic $ mapping, but logic will prioritize specifics
    # Add more mappings if needed, longer/specific keys checked first due to sorting
}


# --- Functions ---

def get_exchange_rates(api_keys, url_template):
    """Fetches exchange rates using a list of API keys."""
    # (Function remains the same as V4)
    rates = None
    for key in api_keys:
        url = url_template.format(key)
        try:
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            data = response.json()
            if 'rates' in data:
                print(f"成功使用 API 密钥 ...{key[-4:]} 获取汇率")
                rates = data['rates']
                if 'USD' not in rates: rates['USD'] = 1.0
                return rates
            else:
                print(f"API 密钥 ...{key[-4:]} 可能无效或受限: {data.get('description')}")
        except requests.exceptions.RequestException as e:
            print(f"使用密钥 ...{key[-4:]} 获取汇率时出错: {e}")
        except json.JSONDecodeError:
             print(f"使用密钥 ...{key[-4:]} 解码 JSON 响应时出错")
    print("无法使用所有提供的 API 密钥获取汇率。")
    return None

def standardize_plan_name(original_name):
    """Standardizes plan names to English using the PLAN_NAME_MAP."""
    # (Function remains the same as V4)
    name_lower = original_name.lower().strip()
    if name_lower in PLAN_NAME_MAP:
        return PLAN_NAME_MAP[name_lower]
    return ' '.join(original_name.strip().split()).title()


STANDALONE_NAMES = {
    "Disney+", "Disney+ Basic", "Disney+ Standard",
    "Disney+ Standard with Ads", "Disney+ Premium",
}
_CURRENCY_MARKERS = {k: v for k, v in CURRENCY_SYMBOLS_TO_CODES.items() if k != "$"}
_CURRENCY_MARKERS.update({v["currency"].lower(): v["currency"] for v in COUNTRY_INFO.values()})
_CURRENCY_MARKERS.update({
    "nt$": "TWD", "us$": "USD", "au$": "AUD", "c$": "CAD",
    "rp": "IDR", "rm": "MYR", "₱": "PHP", "nis": "ILS", "₪": "ILS",
})
_MONTH = r"monthly|mensual|mensuel|mensal|maandelijks|monatlich|mes|mois|month"
_YEAR = r"annual|anual|annuel|jaarlijks|jährlich|yearly|year"
_PERIOD = rf"(?P<period>{_MONTH}|{_YEAR})\b"
_ADDON_LABEL = re.compile(r"(?P<label>Disney\+[^:]*?|Monthly\s*\([^)]*\))\s*:\s*", re.I)


@lru_cache(maxsize=16)
def _money_patterns(local_aliases):
    # Single-letter aliases such as ZA's R must not alter other markets.
    markers = _CURRENCY_MARKERS | dict(local_aliases)
    marker = "(?:" + "|".join(re.escape(x) for x in sorted(markers, key=len, reverse=True)) + r"|\$)"
    money = rf"(?:(?P<prefix>{marker})\s*)?(?:\$\s*)?(?P<amount>\d+(?:[.,'’\u00a0\u202f]\d+)*)(?:\s*(?P<suffix>{marker})(?![a-z]))?"
    return (
        markers,
        re.compile(rf"\b{_PERIOD}(?:\s+payment\s+plan)?\s*:\s*{money}", re.I),
        re.compile(rf"{money}\s*(?:/|por\s+|per\s+)?\s*{_PERIOD}", re.I),
        re.compile(money, re.I),
    )


def _money_value(match, country, currency_markers):
    markers = [match.group("prefix"), match.group("suffix")]
    explicit = {currency_markers[m.lower()] for m in markers if m and m != "$"}
    if len(explicit) > 1:
        return None
    currency = next(iter(explicit), country.get("currency"))
    raw = re.sub(r"['’\u00a0\u202f]", "", match.group("amount"))
    decimal = country.get("decimal", ".")
    thousands = country.get("thousand", "," if decimal == "." else ".")
    # 拉美美元报价的小数点格式与本币不同。
    if currency != country.get("currency") and currency == "USD":
        decimal, thousands = ".", ","
    raw = raw.replace(thousands, "").replace(decimal, ".")
    try:
        value = Decimal(raw)
    except InvalidOperation:
        return None
    return (value, currency) if value > 0 and currency else None


def extract_prices_and_currency(price_text, country_details):
    """解析直接报价；不把年付折合月价或第三方渠道价格当作直接报价。"""
    text = price_text.split("If you are billed through", 1)[0]
    markers, prefix_price, suffix_price, money = _money_patterns(country_details.get("currency_aliases", ()))
    matches = sorted(
        [*prefix_price.finditer(text), *suffix_price.finditer(text)],
        key=lambda match: match.start(),
    )
    values = {}
    for match in matches:
        if any(start <= match.start() < end for start, end in values.get("_spans", [])):
            continue
        period = "annual" if re.fullmatch(_YEAR, match.group("period"), re.I) else "monthly"
        values.setdefault("_spans", []).append(match.span())
        if period == "annual" and re.match(r"\s*(?:por mês|per month|/month)", text[match.end():], re.I):
            continue
        value = _money_value(match, country_details, markers)
        if value:
            values.setdefault(period, value)
    values.pop("_spans", None)
    if not values and not matches:
        # 无周期的单项报价（例如仅列币种与金额）。
        match = money.fullmatch(text.strip())
        if match and (value := _money_value(match, country_details, markers)):
            values["monthly"] = value
    currencies = {currency for _, currency in values.values()}
    if len(currencies) > 1:
        return {}, None
    return {period: amount for period, (amount, _) in values.items()}, next(iter(currencies), None)


def _addon_rates(text, country):
    """保留额外成员随基础方案变化的费率，不挑一条代表整个市场。"""
    markers, _, _, money = _money_patterns(country.get("currency_aliases", ()))
    labels = list(_ADDON_LABEL.finditer(text))
    for i, match in enumerate(labels):
        end = labels[i + 1].start() if i + 1 < len(labels) else len(text)
        quote = money.match(text[match.end():end].strip())
        if quote and (value := _money_value(quote, country, markers)):
            label = match.group("label").strip()
            label = re.sub(r"^Monthly\s*\((.*)\)$", r"\1", label, flags=re.I)
            yield label, value
    if not labels:
        prices, currency = extract_prices_and_currency(text, country)
        if prices.get("monthly"):
            yield None, (prices["monthly"], currency)


def convert_to_cny(amount, currency_code, rates):
    """Converts an amount from a given currency to CNY via USD."""
    # (Function remains the same as V4)
    if not isinstance(amount, Decimal): return None
    if not rates or not currency_code or currency_code not in rates or 'CNY' not in rates: return None
    try:
        cny_rate = Decimal(str(rates['CNY']))
        if currency_code == 'USD': cny_amount = amount * cny_rate
        else:
            original_rate = Decimal(str(rates[currency_code]))
            if original_rate == 0:
                 print(f"警告：{currency_code} 的汇率为零。")
                 return None
            usd_amount = amount / original_rate
            cny_amount = usd_amount * cny_rate
        return cny_amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except Exception as e:
        print(f"转换 {amount} {currency_code} 时出错: {e}")
        return None

def sort_by_premium_plan_cny(processed_data):
    """按“Disney+ Premium”套餐的CNY月度价格从低到高排序国家，并在JSON前面添加最便宜的10个。"""
    countries_with_plan_price = []
    countries_without_plan_price = []
    
    for country_code, country_info in processed_data.items():
        target_plan = None
        
        # 精确查找名为“Disney+ Premium”的套餐
        for plan in country_info.get('plans', []):
            if plan.get('plan_name') == "Disney+ Premium":
                target_plan = plan
                break
        
        if target_plan and target_plan.get('monthly_price_cny') is not None:
            price_cny_str = target_plan['monthly_price_cny'].replace('CNY ', '')
            try:
                price_cny = float(price_cny_str)
                countries_with_plan_price.append((country_code, price_cny, country_info, target_plan))
            except (ValueError, TypeError):
                countries_without_plan_price.append((country_code, country_info))
        else:
            countries_without_plan_price.append((country_code, country_info))
            
    # 按CNY价格排序
    countries_with_plan_price.sort(key=lambda x: x[1])
    
    # 创建排序后的结果
    sorted_data = {}
    
    # 添加Top 10摘要
    top_10_cheapest = []
    for i, (country_code, price_cny, country_info, plan) in enumerate(countries_with_plan_price[:10]):
        country_name_cn = COUNTRY_INFO.get(country_code, {}).get('name_cn', country_info.get('name_cn', country_code))
        
        top_10_cheapest.append({
            'rank': i + 1,
            'country_code': country_code,
            'country_name_cn': country_name_cn,
            'plan_name': plan.get('plan_name'),
            'original_price': plan.get('monthly_price_original'),
            'currency': plan.get('currency_code'),
            'price_cny': price_cny
        })
        
    sorted_data['_top_10_cheapest_premium_plans'] = {
        'description': '最便宜的10个Disney+ Premium套餐 (按月付)',
        'updated_at': time.strftime('%Y-%m-%d'),
        'data': top_10_cheapest
    }
    
    # 添加所有国家的数据
    for country_code, price_cny, country_info, plan in countries_with_plan_price:
        sorted_data[country_code] = country_info
        
    for country_code, country_info in countries_without_plan_price:
        sorted_data[country_code] = country_info
        
    return sorted_data

def process_prices(data, rates):
    processed = {}
    unknown_markets = []
    unparsed_markets = []
    missing_rates = set()
    for country_iso, plans in data.items():
        country = COUNTRY_INFO.get(country_iso)
        if not country:
            unknown_markets.append(country_iso)
            continue
        rows = []
        for plan in plans:
            name = standardize_plan_name(plan["plan"])
            text = plan.get("price", "")
            if name == "Extra Member":
                quotes = [
                    (f"{name} — {base}" if base else name, {"monthly": amount}, currency, "add_on", base)
                    for base, (amount, currency) in _addon_rates(text, country)
                ]
            else:
                prices, currency = extract_prices_and_currency(text, country)
                kind = "standalone" if name in STANDALONE_NAMES else (
                    "add_on" if "add-on" in name.lower() or name in {"Starz", "Paramount+ With Showtime"}
                    else "other"
                )
                quotes = [(name, prices, currency, kind, None)]
            for display_name, prices, currency, kind, base in quotes:
                if not prices:
                    continue
                if rates and currency not in rates:
                    missing_rates.add(currency)
                row = {"plan_name": display_name, "currency_code": currency, "plan_type": kind}
                if base:
                    row["base_plan"] = base
                for period in ("monthly", "annual"):
                    amount = prices.get(period)
                    row[f"{period}_price_original"] = f"{currency} {amount}" if amount is not None else None
                    converted = convert_to_cny(amount, currency, rates)
                    row[f"{period}_price_cny"] = f"CNY {converted}" if converted is not None else None
                rows.append(row)
        if rows:
            processed[country_iso] = {"name_cn": country["name_cn"], "plans": rows}
        elif plans:
            unparsed_markets.append(country_iso)
    if unknown_markets:
        logger.warning("缺少报价市场配置，未处理：%s", ", ".join(sorted(unknown_markets)))
    if unparsed_markets:
        logger.warning("未解析到有效的月付或年付报价：%s", ", ".join(sorted(unparsed_markets)))
    if missing_rates:
        logger.warning("缺少汇率，仍保留原币报价：%s", ", ".join(sorted(missing_rates)))
    return sort_by_premium_plan_cny(processed)


def main():
    if not API_KEYS:
        raise SystemExit("请在环境变量或 .env 中配置 API_KEY")
    rates = get_exchange_rates(API_KEYS, API_URL_TEMPLATE)
    if not rates or not rates.get("CNY"):
        raise SystemExit("无法取得有效的人民币汇率，未写入价格文件")
    with open(INPUT_JSON_PATH, encoding="utf-8") as stream:
        data = json.load(stream)
    result = process_prices(data, rates)
    if not result["_top_10_cheapest_premium_plans"]["data"]:
        raise SystemExit("未解析出可用的 Premium 报价，未写入价格文件")
    temp_path = f"{OUTPUT_JSON_PATH}.tmp"
    with open(temp_path, "w", encoding="utf-8") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    os.replace(temp_path, OUTPUT_JSON_PATH)


if __name__ == "__main__":
    main()
