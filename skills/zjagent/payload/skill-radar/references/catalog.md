# 造价技能名录（人可读版）
> ⚠️ **分享版说明**：本文件为原创方法论/解读内容，可直接使用；但**文中示例所依赖的数据库本版不含**（国家规范原文层 `规范库/kb/`、红线判定卡 `规范库/cards/`、定额库 `定额库/`）。文中检索命令需挂载「完整数据库包」后才会返回结果；未挂载时脚本会显式报 🔴 缺口，不会静默返回空结果。获取与挂载方式见《数据库获取与挂载指引.md》。


扫描日期 2026-08-21　共 46 条　分类规范见 taxonomy.md

> SeaWork 内置推荐市场(BuiltinMarket)搜 造价/定额/组价=0，清单=38条但全是 checklist 非工程量清单；造价类垂直技能全部在第三方 SkillHub 社区商店(skillhub.cn，中文，2.2万+技能)这个互联网商店里。已确认可安装并入库的 SkillHub 造价技能：@hongnan/shenji-audit-team(工程造价审计AI助手)、@user_23ecf243/zjagent(造价师智能体框架)，及 SkillHub 社区源 boq-cleaner/蜜獾造价。另有社区流传的一批技能名(招标控制价编制辅助/结算审计复核/EPC造价审查/变更签证复核/危大方案审查/监理月报生成)只有名字无 URL/安装命令，按硬规则未编造入库，需用户给链接核验。

适配列含义：国标2024 可直接用；省级定额 换省要重建知识库；海外体系 只取方法论、价格必须换本地信息价；未知 为技术中立工具，与定额口径无关。

## 决策概算（11 条）

| 技能 | 能力 | 专业 | 适配 | 热度 | 源 | 干什么 |
|---|---|---|---|---|---|---|
| ConstructionEstimatorPro | 组价/编标 | 土建结构/BIM通用 | 海外体系 | 2100stars | skillsmp | 完整估算与成本管理系统：估算、投标提案、成本分解、价值工程、变更单、预算跟踪，触发词含 RSMeans。母仓库 2.1k star，热度最高的一条，但定额体系是海外的。 |
| cost-estimation-resource | 组价 | BIM通用 | 海外体系 | 144installs | ddc | 资源法算成本：工作项加实物消耗量定额加当期价格，和国内定额组价逻辑同源，方法论最值得对照。 |
| bim-cost-estimation-cwicr | 组价/算量 | BIM通用 | 海外体系 | 95installs | ddc | 从 BIM 模型自动组价，靠 AI 分类加向量搜索匹配 CWICR 库 55719 条工作项。整包命令会装 214 个技能，建议只 copy 需要的子目录。 |
| open-construction-estimate | 算量/组价 | BIM通用 | 海外体系 | 93installs | clawhub | 把 IFC 构件语义匹配到 55000+ 标准工作项做自动组价，用 TF-IDF 加 Sentence Transformer 双路匹配，带地区系数，导出 Excel。清单特征到定额子目的匹配算法可直接参考。 |
| cwicr-risk-calculator | 组价 | BIM通用 | 海外体系 | 80installs | ddc | 风险调整估算：应急费、蒙特卡洛模拟、概率分布。投标报价策略可用。 |
| cwicr-value-engineering | 组价/审核 | BIM通用 | 海外体系 | 78installs | ddc | 价值工程：保功能保质量的前提下找替代降本方案，对应限额设计优化。 |
| historical-cost-analyzer | 组价/询价 | BIM通用 | 未知 | 75installs | ddc | 历史成本做基准比对、趋势分析和估算校准，即造价指标库的分析层。 |
| 工程量计算器 | 算量 | 土建结构/BIM通用 | 未知 | 34installs | skillsbot | 从图纸或 BIM 模型算混凝土体积、钢筋重量、土方量，支持单位换算和损耗系数。土建向，机电基本用不上。 |
| 工程造价数据库接口 | 组价/询价 | BIM通用 | 海外体系 | 22installs | skillsbot | 查 RS Means 类造价库：单位成本、班组生产率、设备费率、材料价格，带地区和时间调整。数据是境外口径，价值在于接口设计范式，可仿它接江苏信息价。 |
| Construction Estimator (ID8Labs) | 算量/组价/编标 | 土建结构/BIM通用 | 海外体系 | 0installs | claudskills | 3599 字的长 SKILL.md：详细估算、材料算量、人工计算、投标准备、价值工程，覆盖住宅与商业。安装命令是页面明示的，可直接用。 |
| 造价师智能体框架 @user_23ecf243/zjagent | 算量/组价/审核/编标/询价 | 安装机电/土建结构/市政交通/装饰园林/BIM通用 | 国标2024 | 0installs | skillhub | SkillHub 社区技能（作者 user_23ecf243，v1.3.0，4天前更新）。通用造价师智能体框架：不预装数据、实时缺口检测、三铁律(出处可溯/拿不准就停/过程留痕)、六类资产库(SQLite 落地)、v1.3.0 新增清单清洗(9列标准化+单位红线校验)。教用户建自己的造价知识资产，首个垂直切片是机电安装，框架适配全专业。国内口径。 |

