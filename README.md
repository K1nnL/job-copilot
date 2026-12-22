# job-copilot

> 用**真实浏览器 + 页内真实点击**做求职自动化的一套开源骨架（CDP，不依赖 Selenium/Playwright）。
> 只提供方法与框架：筛选策略、DOM 配方、归档格式、会话读取、回复分类。
> **不包含**任何人的简历、cookies、投递记录或公司黑名单。

## 这个项目解决什么

招聘平台的自动化通常走两条路，都会撞墙：

| 做法 | 结果 |
|---|---|
| 直接调内部 API 重放 | 前端会校验动态头（token/traceid），重放很快被判「请求不合法」甚至限流 |
| 无头浏览器自动化 | 页面检测到自动化环境后前端崩溃、列表永远骨架屏 |

**本项目的做法**：附着到你自己已登录的 Chrome，用 `Runtime.evaluate` 在页面上下文里
做**真实点击**（点卡片、点「立即沟通」、点「同意」发简历、用 `execCommand('insertText')` 发消息）。
平台看到的是一个正常用户在页面上操作。

## 能力边界（重要）

- ✅ 读职位列表、按你的规则过滤、页内点击发起沟通
- ✅ 读会话全文、按 9 类消息分类、筛出真正待回复的
- ✅ 处理「对方请求附件简历」的同意卡
- ❌ 不绕过验证码 / 风控 / 实名
- ❌ 不批量骚扰、不做代运营、不采集他人数据
- ❌ 不提供激进默认值（默认间隔 20–35 秒、单批上限 12 条）

## 快速开始

```bash
# 0) 依赖
pip install -r requirements.txt

# 1) 用调试端口启动你自己的 Chrome（用你的真实配置目录，保持已登录）
#    Windows 示例
"C:\Program Files\Google\Chrome\Application\chrome.exe" ^
  --remote-debugging-port=9222 ^
  --user-data-dir="%LOCALAPPDATA%\job-copilot\profile"

# 2) 在这个 Chrome 里手动登录招聘网站

# 3) 复制配置并按自己情况改
cp config.example.json config.json

# 4) 先干跑：只打印「会投哪些」，一个都不点
python -m job_copilot scan

# 5) 确认规则合理后再真投
python -m job_copilot apply --max 8

# 6) 看谁回了、谁在婉拒、谁要简历
python -m job_copilot replies

# 7) 读某个会话全文（回复前必做）
python -m job_copilot read --company 某某科技

# 8) 发一句话（默认只发文本，不自动发简历）
python -m job_copilot send --company 某某科技 --text "好呀，简历已发您～"
```

## 为什么必须先 `scan` 再 `apply`

`scan` 走完整套过滤但不点击，输出的是一张「会投 / 为什么跳过」的表。
**规则写错在这里改，代价是零**；等真投出去就没法撤回了。

## 目录结构

```
job_copilot/
├─ cdp.py        # CDP 连接、tab 管理、evaluate 封装、页内 fetch
├─ config.py     # 配置加载与默认值
├─ filter.py     # 薪资解码与闸门 / 新鲜度 / 去重 / 外包 / 行业黑名单
├─ search.py     # 列表页卡片解析、在线状态预取、逐页扫描
├─ apply.py      # 详情页读取（活跃时间、招聘方全名）、点「立即沟通」、额度弹窗
├─ chat.py       # 虚拟列表定位会话、读全文、insertText 发送、会话列表读取
├─ resume.py     # 「请求附件简历」同意卡 → 选择简历 → 发送
├─ classify.py   # 9 类消息分类（婉拒 / 要简历 / 提问 / 招呼 / 联系方式…）
├─ archive.py    # 投递记录、每日归档（JSON）
└─ cli.py        # 命令行入口
SKILL.md                     # 给 AI agent 用的技能说明
references/
├─ dom-recipes.md      # 各元素选择器与踩坑
├─ reply-strategies.md # 9 类消息怎么回
└─ ethics.md           # 限速、隐私、边界
```

从仓库根目录直接 `python -m job_copilot ...` 即可；也可以 `pip install -e .` 后用 `job-copilot` 命令。

## 配置要点

`config.json`（不要提交到 git）：

```jsonc
{
  "browser": { "debug_port": 9222 },
  "search": {
    "city_code": "101280600",      // 城市编码，自己从 URL 里抄
    "queries": ["用户增长", "产品运营"],
    "pages": [1, 2],
    "max_apply": 12,
    "interval_seconds": [20, 35]   // 每条之间的随机间隔，别调太小
  },
  "salary": { "min_k": 12 },
  "freshness": { "max_active_days": 3 },
  "dedupe": { "max_per_company": 2 },
  "title_include": ["运营", "增长", "会员"],
  "title_exclude": ["销售", "客服", "主播", "直播", "实习", "兼职"],
  "industry_blacklist": {
    "ecommerce": ["独立站", "跨境", "shopify"],
    "finance": ["保险", "信贷", "小贷"],
    "big_firms": ["腾讯", "字节"]
  }
}
```

## 已知坑（都写进 references 了）

1. **数字字形反爬**：薪资里的数字是私用区字符（`\ue031`–`\ue03a` 对应 `0`–`9`），不还原会把 `12-18K` 读成空。
2. **虚拟列表**：会话列表只渲染可视区，定位会话必须滚动 + 派发 `scroll` 事件，不能只 `querySelector`。
3. **发消息不能用 `innerHTML`/`appendChild`**：会带上 `<p>` 标签发出去，必须 `focus()` → `innerHTML=''` → `execCommand('insertText')`。
4. **投递脚本会抢 tab**：投递和回复分两个 tab，脚本选 tab 时要显式排除 `/chat`，否则回复页被导航走。
5. **别重放写操作**：读列表可以走页内 `fetch`，**点沟通、发消息一律走点击**。

## 免责声明

本项目仅供个人求职使用。使用前请自行确认目标平台的服务条款与当地法律。
作者不对账号被限制、数据丢失或任何衍生后果负责。**请把默认限速再调低一档**，
机器人式的请求密度对谁都没好处。

## License

MIT
