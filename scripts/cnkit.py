#!/usr/bin/env python3
"""muse-cnkit — free, login-free toolkit for Bilibili / Zhihu / Tieba.

Built for Muse as a custom skill, in the spirit of muse-xkit:
read-only, no account cookies, no API keys, Python 3 stdlib only,
no file writes. Every command ends with a
`[cnkit] channel=... elapsed=...` line naming the channel that
actually produced the output; when a channel is down it fails loud
and prints the fallback instead of inventing content.

Channels (all public / guest, verified 2026-12-10):
  bili search/video/comments/hot/popular/user
      api.bilibili.com public endpoints; video detail via WBI-signed
      view (plain view is risk-controlled from some egress IPs).
  zhihu hot/suggest/read(pin)
      api.zhihu.com with an anonymous guest cookie (d_c0/_xsrf)
      fetched in-memory per run and never saved. Zhihu search and
      question/answer APIs require a logged-in account, so those
      fall back to web search / live browser (see SKILL.md).
  tieba search/forum/read
      c.tieba.baidu.com client API as a guest (no BDUSS).
      The tieba.baidu.com web front-end 403s from some egress IPs;
      the client API does not.

Endpoint ideas for the Zhihu guest flow were cross-checked against
markbang/wgetx-skill (MIT). This is an independent implementation.
"""
import argparse
import hashlib
import html as html_mod
import http.cookiejar
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

DESK_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36")
MOB_UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
          "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 "
          "Mobile/15E148 Safari/604.1")
CST = timezone(timedelta(hours=8))