## 招标清单（34 条）

| 技能 | 能力 | 专业 | 适配 | 热度 | 源 | 干什么 |
|---|---|---|---|---|---|---|
| ConstructionEstimatorPro | 组价/编标 | 土建结构/BIM通用 | 海外体系 | 2100stars | skillsmp | 完整估算与成本管理系统：估算、投标提案、成本分解、价值工程、变更单、预算跟踪，触发词含 RSMeans。母仓库 2.1k star，热度最高的一条，但定额体系是海外的。 |
| 工程造价审计AI助手 @hongnan/shenji-audit-team | 审核/组价/算量/询价 | BIM通用/安装机电/土建结构/市政交通/装饰园林 | 国标2024 | 1400installs | skillhub | SkillHub 商店技能（贵州虹楠网络科技/科恩实验室，评分4.6/5，1.4千次下载，v1.2.1，3天前更新）。含结算清/审计明/索赔通/清单准/指标衡5角色，覆盖工程量清单计价、竣工结算审核、造价审计、工程索赔、指标库、全过程造价控制。国内口径。 |
| bid-tender-review 投标包审查 | 审核 | BIM通用 | 海外体系 | 1200stars | skillsmp | 清标神器思路：查范围缺口、甩责任的排除条款、单价异常红旗、产值表前载取费，出缺口台账+排除风险表+定标建议。逻辑通用，中国清标可直接借。 |
| dwg-to-excel | 审图/算量 | BIM通用/安装机电 | 未知 | 258installs | ddc | 集合内装机量第一：DWG 转 Excel 库，提图层、块、属性和几何，不需要 Autodesk 授权。机电按图层提管线长度的硬工具。 |
| cad-to-data | 审图/算量 | BIM通用 | 未知 | 238installs | ddc | Revit、IFC、DWG、DGN 统一转结构化数据，算量前的数据入口。 |
| construction-takeoff PDF 图纸算量 | 算量/审图 | 土建结构/BIM通用 | 海外体系 | 200stars | openskillindex | LangGraph 编排的 PDF 图纸算量：视觉读图提量、按 CSI 分部归类、算成本、出多表 Excel。单价是佛罗里达 2025 市场价，人工 75 美元/时，价格必须换掉。技术管道值得研究。 |
| drawing-analyzer | 审图 | BIM通用 | 未知 | 183installs | ddc | 读施工图提尺寸、注释、图例符号和元数据，支撑算量与设计审查自动化，即 AI 审图底座。 |
| cost-estimation-resource | 组价 | BIM通用 | 海外体系 | 144installs | ddc | 资源法算成本：工作项加实物消耗量定额加当期价格，和国内定额组价逻辑同源，方法论最值得对照。 |
| bim-qto | 算量 | BIM通用 | 未知 | 124installs | ddc | 从 BIM/CAD 提量并按类型、楼层、区域分组出 QTO 报告。纯提量不涉定额口径。 |
| ifc-data-extraction | 算量/审图 | BIM通用 | 未知 | 123installs | ddc | IfcOpenShell 解析 IFC：提工程量、属性、空间关系并导出。 |
| cwicr-takeoff-helper | 算量 | BIM通用 | 海外体系 | 100installs | ddc | 按尺寸算量、套损耗系数、推荐关联工作项。 |
| ifc-qto-extraction | 算量 | BIM通用/安装机电 | 未知 | 99installs | ddc | 从 IFC/Revit 提构件数量、面积、体积、长度并分组报告。机电管线按系统提量可用。 |
| bim-cost-estimation-cwicr | 组价/算量 | BIM通用 | 海外体系 | 95installs | ddc | 从 BIM 模型自动组价，靠 AI 分类加向量搜索匹配 CWICR 库 55719 条工作项。整包命令会装 214 个技能，建议只 copy 需要的子目录。 |
| bid-analysis-comparator | 审核 | BIM通用 | 未知 | 95installs | ddc | 多家投标横向比对打分、找范围缺口、给推荐意见。 |
| open-construction-estimate | 算量/组价 | BIM通用 | 海外体系 | 93installs | clawhub | 把 IFC 构件语义匹配到 55000+ 标准工作项做自动组价，用 TF-IDF 加 Sentence Transformer 双路匹配，带地区系数，导出 Excel。清单特征到定额子目的匹配算法可直接参考。 |
| pdf-to-structured | 审图/审核 | BIM通用 | 未知 | 91installs | ddc | 施工 PDF 提结构化数据：规格、材料表、进度、报表转 Excel/CSV/JSON，带 OCR 和 pdfplumber。扫描版清单提取可用。 |
| cwicr-quantity-matcher | 组价/算量 | BIM通用 | 海外体系 | 84installs | ddc | 把工程量映射到成本代码并校验数量，等于清单项到定额子目的匹配层，做匹配引擎时重点参考。 |
| auto-estimate-generator | 组价 | BIM通用 | 海外体系 | 82installs | ddc | 拿 QTO 数据套定价规则自动出估算，规则引擎写法可借。 |
| contract-clause-extractor | 审核 | BIM通用 | 未知 | 81installs | ddc | 提合同关键条款：付款条件、变更程序、争议解决、保修、风险分配。合同商务风险识别直接可用。 |
| bim-classification-ai | 组价 | BIM通用 | 海外体系 | 79installs | ddc | 用 AI 把 BIM 构件映射到 UniFormat、MasterFormat 分类码。换成清单编码体系就是自动列项。 |
| cwicr-bid-analyzer | 审核 | BIM通用 | 海外体系 | 78installs | ddc | 拿基准库比对投标价、揪定价异常、支持评标决策，即清标与不平衡报价识别。 |
| labor-rate | 询价/组价 | BIM通用 | 海外体系 | 77installs | ddc | 算人工费率含间接费、福利和生产率因素，带地区费率库和班组组合。 |
| cwicr-waste-calculator | 算量 | BIM通用 | 海外体系 | 77installs | ddc | 算材料损耗：损耗率、切割损失、溢出系数。 |
| cwicr-overhead-markup | 组价 | BIM通用 | 海外体系 | 76installs | ddc | 算间接费、现场经费和利润加价。取费基数口径和国内不同，逻辑框架可用。 |
| 工程量计算器 | 算量 | 土建结构/BIM通用 | 未知 | 34installs | skillsbot | 从图纸或 BIM 模型算混凝土体积、钢筋重量、土方量，支持单位换算和损耗系数。土建向，机电基本用不上。 |
| costing-master 中国造价实务助手 | 审核/组价/编标 | 土建结构/安装机电/市政交通/装饰园林 | 国标2024 | 29stars | skillsmp | 全场景最对口的一条：以 GB/T 50500-2024 为基准做清单特征与漏项检查、结算审核、变更签证、材料价差、投标报价与清标，输出可复核台账和补资料清单。缺点是单人维护、star 少。 |
| 工程造价数据库接口 | 组价/询价 | BIM通用 | 海外体系 | 22installs | skillsbot | 查 RS Means 类造价库：单位成本、班组生产率、设备费率、材料价格，带地区和时间调整。数据是境外口径，价值在于接口设计范式，可仿它接江苏信息价。 |
| 玮德工程造价助手 | 组价/询价/审核 | 土建结构/安装机电/市政交通/装饰园林 | 省级定额 | 6installs | skillsbot | 广东省口径：定额套用与换算、清单编制(GB/T 50500-2024)、清单编码、信息价、计价争议、定额解释勘误。江苏项目用不了知识库，只能借流程。页面上有 5 个重复版本，装最新那个。 |
| 装修报价审核专家 | 审核 | 装饰园林 | 未知 | 1installs | skillsbot | 面向业主的装修报价单避坑：识别单价猫腻、隐形消费、半包全包差异。To C 向，专业项目参考价值有限。 |
| Construction Estimator (ID8Labs) | 算量/组价/编标 | 土建结构/BIM通用 | 海外体系 | 0installs | claudskills | 3599 字的长 SKILL.md：详细估算、材料算量、人工计算、投标准备、价值工程，覆盖住宅与商业。安装命令是页面明示的，可直接用。 |
| BOQ 工程量清单管理 | 编标/组价 | BIM通用 | 海外体系 | 0installs | claudskills | Excel 版 BOQ 生成与管理，五大标准工作分项、材料与人工单价分列自动合价。原文是泰文的泰国口径，只能拿表结构思路。 |
| boq-cleaner 清单计价表清洗合并 | 算量/审核 | BIM通用/安装机电 | 国标2024 | 0installs | skillhub | 分部分项工程量清单计价表数据清洗与合并：自动识别含'分部分项'的工作表，提取8核心字段(序号/编码/名称/特征/单位/量/单价/合价)，清洗校验并合并多 Excel。国内清单口径。SkillHub 社区源，本机已装。 |
| 蜜獾造价 mihuan-zaojia | 组价/询价 | BIM通用 | 国标2024 | 0installs | skillhub | 完全市场化报价（不依赖统一定额，纯市场价格组价）：参考区域类似项目报价或市场价智能组价，汇总分部分项/措施费/税金，输出四表清单。需项目特征描述。SkillHub 社区源。 |
| 造价师智能体框架 @user_23ecf243/zjagent | 算量/组价/审核/编标/询价 | 安装机电/土建结构/市政交通/装饰园林/BIM通用 | 国标2024 | 0installs | skillhub | SkillHub 社区技能（作者 user_23ecf243，v1.3.0，4天前更新）。通用造价师智能体框架：不预装数据、实时缺口检测、三铁律(出处可溯/拿不准就停/过程留痕)、六类资产库(SQLite 落地)、v1.3.0 新增清单清洗(9列标准化+单位红线校验)。教用户建自己的造价知识资产，首个垂直切片是机电安装，框架适配全专业。国内口径。 |

