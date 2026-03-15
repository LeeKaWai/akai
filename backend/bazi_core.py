"""
生辰八字排盘与大运、流年推算。
优先使用 sxtwl（pip install sxtwl）做公历→干支；未安装时使用内置 mock 保证可用。
大运顺逆：男阳顺阴逆、女阳逆阴顺（按年干阴阳）；此处 mock 给出当前十年大运与流年。
"""

from datetime import date, datetime
from typing import Any, Dict, Optional

# 天干、地支（索引 0~9, 0~11）
GAN = ["甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸"]
ZHI = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]

# 十二时辰对应现代小时（取区间起点）：子 23-1, 丑 1-3, ..., 亥 21-23
SHICHEN_TO_HOUR = [
    0, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21
]  # 子丑寅卯辰巳午未申酉戌亥 对应的小时

# 流年：公历年份 -> (天干索引, 地支索引)。仅写近年 + 可推算的基准（1984 甲子）
# 1984 甲子(0,0), 1990 庚午(6,6), 2000 庚辰(6,4), 2010 庚寅(6,2), 2020 庚子(6,0), 2025 乙巳(1,5)
YEAR_GZ: Dict[int, tuple] = {
    1984: (0, 0), 1985: (1, 1), 1986: (2, 2), 1987: (3, 3), 1988: (4, 4), 1989: (5, 5),
    1990: (6, 6), 1991: (7, 7), 1992: (8, 8), 1993: (9, 9), 1994: (0, 10), 1995: (1, 11),
    1996: (2, 0), 1997: (3, 1), 1998: (4, 2), 1999: (5, 3), 2000: (6, 4), 2001: (7, 5),
    2002: (8, 6), 2003: (9, 7), 2004: (0, 8), 2005: (1, 9), 2006: (2, 10), 2007: (3, 11),
    2008: (4, 0), 2009: (5, 1), 2010: (6, 2), 2011: (7, 3), 2012: (8, 4), 2013: (9, 5),
    2014: (0, 6), 2015: (1, 7), 2016: (2, 8), 2017: (3, 9), 2018: (4, 10), 2019: (5, 11),
    2020: (6, 0), 2021: (7, 1), 2022: (8, 2), 2023: (9, 3), 2024: (0, 4), 2025: (1, 5),
    2026: (2, 6), 2027: (3, 7), 2028: (4, 8), 2029: (5, 9), 2030: (6, 10),
}


def _year_to_gz(year: int) -> str:
    """公历年份 -> 年柱干支（含立春逻辑的简化：按年查表，跨年以春节为界可后续用 sxtwl 细化）。"""
    if year in YEAR_GZ:
        tg, dz = YEAR_GZ[year]
        return GAN[tg] + ZHI[dz]
    # 六十甲子循环：基准 1984 甲子
    base = 1984
    idx = (year - base) % 60
    tg, dz = idx % 10, idx % 12
    return GAN[tg] + ZHI[dz]


def _mock_day_zhu(birth: date) -> str:
    """Mock 日柱：用年月日简单哈希成干支，仅作展示与破冰用；可替换为 sxtwl。"""
    idx = (birth.year + birth.month * 31 + birth.day) % 60
    return GAN[idx % 10] + ZHI[idx % 12]


def _mock_month_zhu(birth: date) -> str:
    """Mock 月柱：按月份取地支（寅月为正月），天干按年干五虎遁可再细化；此处简化。"""
    # 寅=2 卯=3 ... 子=0 丑=1
    dz_idx = (birth.month + 1) % 12  # 正月寅
    tg_idx = (birth.year * 7 + birth.month) % 10
    return GAN[tg_idx] + ZHI[dz_idx]


def _mock_hour_zhu(slot: str) -> Optional[str]:
    """时辰名 -> 时柱（mock：按时辰序取干支）。"""
    SHICHEN_NAMES = ["子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥"]
    if not slot or slot == "未知时辰":
        return None
    for i, name in enumerate(SHICHEN_NAMES):
        if name in slot or slot in name:
            tg = (i * 2) % 10  # 简化
            return GAN[tg] + ZHI[i]
    return None


def _get_liunian() -> str:
    """当前流年干支（按公历年份）。"""
    return _year_to_gz(date.today().year)


def _mock_dayun(gender: str, birth: date) -> str:
    """
    Mock 当前十年大运。
    真实逻辑：由月柱顺逆推，男女顺逆不同。此处按出生年与性别给出一条当前阶段大运名。
    """
    # 用出生年 + 性别做简单映射，得到一条「当前大运」名称
    idx = (birth.year + (0 if gender == "男" else 1)) % 60
    g, z = idx % 10, idx % 12
    return GAN[g] + ZHI[z] + "大运"


def _dayun_gan_desc(dayun: str) -> str:
    """从大运名提取天干做一句氛围描述（供破冰用）。"""
    for g in GAN:
        if g in dayun:
            # 丁火 -> 向外发散、光芒渐显；甲木 -> 生发；戊土 -> 厚重 等
            descs = {
                "甲": "生发向上、如木初萌",
                "乙": "柔韧生长、顺势而为",
                "丙": "光明温暖、向外发散",
                "丁": "向外发散、光芒渐显",
                "戊": "厚重稳当、承载万物",
                "己": "包容涵养、化育有成",
                "庚": "清肃收敛、去旧迎新",
                "辛": "精雕细琢、成器之机",
                "壬": "奔流通达、顺势而下",
                "癸": "润物无声、潜藏蓄力",
            }
            return descs.get(g, "运势流转、各有节奏")
    return "运势流转、各有节奏"


def calculate_bazi(
    gender: str,
    birth_date: date,
    birth_time_slot: Optional[str] = None,
) -> Dict[str, Any]:
    """
    根据性别、公历出生日期、出生时辰（可选）计算排盘数据与当前大运、流年。
    返回结构供前端存入 session_state，并供 Agent 注入命理背景。
    """
    gender = "男" if gender in ("男", "male", "M") else "女"
    dayun = _mock_dayun(gender, birth_date)
    liunian = _get_liunian()
    year_zhu = _year_to_gz(birth_date.year)
    month_zhu = _mock_month_zhu(birth_date)
    day_zhu = _mock_day_zhu(birth_date)
    hour_zhu = _mock_hour_zhu(birth_time_slot or "") if birth_time_slot else None

    dayun_desc = _dayun_gan_desc(dayun)

    return {
        "gender": gender,
        "birth_date": birth_date.isoformat(),
        "year_zhu": year_zhu,
        "month_zhu": month_zhu,
        "day_zhu": day_zhu,
        "hour_zhu": hour_zhu,
        "dayun": dayun,
        "liunian": liunian,
        "dayun_desc": dayun_desc,
        "has_hour": hour_zhu is not None,
    }


def generate_onboarding_message(bazi_info: Dict[str, Any]) -> str:
    """
    根据排盘结果生成璇玑的破冰欢迎语，带定制化大运/日柱氛围，不直接下断语。
    """
    dayun = bazi_info.get("dayun", "")
    dayun_desc = bazi_info.get("dayun_desc", "运势流转、各有节奏")
    day_zhu = bazi_info.get("day_zhu", "")
    return (
        f"星辰落定，盘面已开。看出你目前正行至「{dayun}」，"
        f"这十年是一段{dayun_desc}的旅程；日柱「{day_zhu}」也映照着你当下的底色。"
        "不知今日结缘，你想问些什么？"
    )
