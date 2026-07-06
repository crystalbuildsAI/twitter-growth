# Twitter/X 自主增长引擎

一个自动运转的 Twitter 涨粉系统:**每天早上自动完成实况调研 → 选题 → 起草 →
红队审稿 → 大佬回复建议,产出一份你只需审阅、点一下就能发布的简报。**
目标:每月 +5,000 高质量关注者,长期复利个人影响力——质量 > 数量,
原创 > 跟风,长期声誉 > 短期爆款。

```
每天 06:00(北京时间,GitHub Actions 自动运行)
  实况调研(4 条赛道 + 大佬雷达:Elon/Sam Altman/Karpathy/pg/Naval…)
    → 今日要闻排序 + 预判清单(有日期、可验证的预测)
    → 三种编辑视角出原创选题,弱想法直接杀掉
    → 按你的文风起草,红队逐条核实数字、打分
    → 大佬帖子下的高质量回复草稿(只加干货,不做 reply-guy)
    → growth/briefs/YYYY-MM-DD.md ← 你审阅,点 [→ post this] 发布
    → 简报网页自动更新(GitHub Pages),朋友打开链接就能看
```

**你唯一要做的事:** 打开当天的 brief(网页或 issue 通知),点发布链接。

## 上传到 GitHub(一次性,3 步)

1. 在 GitHub 新建一个空仓库(比如 `twitter-growth`),把本文件夹全部内容上传
   (网页上传,或 `git init && git add -A && git commit -m init &&
   git remote add origin <你的仓库地址> && git push -u origin main`)。
2. 仓库 **Settings → Secrets and variables → Actions** 添加 secret
   `ANTHROPIC_API_KEY`(在 https://console.anthropic.com/ 获取)——
   每日简报 + 周报从此自动运行。
3. 仓库 **Settings → Pages → Source** 选 **GitHub Actions**——
   简报网页(含 RSS 订阅)自动发布到 `https://<你的用户名>.github.io/<仓库名>/`。

## 本地使用(Cursor / 终端)

```bash
pip install -r requirements.txt
cp config.example.yaml config.yaml      # 填 api_key;或 export ANTHROPIC_API_KEY=...
python3 -m growth.daily doctor          # 体检
python3 -m growth.daily brief           # 手动生成今日简报
python3 -m growth.daily site            # 构建网页 → site/index.html
python3 -m pytest tests/ -q             # 测试(离线,不花 token)
```

在 **Cursor / Claude Code** 里打开本仓库,还可以直接用 skill(免 API key,
AI 自己当引擎做调研和写作):

```
/growth              今日 brief
/growth retro        读 X 分析数据,用证据进化打法
/growth weekly       周报:预测账本、定位检查、下周计划
/growth voice        用你的推特存档校准文风
/growth publish "…"  记录已发布内容(喂给学习循环)
/growth-setup        新用户引导:一轮访谈,个性化整套系统
```

## 系统怎么变聪明(学习闭环)

系统的"大脑"在 `growth/strategy/` 四个 markdown 文件里,每次生成都会读取,
并且**只凭证据进化**(每次改动都是可审查的 git diff):

| 文件 | 内容 | 进化方式 |
|---|---|---|
| `voice.md` | 你的文风 | `/growth voice` 读你的推特存档重写;也可手改 |
| `positioning.md` | 北极星、内容支柱、观点主线 | 你编辑;周报建议修订 |
| `playbook.md` | 什么内容有效(证据 vs 假设) | `retro` 用数据升降级 |
| `experiments.md` | 实验清单 + 结果 | 每日选一个实验,`retro` 结算 |

喂两个输入,飞轮就转起来:每次发布后 `python3 -m growth.daily log-published
"发的原文"`(10 秒);每一两周把 X 后台的 analytics CSV 丢进
`growth/data/analytics/` 跑 `retro`。个人数据目录 `growth/data/` 已
gitignore,永不上传。

## 大佬回复(涨粉的第二引擎)

每天的雷达盯 14 个大账号(Elon Musk、Sam Altman、Karpathy、Paul Graham、
Naval、Jensen Huang 等,可在 config.yaml 改),找到他们 48 小时内的可回复
时机,起草**能让对方真的想回、让他们的粉丝点进你主页的干货回复**——补一个
对方没有的数据、一个反例、一个锋利的问题。规矩写死在系统里:绝不"Great
point!",绝不硬蹭;每天 2-5 条精品回复,胜过 20 条灌水。

## 编辑宪法(每个环节强制执行)

- 事实只来自当天的实况搜索,全部带出处;绝不编造数字、引语、事件。
- 第一行就是整条推文;单推 <280 字符;不用 hashtag、不用"🧵"、不喊"Hot take"。
- 每条成稿都带:为什么是今天、格式、诚实评分(多数推文就是 5 分)、红队备注。
- 有日期、可证伪的预测是复利资产——每天的"预测账本"公开结算对错,错了照记。
- 慢新闻日出短简报是系统在正常工作,不是失灵。

## 调参

全部可调项在 `config.yaml` 的 `growth:` 段(时区、模型、大佬名单、调研赛道),
各环节的编辑逻辑是 `growth/prompts/` 里的纯 markdown——改了立即生效。