## 施工管控（12 条）

| 技能 | 能力 | 专业 | 适配 | 热度 | 源 | 干什么 |
|---|---|---|---|---|---|---|
| ConstructionEstimatorPro | 组价/编标 | 土建结构/BIM通用 | 海外体系 | 2100stars | skillsmp | 完整估算与成本管理系统：估算、投标提案、成本分解、价值工程、变更单、预算跟踪，触发词含 RSMeans。母仓库 2.1k star，热度最高的一条，但定额体系是海外的。 |
| 工程造价审计AI助手 @hongnan/shenji-audit-team | 审核/组价/算量/询价 | BIM通用/安装机电/土建结构/市政交通/装饰园林 | 国标2024 | 1400installs | skillhub | SkillHub 商店技能（贵州虹楠网络科技/科恩实验室，评分4.6/5，1.4千次下载，v1.2.1，3天前更新）。含结算清/审计明/索赔通/清单准/指标衡5角色，覆盖工程量清单计价、竣工结算审核、造价审计、工程索赔、指标库、全过程造价控制。国内口径。 |
| change-order-writer 变更单编写 | 编标/组价 | BIM通用 | 海外体系 | 1200stars | skillsmp | 写站得住的变更单：合同条款依据、范围增量、人材机与管理利润分项报价、工期影响、保留索赔权。对应国内变更签证核量。 |
| budget-variance-analyzer | 审核 | BIM通用 | 未知 | 82installs | ddc | 预算与实际偏差分析、超支识别、最终成本预测，即动态成本管控核心表。 |
| change-order-processor | 审核/组价 | BIM通用 | 海外体系 | 78installs | ddc | 变更单全流程：成本、审批、对工期与预算的影响，留审计轨迹。对应变更签证核量。 |
| cash-flow-forecaster | 审核 | BIM通用 | 未知 | 78installs | ddc | 按进度和成本数据预测现金流，出 S 曲线和付款预测。 |
| labor-rate | 询价/组价 | BIM通用 | 海外体系 | 77installs | ddc | 算人工费率含间接费、福利和生产率因素，带地区费率库和班组组合。 |
| cwicr-waste-calculator | 算量 | BIM通用 | 海外体系 | 77installs | ddc | 算材料损耗：损耗率、切割损失、溢出系数。 |
| payment-application-processor | 审核/编标 | BIM通用 | 海外体系 | 76installs | ddc | 进度款申请：校验产值表、算保留金、跟踪开票，出 G702/G703 表。国内进度款审核可借流程，表格要换。 |
| costing-master 中国造价实务助手 | 审核/组价/编标 | 土建结构/安装机电/市政交通/装饰园林 | 国标2024 | 29stars | skillsmp | 全场景最对口的一条：以 GB/T 50500-2024 为基准做清单特征与漏项检查、结算审核、变更签证、材料价差、投标报价与清标，输出可复核台账和补资料清单。缺点是单人维护、star 少。 |
| CPM 进度计划生成器 | 编标 | BIM通用 | 未知 | 7installs | skillsbot | 关键路径法排进度、算浮动时间、资源平衡、出甘特图与网络图。造价的邻居能力，做进度款和工期索赔时配套用。 |
| 造价师智能体框架 @user_23ecf243/zjagent | 算量/组价/审核/编标/询价 | 安装机电/土建结构/市政交通/装饰园林/BIM通用 | 国标2024 | 0installs | skillhub | SkillHub 社区技能（作者 user_23ecf243，v1.3.0，4天前更新）。通用造价师智能体框架：不预装数据、实时缺口检测、三铁律(出处可溯/拿不准就停/过程留痕)、六类资产库(SQLite 落地)、v1.3.0 新增清单清洗(9列标准化+单位红线校验)。教用户建自己的造价知识资产，首个垂直切片是机电安装，框架适配全专业。国内口径。 |