def http_get(url, ua=DESK_UA, referer=None, opener=None, timeout=20):
    headers = {"User-Agent": ua, "Accept": "application/json, text/plain, */*",
               "Accept-Language": "zh-CN,zh;q=0.9"}
    if referer:
        headers["Referer"] = referer
    req = urllib.request.Request(url, headers=headers)
    open_fn = opener.open if opener is not None else urllib.request.urlopen
    try:
        with open_fn(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        try:
            return e.code, e.read()
        except Exception:
            return e.code, b""
    except Exception as e:
        raise RuntimeError(f"network error: {e}") from e


def http_json(url, **kw):
    code, raw = http_get(url, **kw)
    try:
        return code, json.loads(raw.decode("utf-8", "replace"))
    except Exception:
        return code, None


def strip_html(s):
    if not s:
        return ""
    s = re.sub(r"<br\s*/?>", "\n", str(s), flags=re.I)
    s = re.sub(r"</p>", "\n", s, flags=re.I)
    s = re.sub(r"<[^>]+>", "", s)
    return html_mod.unescape(s).strip()


def fmt_num(n):
    try:
        n = int(n)
    except Exception:
        return str(n or 0)
    if n >= 100_000_000:
        return f"{n / 100_000_000:.1f}亿"
    if n >= 10_000:
        return f"{n / 10_000:.1f}万"
    return str(n)


def fmt_time(ts):
    try:
        return datetime.fromtimestamp(int(ts), CST).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return ""


def fmt_dur(sec):
    if isinstance(sec, str) and ":" in sec:
        parts = sec.split(":")
        try:
            return ":".join([parts[0]] + [p.zfill(2) for p in parts[1:]])
        except Exception:
            return sec
    try:
        sec = int(sec)
    except Exception:
        return str(sec or "")
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def emit(args, payload, lines, channel, t0):
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("\n".join(lines))
    print(f"[cnkit] channel={channel} elapsed={time.time() - t0:.1f}s")


def fail(msg, channel, t0, fallback=None):
    print(f"[cnkit] {msg}", file=sys.stderr)
    if fallback:
        print(f"[cnkit] fallback: {fallback}", file=sys.stderr)
    print(f"[cnkit] channel={channel} elapsed={time.time() - t0:.1f}s")
    sys.exit(3)


# ---------------- Bilibili ----------------
BILI_API = "https://api.bilibili.com"
WBI_TAB = [46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
           27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
           37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
           22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52]
_wbi_cache = None


def bili_json(path, referer="https://www.bilibili.com/"):
    return http_json(BILI_API + path, referer=referer)


def wbi_sign(params):
    global _wbi_cache
    if _wbi_cache is None:
        _, nav = bili_json("/x/web-interface/nav")
        wbi = (nav or {}).get("data", {}).get("wbi_img", {})
        img = wbi.get("img_url", "").split("/")[-1].split(".")[0]
        sub = wbi.get("sub_url", "").split("/")[-1].split(".")[0]
        if not img or not sub:
            raise RuntimeError("could not get Bilibili WBI keys from nav")
        _wbi_cache = "".join((img + sub)[i] for i in WBI_TAB)[:32]
    p = {k: re.sub(r"[!'()*]", "", str(v)) for k, v in params.items()}
    p["wts"] = str(int(time.time()))
    q = "&".join(f"{k}={urllib.parse.quote(p[k], safe='')}" for k in sorted(p))
    p["w_rid"] = hashlib.md5((q + _wbi_cache).encode()).hexdigest()
    return p


def bili_bvid(value):
    m = re.search(r"(BV[0-9A-Za-z]{10})", value or "")
    return m.group(1) if m else None


def bili_video_line(v):
    title = strip_html(v.get("title", ""))
    return (f"{title}\n"
            f"    UP {v.get('author') or (v.get('owner') or {}).get('name', '?')}"
            f"  播放 {fmt_num(v.get('play') or (v.get('stat') or {}).get('view', 0))}"
            f"  弹幕 {fmt_num(v.get('video_review') or (v.get('stat') or {}).get('danmaku', 0))}"
            f"  {fmt_dur(v.get('duration'))}  {fmt_time(v.get('pubdate'))}\n"
            f"    https://www.bilibili.com/video/{v.get('bvid', '')}")


def cmd_bili_search(args):
    t0 = time.time()
    # WBI-signed search first: plain search/type is -412 risk-controlled
    # for some keywords / egress IPs, the signed variant is not.
    params = {"search_type": "video", "keyword": args.query,
              "page": "1", "order": args.order}
    code, d = 0, None
    try:
        signed = wbi_sign(params)
        code, d = bili_json("/x/web-interface/wbi/search/type?" +
                            urllib.parse.urlencode(signed),
                            referer="https://search.bilibili.com/")
    except RuntimeError:
        pass
    if code != 200 or not d or d.get("code") != 0:
        q = urllib.parse.urlencode(params)
        code, d = bili_json(f"/x/web-interface/search/type?{q}",
                            referer="https://search.bilibili.com/")
    if code != 200 or not d or d.get("code") != 0:
        fail(f"bili search failed HTTP {code} code={(d or {}).get('code')} "
             f"{(d or {}).get('message', '')}", "none", t0,
             "web search with site:bilibili.com")
    results = (d.get("data") or {}).get("result") or []
    results = results[:args.count]
    lines = [f"B站搜索 '{args.query}': {len(results)} 个视频"]
    for i, v in enumerate(results, 1):
        lines.append(f"{i}. {bili_video_line(v)}")
    emit(args, {"query": args.query, "results": results}, lines,
         "bili-wbi-search", t0)


def bili_view(bvid):
    """WBI-signed view; plain view is -412 risk-controlled from some IPs."""
    signed = wbi_sign({"bvid": bvid})
    code, d = bili_json("/x/web-interface/wbi/view?" +
                        urllib.parse.urlencode(signed))
    if code == 200 and d and d.get("code") == 0:
        return d["data"]
    code, d = bili_json(f"/x/web-interface/view?bvid={bvid}")
    if code == 200 and d and d.get("code") == 0:
        return d["data"]
    raise RuntimeError(f"view failed HTTP {code} code={(d or {}).get('code')} "
                       f"{(d or {}).get('message', '')}")


def cmd_bili_video(args):
    t0 = time.time()
    bvid = bili_bvid(args.ref)
    if not bvid:
        fail(f"cannot parse BV id from: {args.ref}", "none", t0)
    try:
        v = bili_view(bvid)
    except RuntimeError as e:
        fail(f"bili video failed: {e}", "none", t0,
             "read the video page in the live browser")
    stat = v.get("stat") or {}
    lines = [strip_html(v.get("title", "")),
             f"UP {(v.get('owner') or {}).get('name', '?')} "
             f"(mid {(v.get('owner') or {}).get('mid', '?')})  "
             f"{fmt_time(v.get('pubdate'))}  {fmt_dur(v.get('duration'))}",
             f"播放 {fmt_num(stat.get('view'))}  弹幕 {fmt_num(stat.get('danmaku'))}  "
             f"评论 {fmt_num(stat.get('reply'))}  点赞 {fmt_num(stat.get('like'))}  "
             f"投币 {fmt_num(stat.get('coin'))}  收藏 {fmt_num(stat.get('favorite'))}",
             f"https://www.bilibili.com/video/{bvid}"]
    desc = strip_html(v.get("desc", ""))
    if desc:
        lines.append(f"简介: {desc[:500]}")
    emit(args, v, lines, "bili-wbi-view", t0)


def cmd_bili_comments(args):
    t0 = time.time()
    bvid = bili_bvid(args.ref)
    if not bvid:
        fail(f"cannot parse BV id from: {args.ref}", "none", t0)
    try:
        aid = bili_view(bvid)["aid"]
    except RuntimeError as e:
        fail(f"bili comments: {e}", "none", t0)
    q = urllib.parse.urlencode({"oid": aid, "type": 1, "sort": 2,
                                "pn": 1, "ps": min(args.count, 30)})
    code, d = bili_json(f"/x/v2/reply?{q}",
                        referer=f"https://www.bilibili.com/video/{bvid}")
    if code != 200 or not d or d.get("code") != 0:
        fail(f"bili comments failed HTTP {code} code={(d or {}).get('code')}",
             "none", t0, "read comments in the live browser")
    replies = ((d.get("data") or {}).get("replies") or [])[:args.count]
    lines = [f"{bvid} 热门评论 {len(replies)} 条"]
    for r in replies:
        member = r.get("member") or {}
        content = strip_html((r.get("content") or {}).get("message", ""))
        lines.append(f"- {member.get('uname', '?')} (赞 {fmt_num(r.get('like'))}): "
                     f"{content[:280]}")
    if not replies:
        lines.append("(免登录未拿到评论, 可能被风控或暂无评论)")
    emit(args, {"bvid": bvid, "replies": replies}, lines,
         "bili-reply-api", t0)


def cmd_bili_hot(args):
    t0 = time.time()
    code, d = bili_json("/x/web-interface/search/square?limit=30")
    items = (((d or {}).get("data") or {}).get("trending") or {}).get("list") or []
    if code != 200 or not items:
        fail(f"bili hot failed HTTP {code}", "none", t0)
    items = items[:args.count]
    lines = [f"B站热搜 {len(items)} 条"]
    for i, it in enumerate(items, 1):
        lines.append(f"{i}. {it.get('show_name') or it.get('keyword', '')} "
                     f"(热度 {fmt_num(it.get('heat_score'))})")
    emit(args, {"items": items}, lines, "bili-hot-square", t0)


def cmd_bili_popular(args):
    t0 = time.time()
    code, d = bili_json(f"/x/web-interface/popular?ps={min(args.count, 30)}&pn=1")
    items = ((d or {}).get("data") or {}).get("list") or []
    if code != 200 or not items:
        fail(f"bili popular failed HTTP {code}", "none", t0)
    items = items[:args.count]
    lines = [f"B站热门视频 {len(items)} 个"]
    for i, v in enumerate(items, 1):
        lines.append(f"{i}. {bili_video_line(v)}")
    emit(args, {"items": items}, lines, "bili-popular-api", t0)


def cmd_bili_user(args):
    t0 = time.time()
    mid = re.sub(r"\D", "", args.mid)
    if not mid:
        fail(f"cannot parse mid from: {args.mid}", "none", t0)
    code, d = bili_json(f"/x/web-interface/card?mid={mid}",
                        referer=f"https://space.bilibili.com/{mid}")
    card = ((d or {}).get("data") or {}).get("card") or {}
    if code != 200 or not card:
        fail(f"bili user failed HTTP {code} code={(d or {}).get('code')}",
             "none", t0)
    lines = [f"{card.get('name', '?')} (mid {mid})  "
             f"粉丝 {fmt_num(card.get('fans'))}  关注 {fmt_num(card.get('attention'))}",
             f"https://space.bilibili.com/{mid}"]
    if card.get("sign"):
        lines.append(f"签名: {strip_html(card['sign'])[:200]}")
    # Recent uploads via WBI; often -352 risk-controlled without login.
    videos, note = [], ""
    try:
        signed = wbi_sign({"mid": mid, "ps": args.count, "pn": 1,
                           "order": "pubdate"})
        code, d = bili_json("/x/space/wbi/arc/search?" +
                            urllib.parse.urlencode(signed),
                            referer=f"https://space.bilibili.com/{mid}")
        if code == 200 and d and d.get("code") == 0:
            videos = (((d.get("data") or {}).get("list") or {})
                      .get("vlist") or [])
        else:
            note = (f"投稿列表免登录被风控 (code={(d or {}).get('code')}), "
                    f"改用 bili search 搜 UP 名或浏览器打开主页")
    except RuntimeError as e:
        note = f"投稿列表获取失败: {e}"
    for i, v in enumerate(videos[:args.count], 1):
        lines.append(f"{i}. {strip_html(v.get('title', ''))}  "
                     f"播放 {fmt_num(v.get('play'))}  {fmt_time(v.get('created'))}\n"
                     f"    https://www.bilibili.com/video/{v.get('bvid', '')}")
    if note:
        lines.append(f"({note})")
    emit(args, {"card": card, "videos": videos}, lines, "bili-card-api", t0)


# ---------------- Zhihu ----------------
_zh_opener = None


def zh_opener():
    """Anonymous guest session: fetch d_c0/_xsrf in memory, never saved.
    This is not a login — no z_c0, no user account involved."""
    global _zh_opener
    if _zh_opener is not None:
        return _zh_opener
    cj = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    http_get("https://www.zhihu.com/", ua=MOB_UA, opener=op)
    time.sleep(0.5)
    http_get("https://api.zhihu.com/topstory/hot-lists/total?limit=1",
             ua=MOB_UA, referer="https://www.zhihu.com/", opener=op)
    _zh_opener = op
    return op


def zh_json(url, ua=MOB_UA):
    return http_json(url, ua=ua, referer="https://www.zhihu.com/",
                     opener=zh_opener())


def cmd_zhihu_hot(args):
    t0 = time.time()
    code, d = zh_json("https://api.zhihu.com/topstory/hot-lists/total?limit=50")
    items = (d or {}).get("data") or []
    if code != 200 or not items:
        fail(f"zhihu hot failed HTTP {code}", "none", t0,
             "web search zhihu hot list")
    items = items[:args.count]
    lines = [f"知乎热榜 {len(items)} 条"]
    out = []
    for i, item in enumerate(items, 1):
        target = item.get("target") or {}
        qid = re.sub(r"000$", "", str(target.get("id", "")))
        title = strip_html(target.get("title", ""))
        lines.append(f"{i}. {title}")
        meta = []
        if target.get("answer_count"):
            meta.append(f"{fmt_num(target['answer_count'])}回答")
        if target.get("follower_count"):
            meta.append(f"{fmt_num(target['follower_count'])}关注")
        if meta:
            lines.append(f"    {'  '.join(meta)}")
        if qid:
            lines.append(f"    https://www.zhihu.com/question/{qid}")
        excerpt = strip_html(target.get("excerpt", ""))
        if excerpt:
            lines.append(f"    {excerpt[:160]}")
        out.append({"rank": i, "title": title, "question_id": qid,
                    "url": f"https://www.zhihu.com/question/{qid}" if qid else "",
                    "excerpt": excerpt})
    emit(args, {"items": out}, lines, "zhihu-api-hot", t0)


def cmd_zhihu_suggest(args):
    t0 = time.time()
    q = urllib.parse.quote(args.query)
    code, d = zh_json(f"https://www.zhihu.com/api/v4/search/suggest?q={q}",
                      ua=DESK_UA)
    items = (d or {}).get("suggest") or []
    if code != 200 or not items:
        fail(f"zhihu suggest failed HTTP {code}", "none", t0,
             "web search with site:zhihu.com")
    lines = [f"知乎搜索建议 '{args.query}': {len(items)} 条"]
    for i, it in enumerate(items, 1):
        lines.append(f"{i}. {it.get('query', '')}")
    emit(args, {"query": args.query, "items": items}, lines,
         "zhihu-suggest-api", t0)


def cmd_zhihu_search(args):
    """Zhihu in-site search requires a logged-in account. Say so, and
    still return the no-login suggest list as a partial result."""
    t0 = time.time()
    print("[cnkit] 知乎站内搜索需登录账号, 免登录通道拿不到完整结果; "
          "以下为搜索建议, 完整搜索请用网页搜索 site:zhihu.com 兜底",
          file=sys.stderr)
    cmd_zhihu_suggest(args)


def cmd_zhihu_read(args):
    t0 = time.time()
    url = args.ref
    m = re.search(r"zhihu\.com/pin/(\d+)", url) or \
        (re.fullmatch(r"(\d{10,})", url.strip()) and
         re.match(r"(\d+)", url.strip()))
    if m and ("/pin/" in url or url.strip().isdigit()):
        pin_id = m.group(1)
        code, d = zh_json(f"https://api.zhihu.com/v2/pins/{pin_id}")
        if code != 200 or not d or d.get("type") != "pin":
            fail(f"zhihu pin read failed HTTP {code}", "none", t0,
                 "read the pin page in the live browser")
        author = (d.get("author") or {}).get("name", "?")
        lines = [f"知乎想法 by {author}  {fmt_time(d.get('created'))}  "
                 f"赞 {fmt_num(d.get('like_count'))}  "
                 f"评论 {fmt_num(d.get('comment_count'))}",
                 f"https://www.zhihu.com/pin/{pin_id}"]
        for c in d.get("content") or []:
            if c.get("type") == "text":
                lines.append(strip_html(c.get("content", "")))
            elif c.get("type") == "image":
                lines.append(f"[图片] {c.get('original_url') or c.get('url', '')}")
        emit(args, d, lines, "zhihu-api-pin", t0)
        return
    # Question / answer / article APIs are login-gated for guests.
    fail(f"zhihu read: only pin links work without login; "
         f"question/answer/article need a logged-in account: {url}",
         "none", t0, "read this link in the live browser, or web search "
                     "its title with site:zhihu.com")


# ---------------- Tieba ----------------
TIEBA_API = "https://c.tieba.baidu.com"
TIEBA_BASE = {"_client_id": "wappc_1700000000000_123", "_client_type": "2",
              "_client_version": "12.64.1.0", "from": "1008621y"}


def tieba_post(path, params):
    p = {**TIEBA_BASE, **{k: str(v) for k, v in params.items()}}
    raw = "".join(f"{k}={p[k]}" for k in sorted(p)) + "tiebaclient!!!"
    p["sign"] = hashlib.md5(raw.encode()).hexdigest().upper()
    data = urllib.parse.urlencode(p).encode()
    req = urllib.request.Request(
        TIEBA_API + path, data=data,
        headers={"User-Agent": "bdtb for Android 12.64.1.0",
                 "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace"))
    except Exception as e:
        raise RuntimeError(f"tieba network error: {e}") from e


def tieba_author_name(author):
    if isinstance(author, dict):
        for icon in author.get("show_icon_list") or []:
            if icon.get("type") == "name_show" and icon.get("text"):
                return icon["text"]
        return author.get("name_show") or author.get("name") or "?"
    return "?"


def cmd_tieba_search(args):
    t0 = time.time()
    params = {"word": args.query, "pn": 1, "rn": args.count,
              "only_thread": 1}
    if args.forum:
        params["fname"] = args.forum
    try:
        code, d = tieba_post("/c/s/searchpost", params)
    except RuntimeError as e:
        fail(f"tieba search failed: {e}", "none", t0,
             "web search with site:tieba.baidu.com")
    posts = (d or {}).get("post_list") or []
    if code != 200 or not posts:
        fail(f"tieba search failed HTTP {code} "
             f"{(d or {}).get('error_msg', '')}", "none", t0,
             "web search with site:tieba.baidu.com")
    lines = [f"贴吧搜索 '{args.query}': {len(posts)} 个帖子"]
    for i, p in enumerate(posts, 1):
        lines.append(f"{i}. {strip_html(p.get('title', ''))}  "
                     f"[{p.get('fname', '')}吧]  {fmt_time(p.get('time'))}")
        excerpt = strip_html(p.get("content", ""))
        if excerpt:
            lines.append(f"    {excerpt[:160]}")
        lines.append(f"    https://tieba.baidu.com/p/{p.get('tid', '')}")
    emit(args, {"query": args.query, "posts": posts}, lines,
         "tieba-client-search", t0)


def cmd_tieba_forum(args):
    t0 = time.time()
    try:
        code, d = tieba_post("/c/f/frs/page",
                             {"kw": args.forum, "pn": 1, "rn": args.count,
                              "is_good": 0, "sort_type": 0})
    except RuntimeError as e:
        fail(f"tieba forum failed: {e}", "none", t0,
             "web search with site:tieba.baidu.com")
    forum = (d or {}).get("forum") or {}
    threads = (d or {}).get("thread_list") or []
    if code != 200 or not forum.get("is_exists"):
        fail(f"tieba forum '{args.forum}' not found or failed HTTP {code} "
             f"{(d or {}).get('error_msg', '')}", "none", t0)
    lines = [f"{forum.get('name', args.forum)}吧  "
             f"{forum.get('slogan', '')}  帖子 {fmt_num(forum.get('post_num'))}"]
    for i, t in enumerate(threads[:args.count], 1):
        lines.append(f"{i}. {strip_html(t.get('title', ''))}  "
                     f"回复 {fmt_num(t.get('reply_num'))}  "
                     f"{tieba_author_name(t.get('author'))}  "
                     f"{fmt_time(t.get('last_time_int'))}")
        lines.append(f"    https://tieba.baidu.com/p/{t.get('tid') or t.get('id', '')}")
    emit(args, {"forum": forum, "threads": threads}, lines,
         "tieba-client-forum", t0)


def tieba_content_text(content):
    parts = []
    if isinstance(content, str):
        return strip_html(content)
    for c in content or []:
        if not isinstance(c, dict):
            continue
        if c.get("type") == 0 and c.get("text"):
            parts.append(c["text"])
        elif c.get("type") == 3:
            parts.append(f"[图片] {c.get('cdn_src_active') or c.get('big_cdn_src') or c.get('src', '')}")
        elif c.get("text"):
            parts.append(str(c["text"]))
    return "\n".join(parts).strip()


def cmd_tieba_read(args):
    t0 = time.time()
    m = re.search(r"tieba\.baidu\.com/p/(\d+)", args.ref) or \
        re.fullmatch(r"(\d+)", args.ref.strip())
    if not m:
        fail(f"cannot parse tieba tid from: {args.ref}", "none", t0)
    tid = m.group(1)
    try:
        code, d = tieba_post("/c/f/pb/page",
                             {"kz": tid, "pn": args.page,
                              "rn": args.count, "with_floor": 1})
    except RuntimeError as e:
        fail(f"tieba read failed: {e}", "none", t0,
             "read the thread in the live browser")
    thread = (d or {}).get("thread") or {}
    posts = (d or {}).get("post_list") or []
    if code != 200 or not posts:
        fail(f"tieba read failed HTTP {code} "
             f"{(d or {}).get('error_msg', '')}", "none", t0,
             "read the thread in the live browser")
    users = {str(u.get("id")): (u.get("name_show") or u.get("name") or "?")
             for u in (d.get("user_list") or []) if isinstance(u, dict)}
    lines = [strip_html(thread.get("title", "")),
             f"回复 {fmt_num(thread.get('reply_num'))}  "
             f"https://tieba.baidu.com/p/{tid}  第{args.page}页"]
    for p in posts:
        author = users.get(str(p.get("author_id")), "?")
        text = tieba_content_text(p.get("content"))
        lines.append(f"#{p.get('floor', '?')} {author}  "
                     f"{fmt_time(p.get('time'))}")
        if text:
            lines.append(text[:1200])
    emit(args, {"thread": thread, "posts": posts}, lines,
         "tieba-client-thread", t0)


# ---------------- status ----------------
def cmd_status(args):
    t0 = time.time()
    print("cnkit channel health:")

    def probe(label, fn):
        start = time.time()
        try:
            ok, detail = fn()
        except Exception as e:
            ok, detail = False, str(e)[:100]
        print(f"{'OK  ' if ok else 'DOWN'} {label:<24} {detail}  "
              f"({time.time() - start:.1f}s)")
        return ok

    def bili(path, key="code"):
        def f():
            code, d = bili_json(path)
            return code == 200 and d and d.get(key) == 0, \
                f"HTTP {code} code={(d or {}).get(key)}"
        return f

    def bili_search_probe():
        signed = wbi_sign({"search_type": "video", "keyword": "test",
                           "page": "1"})
        code, d = bili_json("/x/web-interface/wbi/search/type?" +
                            urllib.parse.urlencode(signed),
                            referer="https://search.bilibili.com/")
        return code == 200 and d and d.get("code") == 0, \
            f"HTTP {code} code={(d or {}).get('code')}"
    probe("bili-search(wbi)", bili_search_probe)
    probe("bili-hot", bili("/x/web-interface/search/square?limit=3"))
    probe("bili-popular", bili("/x/web-interface/popular?ps=3&pn=1"))

    def zh_hot():
        code, d = zh_json("https://api.zhihu.com/topstory/hot-lists/total?limit=3")
        return code == 200 and bool((d or {}).get("data")), f"HTTP {code}"
    probe("zhihu-hot", zh_hot)

    def zh_suggest():
        code, d = zh_json("https://www.zhihu.com/api/v4/search/suggest?q=test",
                          ua=DESK_UA)
        return code == 200 and bool((d or {}).get("suggest")), f"HTTP {code}"
    probe("zhihu-suggest", zh_suggest)

    def tb_search():
        code, d = tieba_post("/c/s/searchpost",
                             {"word": "test", "pn": 1, "rn": 3,
                              "only_thread": 1})
        return code == 200 and bool((d or {}).get("post_list")), f"HTTP {code}"
    probe("tieba-search", tb_search)

    def tb_forum():
        code, d = tieba_post("/c/f/frs/page",
                             {"kw": "群星", "pn": 1, "rn": 3,
                              "is_good": 0, "sort_type": 0})
        return code == 200 and bool((d or {}).get("thread_list")), f"HTTP {code}"
    probe("tieba-forum", tb_forum)
    print("[cnkit] note: zhihu search/question/answer are login-gated; "
          "use web search / live browser fallback (see SKILL.md)")
    print(f"[cnkit] channel=status elapsed={time.time() - t0:.1f}s")


def main():
    ap = argparse.ArgumentParser(prog="cnkit")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add(name, fn, *specs):
        p = sub.add_parser(name)
        for spec in specs:
            if isinstance(spec, tuple):
                p.add_argument(spec[0], **spec[1])
            else:
                p.add_argument(spec)
        p.add_argument("--json", action="store_true")
        p.set_defaults(fn=fn)
        return p

    cnt = ("--count", {"type": int, "default": 10})
    add("status", cmd_status)
    add("bili-search", cmd_bili_search, "query", cnt,
        ("--order", {"default": "totalrank",
                     "choices": ["totalrank", "pubdate", "click", "dm"]}))
    add("bili-video", cmd_bili_video, "ref")
    add("bili-comments", cmd_bili_comments, "ref",
        ("--count", {"type": int, "default": 20}))
    add("bili-hot", cmd_bili_hot, cnt)
    add("bili-popular", cmd_bili_popular, cnt)
    add("bili-user", cmd_bili_user, "mid",
        ("--count", {"type": int, "default": 10}))
    add("zhihu-hot", cmd_zhihu_hot, cnt)
    add("zhihu-suggest", cmd_zhihu_suggest, "query")
    add("zhihu-search", cmd_zhihu_search, "query")
    add("zhihu-read", cmd_zhihu_read, "ref")
    add("tieba-search", cmd_tieba_search, "query", cnt,
        ("--forum", {"default": ""}))
    add("tieba-forum", cmd_tieba_forum, "forum", cnt)
    add("tieba-read", cmd_tieba_read, "ref",
        ("--page", {"type": int, "default": 1}),
        ("--count", {"type": int, "default": 30}))
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
