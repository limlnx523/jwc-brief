# -*- coding: utf-8 -*-
"""
浙江师范大学本科生实践创新管理系统 公开竞赛条目监控

用法:
    python fetch_sjcx.py --no-push   抓取、对比、写 Obsidian（不推送微信）
    python fetch_sjcx.py --baseline  只更新基线，不写库
    python fetch_sjcx.py --dry       只抓取并打印，不保存状态、不写库

说明:
    sjcx.zjnu.edu.cn 的“我的项目”“学分认定”等个人页面需要登录；
    本脚本只监控无需登录即可读取的公开竞赛条目。
"""

import io
import json
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

NL = chr(10)
BASE = "https://sjcx.zjnu.edu.cn"
API = BASE + "/prod-api/home/notice/list"
ROOT = os.path.dirname(os.path.abspath(__file__))
STATE_PATH = os.path.join(ROOT, "sjcx_state.json")
VAULT_DIR = os.path.join(
    r"F:\Document\Obsidian\University\University\学业规划\教务处简报",
    "实践创新系统",
)
TZ_CN = timezone(timedelta(hours=8))


def now_cn():
    return datetime.now(TZ_CN)


def make_opener():
    ctx = ssl._create_unverified_context()
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=ctx),
    )
    opener.addheaders = [
        (
            "User-Agent",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
        ),
        ("Accept-Language", "zh-CN,zh;q=0.9"),
        ("Accept", "application/json, text/plain, */*"),
    ]
    return opener


OPENER = make_opener()


def fetch_json(url, retries=3, timeout=25):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url)
            with OPENER.open(req, timeout=timeout) as r:
                raw = r.read()
            data = json.loads(raw.decode("utf-8", "ignore"))
            if data.get("code") != 0:
                raise RuntimeError(data.get("msg") or "接口返回错误")
            return data
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(1.5 * (i + 1))
    raise RuntimeError("抓取失败 %s: %s" % (url, last))


def load_state():
    if not os.path.exists(STATE_PATH):
        return {"seen": {}}
    with io.open(STATE_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_state(state):
    tmp = STATE_PATH + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write(NL)
    os.replace(tmp, STATE_PATH)


def item_key(item):
    return "|".join(
        str(value)
        for value in (
            item.get("competitionId", item.get("id", "")),
            item.get("name", item.get("title", "")),
            item.get("publishTime", item.get("published_at", "")),
            item.get("status", ""),
        )
    )


def grade_label(value):
    return {10: "国家级", 20: "省级", 30: "校级"}.get(value, "竞赛条目")


def detail_url(competition_id):
    return (
        BASE
        + "/home/competition/detail?"
        + urllib.parse.urlencode({"competitionId": competition_id})
    )


def fetch_all():
    page_num = 1
    page_size = 100
    records = []
    total = None
    while True:
        query = urllib.parse.urlencode({"pageNum": page_num, "pageSize": page_size})
        data = fetch_json(API + "?" + query)["data"]
        batch = data.get("records") or []
        records.extend(batch)
        total = int(data.get("total") or len(records))
        if not batch or len(records) >= total:
            break
        page_num += 1
    return records, total


def normalize(item):
    pub = (item.get("publishTime") or "").strip()
    competition_id = item.get("competitionId")
    return {
        "id": competition_id,
        "title": (item.get("name") or "").strip(),
        "date": pub[:10],
        "published_at": pub,
        "grade": grade_label(item.get("grade")),
        "status": item.get("status"),
        "url": detail_url(competition_id),
    }


def build_report(new_items, total):
    day = now_cn().strftime("%Y-%m-%d")
    lines = [
        "# 实践创新系统简报 · %s" % day,
        "",
        "抓取时间：%s ｜ 公开竞赛条目 %d 条" % (now_cn().strftime("%Y-%m-%d %H:%M"), total),
        "",
    ]
    if new_items:
        lines += ["## ⭐ 新增或状态变化", ""]
        for item in sorted(new_items, key=lambda x: x["published_at"], reverse=True):
            lines += [
                "- **%s**（%s｜%s）" % (item["title"], item["grade"], item["date"]),
                "  " + item["url"],
                "",
            ]
        lines += ["合计新增或状态变化 **%d** 条。" % len(new_items), ""]
    else:
        lines += ["**本次没有新增或状态变化。**", ""]
    lines += [
        "> “我的项目”和“学分认定”需登录，本脚本不抓取个人页面；如有已登录会话，请人工查看。",
    ]
    return NL.join(lines)


def write_vault(report):
    os.makedirs(VAULT_DIR, exist_ok=True)
    day_file = os.path.join(VAULT_DIR, now_cn().strftime("%Y-%m-%d") + ".md")
    if not os.path.exists(day_file):
        head = [
            "# 实践创新系统简报 %s" % now_cn().strftime("%Y-%m-%d"),
            "",
            "> 由 Codex 自动生成，监控 sjcx.zjnu.edu.cn 的公开竞赛条目。",
            "",
        ]
        with io.open(day_file, "w", encoding="utf-8") as f:
            f.write(NL.join(head))
    with io.open(day_file, "a", encoding="utf-8") as f:
        f.write(NL + "---" + NL + NL + report + NL)
    with io.open(os.path.join(VAULT_DIR, "最新简报.md"), "w", encoding="utf-8") as f:
        f.write(report + NL)
    return day_file


def main():
    argv = sys.argv[1:]
    baseline = "--baseline" in argv
    dry = "--dry" in argv

    state = load_state()
    existing = state.get("seen", {})
    first_run = not existing

    records, total = fetch_all()
    all_items = [normalize(x) for x in records if x.get("competitionId") is not None]
    dedup = {}
    for item in all_items:
        dedup[item_key(item)] = item
    all_items = list(dedup.values())

    new_items = [] if (baseline or first_run) else [
        item for item in all_items if item_key(item) not in existing
    ]

    for item in all_items:
        existing[item_key(item)] = {
            "id": item["id"],
            "title": item["title"],
            "date": item["date"],
            "published_at": item["published_at"],
            "grade": item["grade"],
            "status": item["status"],
            "url": item["url"],
        }

    state["seen"] = existing
    state["last_run"] = now_cn().strftime("%Y-%m-%d %H:%M:%S")
    state["records"] = total
    report = build_report(new_items, total)

    if not dry:
        save_state(state)
        if first_run or baseline:
            print("基线已建立：记录公开竞赛条目 %d 条。" % len(existing))
        else:
            print("简报已写入: %s" % write_vault(report))
    print("")
    print("=" * 60)
    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