## 结算审计（8 条）

| 技能 | 能力 | 专业 | 适配 | 热度 | 源 | 干什么 |
|---|---|---|---|---|---|---|
| 工程造价审计AI助手 @hongnan/shenji-audit-team | 审核/组价/算量/询价 | BIM通用/安装机电/土建结构/市政交通/装饰园林 | 国标2024 | 1400installs | skillhub | SkillHub 商店技能（贵州虹楠网络科技/科恩实验室，评分4.6/5，1.4千次下载，v1.2.1，3天前更新）。含结算清/审计明/索赔通/清单准/指标衡5角色，覆盖工程量清单计价、竣工结算审核、造价审计、工程索赔、指标库、全过程造价控制。国内口径。 |
| pdf-to-structured | 审图/审核 | BIM通用 | 未知 | 91installs | ddc | 施工 PDF 提结构化数据：规格、材料表、进度、报表转 Excel/CSV/JSON，带 OCR 和 pdfplumber。扫描版清单提取可用。 |
| contract-clause-extractor | 审核 | BIM通用 | 未知 | 81installs | ddc | 提合同关键条款：付款条件、变更程序、争议解决、保修、风险分配。合同商务风险识别直接可用。 |
| costing-master 中国造价实务助手 | 审核/组价/编标 | 土建结构/安装机电/市政交通/装饰园林 | 国标2024 | 29stars | skillsmp | 全场景最对口的一条：以 GB/T 50500-2024 为基准做清单特征与漏项检查、结算审核、变更签证、材料价差、投标报价与清标，输出可复核台账和补资料清单。缺点是单人维护、star 少。 |
| 玮德工程造价助手 | 组价/询价/审核 | 土建结构/安装机电/市政交通/装饰园林 | 省级定额 | 6installs | skillsbot | 广东省口径：定额套用与换算、清单编制(GB/T 50500-2024)、清单编码、信息价、计价争议、定额解释勘误。江苏项目用不了知识库，只能借流程。页面上有 5 个重复版本，装最新那个。 |
| 装修报价审核专家 | 审核 | 装饰园林 | 未知 | 1installs | skillsbot | 面向业主的装修报价单避坑：识别单价猫腻、隐形消费、半包全包差异。To C 向，专业项目参考价值有限。 |
| boq-cleaner 清单计价表清洗合并 | 算量/审核 | BIM通用/安装机电 | 国标2024 | 0installs | skillhub | 分部分项工程量清单计价表数据清洗与合并：自动识别含'分部分项'的工作表，提取8核心字段(序号/编码/名称/特征/单位/量/单价/合价)，清洗校验并合并多 Excel。国内清单口径。SkillHub 社区源，本机已装。 |
| 造价师智能体框架 @user_23ecf243/zjagent | 算量/组价/审核/编标/询价 | 安装机电/土建结构/市政交通/装饰园林/BIM通用 | 国标2024 | 0installs | skillhub | SkillHub 社区技能（作者 user_23ecf243，v1.3.0，4天前更新）。通用造价师智能体框架：不预装数据、实时缺口检测、三铁律(出处可溯/拿不准就停/过程留痕)、六类资产库(SQLite 落地)、v1.3.0 新增清单清洗(9列标准化+单位红线校验)。教用户建自己的造价知识资产，首个垂直切片是机电安装，框架适配全专业。国内口径。 |

