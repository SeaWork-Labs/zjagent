# 数据源清单与重扫方法

参考基准：《10 个主流 AI Agent Skill 市场平台横向对比》https://www.xmsumi.com/detail/2925
下面只保留**实扫确认有造价类技能**的源，以及必须常态监控的内置市场。

## 一类源 · 中文垂类（口径最对，优先推）

| 源 | 入口 | 检索方式 | 实扫结论 |
|---|---|---|---|
| SkillsBot | https://www.skillsbot.cn/category/199 | 直接抓「工程造价」分类页，`category/199` 就是造价类目 | 12 条，含玮德工程造价助手（广东全专业，5 个重复版本）、工程量计算器、造价数据库接口 |
| SkillsMP | https://skillsmp.com/zh + `/occupations/construction-and-extraction-occupations` | 按 creator 与 occupation 页翻，中文技能搜「造价」「定额」 | costing-master 是唯一国标 2024 口径的中文造价技能；建筑职业页另有估算、清标、变更类 |

## 二类源 · 建筑垂类大集合（量最大，海外定额）

| 源 | 入口 | 检索方式 | 实扫结论 |
|---|---|---|---|
| DDC 集合 | https://claudeskills.info/skills/datadrivenconstruction/ddc_skills_for_ai_agents_in_construction | 抓集合页技能列表，按 finance / documentation / pdf / image 标签筛 | 214 个技能，造价相关约 67 个，含 CWICR 55719 条工作项库；GitHub 263 star，最后更新 2026-02-14 |

## 三类源 · 英文通用市场（需筛适配性）

| 源 | 入口 | 检索关键词 |
|---|---|---|
| ClaudSkills | https://claudskills.com/skills/<name> | construction estimator、BOQ、takeoff、cost estimation |
| OpenSkillIndex | https://openskillindex.com | construction-takeoff、boq、quantity survey |
| ClawHub | `npx clawhub@latest install <name>` | open-construction-estimate、cost |
| Toolify 技能页 | https://www.toolify.ai/tw/openclaw-skills/ | 用来交叉核验 ClawHub 技能的安装命令与说明 |

## 四类源 · SeaWork 内置推荐市场 BuiltinMarket（常态监控）

用内置市场检索工具搜这 5 个词：`造价` `算量` `清单` `招标` `定额`。

2026-08-21 实测记录（关键纠正）：
- `造价` → **0 命中**
- `定额` → 0 命中
- `组价` → 0 命中
- `清单` → 38 条，但全是"检查清单/任务清单"(checklist) 含义，无一条工程量清单
- `cost` → 14 条，全为金融、电商、薪酬、公益类
- `construction` → 6 条，全为证券期权、生物信息类

结论：BuiltinMarket（官方内置推荐市场）确实**没有**造价垂直技能，但这是"官方推荐市场"的空白，**不等于 SeaWork 没有造价技能**——真正的造价技能在下面的第五类源。

## 五类源 · 第三方 SkillHub 社区技能商店（互联网商店）★用户明确只要这层

用户明确指令：**不要本机本地自建技能，只要互联网技能商店里的造价技能**。造价类垂直技能全部在这层（即 SkillHub 社区商店）。

- **SkillHub 社区市场**（skillhub.cn，第三方，中文，2.2 万+ 技能；安全优先级 内置市场 > SkillHub > ClawHub）。
- 已确认可安装并**已入库**的 SkillHub 造价技能：
  1. `@hongnan/shenji-audit-team` 工程造价审计AI助手（结算清/审计明/索赔通/清单准/指标衡 5 角色，国内口径，4.6/5 分，1.4 千次下载，v1.2.1）
  2. `@user_23ecf243/zjagent` 造价师智能体框架（不预装数据、实时缺口检测、三铁律、六类资产库 SQLite，v1.3.0 含清单清洗，国内口径）
  3. `boq-cleaner` / `mihuan-zaojia`（SkillHub 社区源，本机也已装，按用户要求保留为互联网商店源）
- 社区流传但**只有名字、无 URL/安装命令**、按硬规则未编造入库的一批（需用户给链接才能核验）：招标控制价编制辅助、结算审计复核、EPC 造价专项审查、变更签证复核、危大专项方案审查、监理月报细则生成、施工方案编制优化。
- 安装方式：① 对话安装（复制页面提示词发给 SeaWork，如 `请根据 https://skillhub.cn/install/skillhub.md,安装 @user_23ecf243/zjagent`）；② CLI（`curl -fsSL https://skillhub.cn/install/install.sh | bash` 后 `skillhub install @作者/技能名`）；③ 下载 Zip 导入项目级。
- **限制**：SkillHub 无公开搜索 API，模块无法自动抓取全量；只能"用户给链接/名字 → 实测安装"补全。具体技能必须逐条核验 URL 与安装命令，不可凭名字编造。

## 已排除的源

- skills.sh、Qoder Skills、Smithery、Skill-CN、虾技市场：实扫未见造价类垂直技能，不值得每轮都扫。半年复查一次。
- GitHub awesome 列表（awesome-claude-skills 等）：内容与 ClaudSkills、OpenSkillIndex 高度重叠，去重成本大于收益，只在追某个具体仓库时用。

## 重扫检索词表

中文：造价、工程造价、算量、工程量、清单计价、定额、组价、综合单价、招标控制价、投标报价、清标、结算审核、变更签证、进度款、审图、信息价、材料价格

英文：construction cost estimating、quantity takeoff、QTO、BOQ、bill of quantities、unit price database、bid analysis、change order、payment application、value engineering、BIM cost、IFC quantity

## 重扫后必做

1. 每条新条目按 `taxonomy.md` 的字段结构补全，`install` 只写页面明示的命令，推断的一律 `install_verified: false`。
2. `python scripts/ingest.py --file new_items.json` 入库并重渲染可读名录。
3. 老条目的 `heat` 和 `updated` 一并刷新——过期条目会被打分逻辑扣分，数据不刷新会误伤好技能。
