import { createContext, createElement, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
export type Locale = 'en' | 'zh'
const zh: Record<string, string> = Object.fromEntries(
  `
Value-chain pulse|价值链脉冲
Observe the data|观测数据
Compare editions|跨期对比
Track build-out|追踪建设进展
AI & BESS sandbox|算力与储能沙盒
Model annual supply|年度供给建模
Claim auditor|声明核查
Check a statement|核验声明
Research desk|研究工作台
Trace source evidence|追踪数据证据
Frozen reference|冻结参考数据
Connected API|已连接 API
% of demand · remaining grid supply|需求占比 · 剩余电网供给
. Compatible magnitude units are normalized; capacity and energy are different dimensions. U.S. uses EIA utility-scale scope; other covered areas use Ember all-sector scope and published capacity.|。同量纲单位可换算；装机容量与发电量属于不同物理量。美国采用 EIA 公用事业级口径，其余采用 Ember 全行业口径。
. Published source definitions and missing values are retained. World is supplied by Ember.|。保留原始数据定义和缺失值；全球总量由 Ember 提供。
01 / Observed research|01 / 观测研究
02 / Observed comparison|02 / 观测对比
03 / Deterministic scenario|03 / 确定性情景
04 / Claim validation|04 / 声明核验
2026–2030 published plans|2026–2030 已公布计划
: missing observation|：缺失观测值
; solar|；光伏
; wind|；风电
AI load & battery sandbox|算力负荷与储能沙盒
ATB modeled benchmarks|ATB 模型基准
ATB representative technology benchmarks|ATB 代表性技术基准
Absent values remain unavailable; they are not inserted as zero. Capacity is Ember's published capacity field, not EIA net summer capacity.|缺失值保持不可用，不以零填充。装机采用 Ember 公布字段，而非 EIA 夏季净容量。
Absolute difference|绝对差值
Across areas|跨地区
Across years|跨年度
All sectors / includes rooftop|全行业 / 含屋顶光伏
Annual clean target|年度清洁能源目标
Annual energy balance|年度能量平衡
Annual energy matching does not establish hourly dispatch feasibility, reliability or a buildable site. Storage is sized by a specified power and duration assumption.|年度能量匹配不代表逐时调度可行性、可靠性或项目可建性；储能规模由指定功率和时长假设确定。
Annual load|年度用电
Annual net generation|年度净发电量
Annual time series|年度时间序列
Area|地区
Area A|地区 A
Area B|地区 B
Area demand|地区电力需求
Assumption-dependent outputs|假设驱动结果
Assumptions|参数假设
Australia · Ember|澳大利亚 · Ember
Available published context|已公布的背景数据
Avoided CO₂|避免的 CO₂
Battery energy|储能电量
Brazil · Ember|巴西 · Ember
Build-out pipeline|建设计划
Bundled snapshot|内置快照
CAPEX range|资本开支区间
Canada · Ember|加拿大 · Ember
Capacity|装机容量
Capacity [GW] = Generation [TWh] × 1,000 ÷ (Hours × Capacity factor)|容量 [GW] = 发电量 [TWh] × 1,000 ÷（小时数 × 容量因子）
Capacity build-out|装机建设进展
Capacity differential|装机差值
Change the inputs|调整输入
China · Ember|中国 · Ember
China|中国
Germany|德国
India|印度
World|全球
Australia|澳大利亚
Brazil|巴西
Canada|加拿大
France|法国
Indonesia|印度尼西亚
Iran|伊朗
Italy|意大利
Japan|日本
South Korea|韩国
Mexico|墨西哥
Poland|波兰
Russia|俄罗斯
Saudi Arabia|沙特阿拉伯
Spain|西班牙
Türkiye|土耳其
Taiwan|台湾
United Kingdom|英国
Vietnam|越南
Choose a sample or enter an exact claim. Results will identify dimensional errors, scope mismatches and unsupported values.|选择示例或输入具体声明，结果识别量纲错误、口径不匹配及无证据量值。
Choose distinct areas or available years in chronological order.|请选择不同地区，或按时间顺序选择可用年份。
Claim text|声明文本
Claim unit|声明单位
Claim value|声明值
Compare renewable build-out|对比新能源建设
Comparison region|对比地区
Comparison selection|选择对比
Connected|连接模式
Constant 2023 USD|2023 年不变美元
Continuous assumed demand|持续负荷假设
Contrast countries or years without mixing the EIA utility-scale and Ember all-sector scopes.|对比国家或年份，避免混用 EIA 公用事业级与 Ember 全行业口径。
Copy card|复制证据卡
Curtailment|弃电
Data execution mode|数据运行模式
Data source|数据源
Delivered via storage|经储能交付
Demand [TWh] = Load [MW] × Hours ÷ 1,000,000|需求 [TWh] = 负荷 [MW] × 小时数 ÷ 1,000,000
Deterministic result|确定性结果
Differences are unavailable where either source value is missing. All quantities are from the same Ember edition and retain its units.|任一源值缺失时差值不可用；所有量值来自同一 Ember 版本并保留原单位。
Direct clean|清洁能源直接供给
Do the year, unit, metric, number and statistical scope align with a verified record?|年份、单位、指标、数值和统计口径是否与已核验记录一致？
Download .md|下载 Markdown
Download CSV|下载 CSV
Download CSV ↗|下载 CSV ↗
Download JSON|下载 JSON
Download JSON ↗|下载 JSON ↗
Download Markdown|下载 Markdown
Download Markdown ↗|下载 Markdown ↗
Download the selected observations and derived comparison with source provenance. CSV includes the hashes and retrieval dates.|下载选定观测值、派生差值和来源证据。CSV 包含哈希值和获取日期。
Downstream use|下游使用
EIA Electric Power Annual Table 4.5. These are survey-reported plans, not construction commitments, measured build-outs or interconnection queue duration. Plans can change.|EIA 电力年度报告表 4.5。调查计划不等于建设承诺、实测装机或并网队列时长，且可能变更。
EIA survey-reported plans|EIA 调查计划
Economics & emissions|经济性与排放
Edition metadata|版本元数据
Ember all-sector|Ember 全行业
Ember all-sector annual solar and wind generation in TWh|Ember 全行业年度风光发电量（TWh）
Ember edition unavailable:|Ember 版本不可用：
Ember, Yearly Electricity Data · selected and normalized by ICERX ·|Ember 年度电力数据 · ICERX 选取与规范化 ·
Emissions intensity|排放强度
Energy is conserved across assumptions|假设满足能量守恒
Enter one claim|输入一条声明
Enter one explicit statement with year, region, metric, value, unit and scope…|输入包含年份、地区、指标、数值、单位和口径的声明…
Evidence & export|证据与导出
Evidence trail|证据链
Evidence-backed claim auditor|实证声明核查台
Evidence-first|证据优先
Example · scope missing|示例 · 口径缺失
Example · unit error|示例 · 单位错误
Example · verified|示例 · 证据支持
Expected physical unit:|预期物理单位：
Explore published annual observations across 23 areas in Ember's all-sector edition.|探索 Ember 全行业版本中 23 个地区的年度观测数据。
Export your analysis|导出分析
Focus year|关注年份
France · Ember|法国 · Ember
From year|起始年份
Generation|发电量
Generation change|发电量变化
Generation differential|发电量差值
Germany · Ember|德国 · Ember
Global Ember|全球 Ember
Global comparison lab|全球对比实验室
Global electricity pulse|全球电力脉冲
Gross clean generation|清洁能源总发电量
Gross clean generation split|清洁能源总发电构成
ICERX Renewable Value Chain OS · Independent research workbench|ICERX 新能源价值链 · 独立研究工作台
Including assumed losses|含假设损耗
India · Ember|印度 · Ember
Indonesia · Ember|印度尼西亚 · Ember
Installed capacity & annual generation|装机容量与年发电量
Iran · Ember|伊朗 · Ember
Italy · Ember|意大利 · Ember
Japan · Ember|日本 · Ember
L1 · MODELED|L1 · 模型
L1 · modeled costs|L1 · 成本建模
L2 · PLANNED|L2 · 计划
L2 · planned, not actual|L2 · 计划而非实际
L3 · PARTIAL|L3 · 部分覆盖
L4 · OBSERVED|L4 · 观测
L5 · SCENARIO|L5 · 情景
LCOE range|平准化度电成本区间
Live/cache|实时 / 缓存
Loading bundled Ember edition…|正在加载内置 Ember 数据…
Loading separate reference layers…|正在加载独立参考层…
Match the observations|匹配观测值
Matched metrics|匹配指标
Matched observations|匹配观测
Metric|指标
Metric by metric|逐项指标
Mexico · Ember|墨西哥 · Ember
Model annual renewable energy and storage assumptions for a continuous data-center load.|模拟持续数据中心负荷对应的年度新能源与储能假设。
Model year|模型年份
Modeled estimates · not observed prices|模型估算 · 非实测价格
Net summer capacity|夏季净容量
No defaults: enter low/high pairs for installed cost, finance pair and both emission intensities only if applicable. These are user assumptions, not market data.|无默认成本：按需输入低高安装成本、财务参数及两项排放强度。这些是用户假设，并非市场数据。
Normalized claim|换算后声明值
Not stated|未声明
Numeric tolerance|数值容差
Numeric tolerance: max(0.05 canonical units, 0.5% of reference). It is an engineering matching threshold, not statistical uncertainty.|数值容差：标准单位 0.05 与参考值 0.5% 取较大者。这是工程匹配阈值，并非统计不确定性。
Observation year|观测年份
Observations / assumptions / provenance|观测 / 假设 / 溯源
Observed / Global scope|观测 / 全球口径
Observed / Same-source comparison|观测 / 同源对比
Observed annual electricity generation partition, wind, solar and all other generation|年度风电、光伏及其他发电量构成
Observed data ≠ assumed scenarios|观测数据 ≠ 假设情景
Observed energy partition, not a power-flow or capacity-conversion model. “Other” is the residual of total net generation.|观测能量构成，并非潮流或装机换算模型。“其他”为净发电总量的剩余部分。
Observed generation|观测发电量
Observed history|历史观测
Official source ↗|官方来源 ↗
Offline|离线模式
Offline cache|离线缓存
Only bounded, explicit statements can be checked. Unsupported or ambiguous claims remain unverifiable; no model inference is implied.|仅核查明确且有界的声明；证据不足或含义不明的声明仍不可核验。
Open the attributed 23-area Ember reference|打开附来源的 23 地区 Ember 数据
Optional|可选
Optional costs & emissions assumptions|可选成本与排放假设
Outputs require explicit operator assumptions. No observed or generic fallback values are assigned. LCOE excludes omitted costs; avoided CO₂ depends on both user-supplied intensity assumptions.|结果需要明确的操作参数，不采用臆测默认值。度电成本不含省略成本；避免的碳排放取决于用户输入的两项强度。
Parameters changed. Run the scenario to update the connected result.|参数已变化，运行情景以更新连接结果。
Percentage points|百分点
Poland · Ember|波兰 · Ember
Provenance audit card|溯源核查证据卡
Published across all sources|全电源公布值
Published all-sector generation|全行业公布发电量
Published capacity · not net summer|公布装机容量 · 非夏季净容量
Published demand if available|公布需求（如可用）
Published source share|公布占比
Published · separate from scenarios|公布值 · 区别于假设情景
RENEWABLE / OS|新能源 / OS
RESEARCH TERMINAL · V4.0|研究终端 · V4.0
Reading connected Ember reference…|正在读取连接的 Ember 数据…
Reading connected comparison…|正在读取连接对比…
Reading same-edition API comparison…|正在读取同版本 API 对比…
Reading the configured API…|正在读取已配置 API…
Ready for an evidence check|准备核查证据
Reference dataset|参考数据集
Reference edition|参考版本
Reference sources|参考来源
Reference window|参考时间范围
Region|地区
Renewable share|风光发电占比
Renewable value-chain pulse|新能源价值链脉冲
Research layers|研究分层
Research views|研究视图
Research workbench|研究工作台
Reset assumptions|重置参数
Retain source hashes|保留来源哈希
Retrieved UTC:|获取时间（UTC）：
Russia · Ember|俄罗斯 · Ember
Same-scope percentage points|同口径百分点
Same-source bounds|同源范围
Same-source comparison|同源对比
Saudi Arabia · Ember|沙特阿拉伯 · Ember
Scenario|情景
Scenario year|情景年份
Separate GW and TWh axes|独立 GW 与 TWh 坐标轴
Separate load scenario|独立负荷情景
Share change|占比变化
Share differential|占比差值
Share of total net generation|占净发电总量比例
Solar|光伏
Source|数据源
Source attribution|来源署名
Source fingerprints|来源指纹
South Korea · Ember|韩国 · Ember
Spain · Ember|西班牙 · Ember
Stacked utility-scale solar and wind net summer capacity in gigawatts and annual wind plus solar generation in terawatt-hours|公用事业级风光净夏季容量（GW）与年度风光发电量（TWh）
Statistical scope|统计口径
Storage loss|储能损耗
Structured|结构化
Survey-reported wind + solar additions|调查报告风光新增装机
Taiwan · Ember|台湾 · Ember
Technology CAPEX in model source units. BESS here is per kW, not per kWh; no automatic substitution into the separate scenario.|模型技术 CAPEX 使用来源单位；此处储能按 kW 而非 kWh 计，不自动代入独立情景。
Text (bounded)|文本（限定）
The build-out|建设进展
This view compares the same EIA utility-scale scope. For cross-country comparisons, select the separate Global Ember edition in offline mode.|本视图采用同一 EIA 公用事业级口径。跨国对比请选择全球 Ember。
To year|结束年份
Total generation|总发电量
Trace the build-out of U.S. wind and solar from capacity to annual generation.|追踪美国风光装机到年度发电量的建设进展。
Two years. One consistent scope. Power and energy remain distinct.|两个年份、同一统计口径；功率与电量严格区分。
Türkiye · Ember|土耳其 · Ember
U.S. EIA|美国 EIA
United Kingdom · Ember|英国 · Ember
United States|美国
United States · EIA|美国 · EIA
Upstream cost|上游成本
Utility-scale|公用事业级
Value-chain coverage|价值链覆盖范围
Verified EIA net summer GW; storage unavailable|已核验 EIA 夏季净容量（GW）；储能数据不可用
Verified annual TWh|已核验年度发电量（TWh）
Verified reference ·|核验参考 ·
Verified source edition|核验来源版本
Vietnam · Ember|越南 · Ember
View provenance|查看溯源
WORKSPACE|工作区
Wind|风电
Other generation|其他发电量
Wind + solar capacity|风光装机
Wind + solar generation|风光发电量
Wind + solar net generation|风光净发电量
Wind + solar only|仅风光
Wind + solar share|风光占比
Wind + solar · %|风光 · %
Wind and utility-scale solar only in the EIA historical chart. Rooftop and other small-scale solar are not included. Modeled costs and survey plans below have separate source editions and are not realized installations or observed project costs.|EIA 历史图仅包括风电与公用事业级光伏，排除屋顶等小规模光伏。成本模型与调查计划具有独立来源版本，不是实际装机或项目观测成本。
Wind plus solar percentage of total annual net utility-scale generation|风光占年度公用事业级净发电总量比例
World · Ember|全球 · Ember
Year|年份
hours · Gregorian calendar|小时 · 公历
· All-sector Ember|· Ember 全行业
△ Scenario simulation — not observed history|△ 情景模拟 · 非历史观测
Audit claim|核查声明
Checking evidence…|正在核查证据…
Verified|证据支持
VERIFIED|证据支持
CONTRADICTED|与参考矛盾
MISLEADING UNIT|量纲错误
PARTIALLY TRUE|部分匹配
UNVERIFIABLE|无法核验
Not estimated|未估算
Continuous IT / campus load|持续 IT / 园区负荷
Annual clean-energy target|年度清洁能源目标
Solar share of gross generation|光伏占总发电比例
Solar capacity factor|光伏容量因子
Wind capacity factor|风电容量因子
Battery duration|电池时长
Target energy served through storage|经由储能供给的目标比例
Storage round-trip efficiency|储能往返效率
Assumed gross curtailment|假设弃电比例
Aggregate comparable 2020–2025 references|汇总同口径 2020–2025 数据
Chart inputs|图表实际输入
Claim extraction|声明提取方式
Complete the paired assumptions to update the calculator.|补全成对的假设参数以更新计算。
Connected API · explicit execution|已连接 API · 明确执行
Deterministic|确定性
Download evidence JSON|下载证据 JSON
Download summary with coverage|下载含覆盖率的汇总
EIA · MER|EIA · 月度能源综述
Ember · all sectors|Ember · 全行业
EIA · utility-scale|EIA · 公用事业级
Evidence and workflow|证据与流程
Evidence research|证据研究
Load|负荷
Model mode uses the operator-configured provider only when explicitly selected.|仅在明确选择后才使用操作者配置的模型服务。
Model-assisted (BYOK)|模型辅助（自行配置）
Model-assisted narrative · numeric citations checked|模型辅助综述 · 数值引用经校验
Next solve inputs|下一次求解输入
Offline browser approximation · Decimal annual core, display and economic rounding|离线浏览器近似 · 十进制年度核心及展示与经济参数舍入
RESEARCH TERMINAL · V4.1|研究终端 · V4.1
Reported-year DuckDB summary|DuckDB 已报告年份汇总
Research mode|研究模式
Research query|研究问题
Research question|研究问题
Research questions are resolved against bounded reference evidence; offline mode uses fixed, labelled demonstrations.|研究问题基于有界参考证据；离线模式提供明确标注的固定示例。
Run frozen example|运行冻结示例
Run research|运行研究
Run the connected scenario to receive a verified backend response.|运行连接情景以获得经校验的后端响应。
Show evidence|定位证据
Source-grounded research desk|来源可追溯研究工作台
Storage|储能
TWh total net generation|TWh 净发电总量
Wait for the annual scenario to finish before dispatch.|请等待年度情景计算完成，再运行调度。
Previous connected inputs; rerun to update|先前连接输入；重新计算可更新
Configured solver unavailable|配置的求解器不可用
Optional analytics integration unavailable|可选分析集成不可用
Research request failed; no alternate answer substituted.|研究请求失败；未用替代答案冒充结果。
Invalid research result contract|研究结果契约无效
Use the local API explicitly|明确使用本地 API
Connected API is available in self-hosted /workbench/ only|连接 API 仅在本地托管 /workbench/ 时可用
Incomplete or inconsistent assumptions: fill ordered cost pairs, paired emissions intensities and paired finance inputs.|假设不完整或不一致：请填写按大小排列的成对成本、排放强度和融资参数。
Enter a numeric claim.|请输入数值声明。
Invalid audit result contract|核查结果契约无效
Compare China, US, and Germany solar generation 2020-2025|比较中国、美国和德国 2020–2025 年光伏发电量
Model a hypothetical 500 MW AI data center wind, solar and storage scenario|模拟假设 500 MW 数据中心风光储情景
Global 2025 wind and solar generation share and emissions intensity|全球 2025 年风光发电占比及排放强度
Frozen preset: solar electricity generation in CN, US, DE during 2020–2025. Same Ember all-sector edition.|冻结预设：中国、美国、德国 2020–2025 年光伏发电量，采用同一 Ember 全行业版本。
Frozen scenario: 500 MW continuous load, default annual assumptions. Hypothetical browser calculation, not an observation.|冻结情景：500 MW 连续负荷，年度默认假设。浏览器假设计算，非观测记录。
Frozen preset: Global 2025 wind/solar generation shares and reported electricity emissions intensity. Ember all-sector edition.|冻结预设：全球 2025 年风光发电占比和已报告电力排放强度，采用 Ember 全行业版本。
ID|证据编号
Region|地区
Metric|指标
Value|数值
Unit|单位
SHA-256|SHA-256
Scope|统计口径
preset|预设
evidence|证据
complete|完成
no_evidence|缺少证据
planner|规划
analyst|分析
modeler|建模
auditor|核查
verified|已核查
not_requested|未请求
CN|中国
US|美国
DE|德国
GLOBAL|全球
hypothetical|假设
all-sectors|全行业
ASSUMPTION / NOT OBSERVED|假设 / 非观测
solar.generation_twh|光伏发电量
wind.generation_twh|风电发电量
solar.generation_share_pct|光伏发电占比
wind.generation_share_pct|风电发电占比
wind_and_solar_generation_share_pct|风光发电占比
emissions_intensity_gco2e_per_kwh|电力排放强度
demand_twh|年度用电量
clean_target_twh|清洁能源目标
solar_capacity_gw|光伏配置
wind_capacity_gw|风电配置
bess_power_gw|储能功率
bess_energy_gwh|储能电量
solar_cf_pct|光伏容量因子
wind_cf_pct|风电容量因子
Advanced scenario engines|进阶情景引擎
Hypothetical inputs · not observations|假设输入 · 非观测值
Sensitivity interval|敏感性区间
24h synthetic dispatch|24 小时抽象调度
Bundled precomputed illustrative fixture; connect an installed API to solve current inputs.|内置已预计算的示例；连接本地 API 后可计算当前输入。
Computing…|计算中…
Run configured engine|运行配置引擎
Capacity factor sensitivity p5 p50 p95|容量因子敏感性 p5 p50 p95
Solar|光伏
Wind|风电
Abstract hourly dispatch|抽象逐时调度
Solar|光伏
Wind|风电
Battery discharge|电池放电
Backup|平衡供给
Battery charge|电池充电
Maximum balance error|最大平衡误差
Parameter swing ranking|参数变化影响排序
Illustrative single bus, not actual electricity network topology or operational reliability. Quantiles are assumption sensitivity, not calibrated forecasts.|抽象单母线示例，不代表实际电网拓扑或运行可靠性。分位数反映参数敏感性，不是校准预测。
`
    .trim()
    .split('\n')
    .map((line) => line.split('|', 2)),
)
export const translate = (locale: Locale, key: string): string =>
  locale === 'zh'
    ? (zh[key] ??
      key
        .replace(/^Audit API returned HTTP (\d+)\. No offline answer substituted\.$/, '核查 API 返回 HTTP $1，未使用离线答案替代。')
        .replace(/^(\d{4}) energy mix$/, '$1 年能源构成')
        .replace(/(.+) · Wind and solar history$/, (_m, n) => translate(locale, n) + ' · 风光发电历史'))
    : key

type LocaleValue = { locale: Locale; t: (key: string) => string; setLocale: (locale: Locale) => void }
const LocaleContext = createContext<LocaleValue | null>(null)
export function LocaleProvider({ children }: { children: ReactNode }) {
  const [locale, setLocale] = useState<Locale>('en')
  useEffect(() => {
    document.documentElement.lang = locale === 'zh' ? 'zh-CN' : 'en'
  }, [locale])
  const value = useMemo(() => ({ locale, setLocale, t: (key: string) => translate(locale, key) }), [locale])
  return createElement(LocaleContext.Provider, { value }, children)
}
export function useLocale(): LocaleValue {
  const value = useContext(LocaleContext)
  if (!value) throw new Error('LocaleProvider is missing')
  return value
}