## 指标沉淀（7 条）

| 技能 | 能力 | 专业 | 适配 | 热度 | 源 | 干什么 |
|---|---|---|---|---|---|---|
| unit-price-database-manager | 询价/组价 | BIM通用 | 海外体系 | 2100stars | skillsmp | 管单价库：更新价格、跟踪供应商、套地区系数、留历史记录。做自建材料价格库时可以直接抄它的库表设计思路。 |
| 工程造价审计AI助手 @hongnan/shenji-audit-team | 审核/组价/算量/询价 | BIM通用/安装机电/土建结构/市政交通/装饰园林 | 国标2024 | 1400installs | skillhub | SkillHub 商店技能（贵州虹楠网络科技/科恩实验室，评分4.6/5，1.4千次下载，v1.2.1，3天前更新）。含结算清/审计明/索赔通/清单准/指标衡5角色，覆盖工程量清单计价、竣工结算审核、造价审计、工程索赔、指标库、全过程造价控制。国内口径。 |
| budget-variance-analyzer | 审核 | BIM通用 | 未知 | 82installs | ddc | 预算与实际偏差分析、超支识别、最终成本预测，即动态成本管控核心表。 |
| historical-cost-analyzer | 组价/询价 | BIM通用 | 未知 | 75installs | ddc | 历史成本做基准比对、趋势分析和估算校准，即造价指标库的分析层。 |
| cwicr-rate-updater | 询价 | BIM通用 | 海外体系 | 75installs | ddc | 用外部市场价更新资源费率、套通胀调整、留费率历史。自建材料库的载价更新可仿。 |
| cwicr-data-loader | 组价 | BIM通用 | 海外体系 | 75installs | ddc | 从 Parquet、Excel、CSV 多格式加载解析成本库，是整套 CWICR 技能的数据底座。自建定额库的加载层可仿。 |
| 造价师智能体框架 @user_23ecf243/zjagent | 算量/组价/审核/编标/询价 | 安装机电/土建结构/市政交通/装饰园林/BIM通用 | 国标2024 | 0installs | skillhub | SkillHub 社区技能（作者 user_23ecf243，v1.3.0，4天前更新）。通用造价师智能体框架：不预装数据、实时缺口检测、三铁律(出处可溯/拿不准就停/过程留痕)、六类资产库(SQLite 落地)、v1.3.0 新增清单清洗(9列标准化+单位红线校验)。教用户建自己的造价知识资产，首个垂直切片是机电安装，框架适配全专业。国内口径。 |

