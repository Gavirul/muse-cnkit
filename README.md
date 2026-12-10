# muse-cnkit — free, login-free Bilibili / Zhihu / Tieba toolkit for Muse & AI agents

免费免登录读 B站 / 知乎 / 贴吧：不用账号 cookie、不用 API 密钥，只读公开内容。给 Muse 用的技能包，其他支持技能目录的 Agent 框架同样可按 SKILL.md 使用。Python 3 标准库零依赖，不写文件；每条命令末尾打印 `[cnkit] channel=... elapsed=...`，告诉你这次实际走的哪条通道，通道挂了明确报错并给出兜底建议，不编造内容。

**English summary:** cnkit gives an AI agent free, read-only, login-free access to Bilibili, Zhihu and Tieba through public guest channels — no account cookies, no API keys. A `status` command probes every channel at once. Python 3 standard library only.

## 能干什么

| 平台 | 能力 | 通道 |
| --- | --- | --- |
| B站 | 搜视频 / 视频详情 / 热门评论 / 热搜 / 热门视频 / UP主信息 | api.bilibili.com 公开接口，搜索与详情走 WBI 签名 |
| 知乎 | 热榜 / 搜索建议 / 读想法（pin）全文 | api.zhihu.com 匿名游客会话 |
| 贴吧 | 搜帖 / 看某吧最新帖子 / 读帖楼层 | 客户端 API 游客模式（无 BDUSS） |

知乎站内搜索、问题回答、专栏的 API 需登录账号，本工具不碰登录态，改走网页搜索 / 活浏览器兜底（路由规则写在 SKILL.md 里）。B站 UP主投稿列表免登录常被风控，拿不到时会明说。

## Muse 安装

```bash
git clone https://github.com/Gavirul/muse-cnkit.git ~/workspace/custom-skills/muse-cnkit
python3 ~/workspace/custom-skills/muse-cnkit/scripts/cnkit.py status
```

看到通道矩阵全 OK 即装通；然后直接对你的 Muse 说「在B站找个视频」「贴吧搜一下」「看看知乎热榜」，它会按技能路由调用下面的命令。删掉目录即完全卸载。

## 命令

```bash
python3 scripts/cnkit.py status                                   # 通道健康矩阵
python3 scripts/cnkit.py bili-search "<关键词>" [--count 10] [--order totalrank|pubdate|click]
python3 scripts/cnkit.py bili-video <BV号|链接>
python3 scripts/cnkit.py bili-comments <BV号|链接> [--count 20]
python3 scripts/cnkit.py bili-hot [--count 10]
python3 scripts/cnkit.py bili-popular [--count 10]
python3 scripts/cnkit.py bili-user <mid|主页链接>
python3 scripts/cnkit.py zhihu-hot [--count 10]
python3 scripts/cnkit.py zhihu-suggest "<关键词>"
python3 scripts/cnkit.py zhihu-read <知乎想法 pin 链接>
python3 scripts/cnkit.py tieba-search "<关键词>" [--count 10] [--forum 吧名]
python3 scripts/cnkit.py tieba-forum <吧名> [--count 10]
python3 scripts/cnkit.py tieba-read <tid|帖子链接> [--page 1]
```

所有命令支持 `--json`。不装技能也能直接跑脚本，要求 Python 3.8+，无需 pip 安装任何东西。

## 规矩

- 只读：不登录任何账号、不发帖、不点赞、不关注、不导出 cookie。
- 知乎游客 cookie（d_c0/_xsrf）每轮现取、只存内存、不落盘，不是用户登录。
- 顺序请求、低频使用，不批量爬取；通道失败明确报错，不重试循环。
- 搜索词和链接只发给平台官方接口，不经第三方中转。

## 致谢与许可证

知乎游客流程的接口思路参考了 [markbang/wgetx-skill](https://github.com/markbang/wgetx-skill)（MIT），本项目为独立实现。灵感来自 [Jonnyhlkw/muse-xkit](https://github.com/Jonnyhlkw/muse-xkit)。

MIT。通道均为平台公开接口，可用性随平台风控变化；请遵守各平台条款，仅用于读取公开内容。
