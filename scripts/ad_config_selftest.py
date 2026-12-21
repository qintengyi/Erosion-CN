#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""广告配置键名分类器回归（对应 Swift 侧 AdConfigEngine.tokens / isAdToken / propose）。

跑法：python scripts/ad_config_selftest.py
规则与 AdCacheBlockerView.swift 中的实现一一对应，改了那边必须同步这里。
"""
import re

AD_EXACT = {
    "ad", "ads", "adv", "advert", "adverts", "advertise", "advertiser", "advertising",
    "advertorial", "splash", "splashad", "launchad", "openscreen", "openscreenad",
    "gdt", "csj", "pangle", "gromore", "sigmob", "topon", "tradplus", "mintegral",
    "applovin", "ironsource", "vungle", "inmobi", "chartboost", "tapjoy", "mopub",
    "kuaishouad", "buadsdk", "ksadsdk", "ysadv", "ubix", "ubixad", "mglaunchad", "lmad",
}

AD_NEGATIVE = {
    "adapt", "adapts", "adaptive", "adaptor", "adapter", "add", "adds", "adding",
    "address", "addresses", "admin", "admini", "advance", "advanced", "adventure",
    "adult", "adsorb", "adhesion", "adjust", "adjusts", "adjusted", "adjustment",
    "adorn", "adopt", "adopted", "adobe", "adu", "adx",
}

ZEROISH = {
    "count", "counts", "cnt", "max", "maximum", "limit", "limits", "times",
    "countdown", "showcount", "shownum", "frequency", "freq", "num",
}


def tokens(raw: str):
    out, cur = [], ""
    chars = list(raw)

    def flush():
        nonlocal cur
        if cur:
            out.append(cur.lower())
            cur = ""

    for i, c in enumerate(chars):
        if c in "_-./: ":
            flush()
            continue
        if c.isdigit():
            flush()
            continue
        if c.isupper():
            prev = i > 0 and (chars[i - 1].islower() or chars[i - 1].isdigit())
            nxt = (i + 1) < len(chars) and chars[i + 1].islower()
            if prev or (nxt and cur):
                flush()
        cur += c
    flush()
    return out


def is_ad_token(t: str) -> bool:
    if not t:
        return False
    if t in AD_EXACT:
        return True
    if "splash" in t or "launchad" in t or "openscreen" in t:
        return True
    if len(t) > 2 and t.startswith("ad") and t not in AD_NEGATIVE:
        return True
    return False


def key_looks_like_ad(key: str) -> bool:
    return any(is_ad_token(t) for t in tokens(key))


def key_is_counter(key: str) -> bool:
    return bool(set(tokens(key)) & ZEROISH)


def propose(key: str, value, aggressive: bool, context: str = None):
    """返回 (kind, newvalue) 或 None；镜像 Swift 的 NSNumber/NSString 分支。
    key = 叶子键名，context = 带父级的完整键路径（默认等于 key）。"""
    ctx = context if context is not None else key
    ad_key = key_looks_like_ad(key) or key_looks_like_ad(ctx)
    if isinstance(value, bool):
        return ("bool", False) if (ad_key and value) else None
    if isinstance(value, (int, float)):
        if ad_key and key_is_counter(key) and value != 0:
            return ("number", 0)
        return None
    if isinstance(value, str):
        if not aggressive or not ad_key:
            return None
        if not value.lower().startswith("http"):
            return None
        return ("string", "")
    return None


# (键名, 值, 是否强化, 期望：None 表示不动，否则 (kind, newvalue))
CASES = [
    # —— 真机实拍 / 强证据：必须命中 ——
    ("isAdSwitchOn", True, False, ("bool", False)),
    ("ad_config", True, False, ("bool", False)),
    ("bottomflow_ad_config", True, False, ("bool", False)),
    ("MPSplashConfigUtil", True, False, ("bool", False)),
    ("HOME_PAGE_AD_SWITCH", True, False, ("bool", False)),
    ("MAYLaunchADMaxShowCount", 3, False, ("number", 0)),
    ("splashMaxShowCount", 3, False, ("number", 0)),
    ("newSplashShowCount", 5, False, ("number", 0)),
    ("adShowTimes", 2, False, ("number", 0)),
    ("MAYLaunchADMaxShowCountManager", 1, False, ("number", 0)),
    ("TADSplashConfig", True, False, ("bool", False)),
    ("LMLaunchAdConfig", True, False, ("bool", False)),
    ("QKCameraFloatADConfig", True, False, ("bool", False)),
    ("adEnable", True, False, ("bool", False)),
    ("adsEnabled", True, False, ("bool", False)),
    ("isSplashOpen", True, False, ("bool", False)),
    ("AdConfig", True, False, ("bool", False)),
    ("ADDocuments", True, False, ("bool", False)),
    ("GDTAdCache", True, False, ("bool", False)),
    ("ysadvSplashSwitch", True, False, ("bool", False)),
    # —— 字符串：只在强化模式下置空，且必须是 http 开头 + 广告键 ——
    ("adConfigUrl", "https://api.example.com/ad/preload", False, None),
    ("adConfigUrl", "https://api.example.com/ad/preload", True, ("string", "")),
    ("LMAD_ConfigURL", "https://ads.example.com/conf", True, ("string", "")),
    ("homeLaunchADUpdateADIDKey", "abc123", True, None),
    ("adVersion", "1.2.3", True, None),
    # —— 时间 / 间隔类：绝不能归零（会让广告刷得更勤）——
    ("homeLaunchADUpdateTime", 1700000000, False, None),
    ("adRefreshInterval", 30, False, None),
    ("splashDelay", 5, False, None),
    # —— 对抗样本：绝不能命中（误伤 = 改坏业务 / 闪退）——
    ("adaptToIPadSwitchName", True, False, None),
    ("adaptiveLaunchMode", True, False, None),
    ("uploadSwitch", True, False, None),
    ("downloadSwitch", True, False, None),
    ("concurrentDownloadSwitch", True, False, None),
    ("loadConfig", True, False, None),
    ("loadConfigFromFile", True, False, None),
    ("isLoadConfig", True, False, None),
    ("readSetting", True, False, None),
    ("headerHeight", 44, False, None),
    ("badgeCount", 9, False, None),
    ("addressBookSwitch", True, False, None),
    ("adminPanelSwitch", True, False, None),
    ("advanceModeSwitch", True, False, None),
    ("threadCacheSwitch", True, False, None),
    ("ShareSwitch", True, False, None),
    ("MessageSwitch", True, False, None),
    ("locationUploadSwitch", True, False, None),
    ("clipboard_autoread_switch", True, False, None),
    ("bespreadSwitch", True, False, None),
    ("appBackThreadSetting", True, False, None),
    # —— 嵌套上下文：父级带广告词也算（JSON 里常见 {"adConfig": {"enable": true}}）——
    ("enable", True, False, ("bool", False), "adConfig.enable"),
    ("splashShownCount", 2, False, ("number", 0), "launchAd.splashShownCount"),
    ("enable", True, False, None, "general.enable"),
    ("enable", True, False, None, "user.upload.enable"),
]

CASES_CTX = 5  # 元组长度到 5 时，第 5 位是 context


def main():
    fails = 0
    for case in CASES:
        key, value, aggressive, expect = case[:4]
        context = case[4] if len(case) == CASES_CTX else None
        got = propose(key, value, aggressive, context)
        ok = (got == expect)
        if not ok:
            fails += 1
        tag = "ok  " if ok else "FAIL"
        print("%s  %-32s %-26s 强化=%-5s ctx=%-22s 期望=%-18s 实际=%s" % (
            tag, key, repr(value)[:24], aggressive, (context or "-")[:22],
            str(expect), str(got)))

    pos = [c for c in CASES if c[3] is not None]
    neg = [c for c in CASES if c[3] is None]
    print("\n应命中样本 %d 条，不应命中样本 %d 条" % (len(pos), len(neg)))
    if fails:
        print("结果：失败 %d 条" % fails)
        raise SystemExit(1)
    print("结果：全部通过（0 漏判 / 0 误判）")


if __name__ == "__main__":
    main()
