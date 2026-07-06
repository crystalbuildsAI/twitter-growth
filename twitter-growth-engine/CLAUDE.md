# CLAUDE.md

本仓库是一个 **Twitter/X 自主增长引擎**(`growth/`):每日实况调研 →
红队成稿 brief → 大佬回复建议,目标每月 +5,000 高质量关注者。

## 会话入口规则

- 用户表达要做增长("今天的 brief""生成简报""跑一遍"),或打招呼没给具体
  任务:**触发 `/growth` skill**(无 API key 时 Claude 自己当引擎跑实况调研
  和写作)。新用户/朋友 fork 的个性化:`/growth-setup`。
- 用户明确在改引擎代码/部署:正常处理。

## 速查

- 编辑记忆在 `growth/strategy/*.md`——只凭证据(retro/weekly)或用户明确
  要求修改,每次改动都是可审查的 git diff
- "今天"按 `growth.timezone`(默认 Asia/Shanghai)计算,不是 UTC——CI 在夜里跑
- brief 的一键发布链接由 `growth/links.py` 生成(幂等);简报网页由
  `growth/site.py` 构建,`publish-site.yml` 自动发到 GitHub Pages
- 个人数据(X 分析导出、推特存档)放 gitignored 的 `growth/data/`,永不提交
- GitHub Actions:每日 brief(北京 06:00)+ 周报(周一 06:00)自动生成并开
  review issue,需要 `ANTHROPIC_API_KEY` secret
- 配置:`config.yaml`(gitignored;示例在 `config.example.yaml`);API key 用
  `ai.api_key` 或 `ANTHROPIC_API_KEY`
- 测试:`python3 -m pytest tests/ -q`(离线,API client 已 fake);改动
  growth/ 后必须跑