## 安装方式速查

| 技能 | 安装 | 已验证 |
|---|---|---|
| costing-master 中国造价实务助手 | `源仓库 github/jayden-lg/costing-master，按页面提示克隆后放入 skills 目录` | 否，需核验 |
| 玮德工程造价助手 | `SkillsBot 页面点安装或调 API` | 否，需核验 |
| ConstructionEstimatorPro | `源仓库 LeoYeAI/openclaw-master-skills` | 否，需核验 |
| bid-tender-review 投标包审查 | `源仓库 mohitagw15856/pm-claude-skills` | 否，需核验 |
| Construction Estimator (ID8Labs) | `mkdir -p ~/.workbuddy/skills/construction-estimator && curl -L https://claudskills.com/skills/construction-estimator/SKILL.md -o ~/.workbuddy/skills/construction-estimator/SKILL.md` | 是 |
| BOQ 工程量清单管理 | `mkdir -p ~/.workbuddy/skills/boq && curl -L https://claudskills.com/skills/boq/SKILL.md -o ~/.workbuddy/skills/boq/SKILL.md` | 是 |
| construction-takeoff PDF 图纸算量 | `T=$(mktemp -d) && git clone --depth=1 https://github.com/majiayu000/claude-skill-registry "$T" && mkdir -p ~/.workbuddy/skills && cp -r "$T/skills/data/construction-takeoff" ~/.workbuddy/skills/construction-takeoff && rm -rf "$T"` | 是 |
| open-construction-estimate | `npx clawhub@latest install open-construction-estimate` | 是 |
| bim-cost-estimation-cwicr | `npx -y skills add datadrivenconstruction/ddc_skills_for_ai_agents_in_construction --agent claude-code` | 是 |
| boq-cleaner 清单计价表清洗合并 | `SkillHub 对话式安装 或 网页搜索 boq-cleaner；本机已装于 ~/.workbuddy/skills/` | 是 |
| 蜜獾造价 mihuan-zaojia | `SkillHub 对话式安装 或 网页搜索 蜜獾造价；本机已装` | 是 |
| 工程造价审计AI助手 @hongnan/shenji-audit-team | `skillhub install @hongnan/shenji-audit-team（或复制页面提示词对话安装）` | 是 |
| 造价师智能体框架 @user_23ecf243/zjagent | `skillhub install @user_23ecf243/zjagent（或复制页面提示词对话安装：请根据 https://skillhub.cn/install/skillhub.md,安装 @user_23ecf243/zjagent）` | 是 |

_由 scripts/ingest.py 渲染，最后更新 2026-08-21_
