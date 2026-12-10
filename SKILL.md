---
name: muse-cnkit
description: Read Bilibili, Zhihu and Tieba without login or account cookies — B站 search/video/comments/hot/popular/UP主, 知乎 hot list/search suggestions/pin reading, 贴吧 search/forum/thread reading via public guest channels. Use when the user shares a bilibili.com, zhihu.com or tieba.baidu.com link, asks to find a B站 video, search 贴吧 posts, check 知乎热榜, or asks what people on those platforms are saying. Muse 实测可用。
---

# muse-cnkit — 国内平台工具箱（Muse 技能包）

免费免登录读 B站 / 知乎 / 贴吧：不用账号 cookie、不用 API 密钥，只读公开内容。统一入口 `scripts/cnkit.py`，Python 3 标准库零依赖，不写文件。每条命令末尾打印 `[cnkit] channel=... elapsed=...`，汇报结果时带上实际通道。

## 命令

```bash
python3 scripts/cnkit.py status                                   # 通道健康矩阵
python3 scripts/cnkit.py bili-search "<关键词>" [--count 10] [--order totalrank|pubdate|click]
python3 scripts/cnkit.py bili-video <BV号|链接>
python3 scripts/cnkit.py bili-comments <BV号|链接> [--count 20]
python3 scripts/cnkit.py bili-hot [--count 10]                    # B站热搜
python3 scripts/cnkit.py bili-popular [--count 10]                # B站热门视频
python3 scripts/cnkit.py bili-user <mid|主页链接>                  # UP主信息（投稿列表常被风控）
python3 scripts/cnkit.py zhihu-hot [--count 10]                   # 知乎热榜
python3 scripts/cnkit.py zhihu-suggest "<关键词>"                 # 知乎搜索建议
python3 scripts/cnkit.py zhihu-search "<关键词>"                  # 需登录，只返回建议+兜底提示
python3 scripts/cnkit.py zhihu-read <知乎想法 pin 链接>           # 读想法全文
python3 scripts/cnkit.py tieba-search "<关键词>" [--count 10] [--forum 吧名]
python3 scripts/cnkit.py tieba-forum <吧名> [--count 10]          # 某吧最新帖子
python3 scripts/cnkit.py tieba-read <tid|帖子链接> [--page 1]      # 读帖楼层
```

所有命令支持 `--json` 输出结构化结果。

## 路由规则（按输入判断，不许猜）

1. 用户贴 bilibili 链接 → `bili-video`；要评论 → `bili-comments`；找视频 → `bili-search`；问热搜/热门 → `bili-hot` / `bili-popular`。
2. 用户贴知乎 pin（想法）链接 → `zhihu-read`；问热榜 → `zhihu-hot`；在知乎找内容 → 先 `zhihu-suggest` 摸词，再用网页搜索 `site:zhihu.com <关键词>` 找帖，读全文用活浏览器打开链接（问题/回答/专栏的 API 需登录，脚本读不了，不要假装读到了）。
3. 用户贴贴吧帖子链接 → `tieba-read`；搜帖 → `tieba-search`（可加 `--forum` 限定吧）；看某吧近况 → `tieba-forum`。
4. 脚本通道全灭或报错时如实报通道和错误，再用网页搜索 / 活浏览器兜底，结果标注来源。不编造帖子、视频或评论内容。

## 通道事实（2026-12-10 实测）

- B站：搜索/热搜/热门/评论/UP主卡片免登录可用；视频详情走 WBI 签名 view（普通 view 从部分出口 IP 会被 -412 风控）；UP主投稿列表 WBI 常 -352 风控，拿不到时改搜 UP 名。字幕、1080P+、关注状态等需登录，不在本技能范围。
- 知乎：热榜、搜索建议、想法（pin）全文免登录可用，走匿名游客 cookie（d_c0/_xsrf），每轮现取、只存内存、不落盘、不是用户登录。站内搜索、问题回答、专栏 API 需登录账号（403），一律走网页搜索/活浏览器兜底，绝不要用户提供 cookie。
- 贴吧：走客户端 API 游客模式（无 BDUSS）搜帖、看吧、读楼层均可用；tieba.baidu.com 网页版从部分出口 IP 直接 403，不要走网页版抓取。楼中楼、需登录的吧可能不全。

## 边界

- 永不登录任何账号、不发帖、不点赞、不关注、不导出/索要 cookie；只用公开游客通道，只读。
- 顺序请求、低频使用；单通道失败就报错并给兜底建议，不重试循环、不批量爬取。
- 搜索词和链接会发给 B站/知乎/贴吧官方接口本身（不经第三方中转），敏感词不要拿来搜。
- 回滚：删掉本技能目录即完全移除，不改系统任何配置。
