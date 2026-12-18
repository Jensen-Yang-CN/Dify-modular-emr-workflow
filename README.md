<div align="center">

<img src="docs/assets/hero_banner.png" alt="Dify Modular EMR Workflow" width="100%" />

<br />

[![Dify DSL](https://img.shields.io/badge/Dify_DSL-0.5.0-2563EB?style=for-the-badge&logo=openapiinitiative&logoColor=white)](workflows/病历模板生成（衍生测试版）.yml)
[![LLM Engine](https://img.shields.io/badge/vLLM-Qwen3.8--27B-0EA5E9?style=for-the-badge)](workflows/病历模板生成（衍生测试版）.yml)
[![Modules](https://img.shields.io/badge/Modules-9_General_%2B_10_Specialty-10B981?style=for-the-badge)](#三19-模块通用与专科表单体系)
[![Schema Nodes](https://img.shields.io/badge/Schema_Nodes-726_Verified-8B5CF6?style=for-the-badge)](#三19-模块通用与专科表单体系)
[![Spec](https://img.shields.io/badge/Standard-湖北病历规范_2025-F43F5E?style=for-the-badge)](specs/病历动态模板配置规范_v0.6.md)

**将《湖北省医疗机构病历书写规范（2025版）》重整为“问卷星式”跨科室复用 JSON Schema，结合 Dify 并行迭代引擎与四重防幻觉约束，从原始医患对话与病历文本中精准抽取结构化电子病历。**

[架构总览](#-一系统架构与核心设计) · [模块清单](#-三19-模块通用与专科表单体系) · [防幻觉治理](#-四六类表单语义与四重防幻觉治理) · [实测遥测](#-五阶段实测遥测与工程排障记录) · [快速部署](#-六快速部署与本地校验)

</div>

---

## 🎯 项目背景与痛点破局

传统基于大模型的病历生成工作流在真实临床落地中通常面临三大工程瓶颈：

| 痛点维度 | 早期方案局限 (`v0.1` / `v0.3`) | 本项目方案 (`v0.6 → 衍生测试版`) | 量化改进结果 |
| :--- | :--- | :--- | :--- |
| **平台字符串限制** | `v0.3` 全量单体模板达 **93,103 字符**，打包调试曾达 **95,863 字符**，触发 Dify 代码节点 **80,000 字符**上限报错 | 拆分为 **9 个全院通用 + 10 个独立专科** 模块 JSON，按勾选动态注入单路 LLM | 最大单模块（体格检查）压至 **52,759 字符（↓43.3%）**，零超限 |
| **跨科室复用性** | 按科室硬编码整份入院记录（如产科/儿科/新生儿/精神科混写），体格与个人史互相污染 | “通用底座 + 专科插件 + 个人史互斥切换”架构：独立拆出 **7 科专科检查** + **3 类人群个人史**，并在婚育史兼容戒毒扩展 | **19 个模块**零冗余组合，支持 8 种科室快捷预设 |
| **模型幻觉与误填** | `T=0.7` 单次抽取易根据厂名瞎猜职业、把常住地当户籍、把“不清楚”误写成“无” | `T=0.1` 关思考 + `json_object` 强约束 + 模块级 `prompt_hint` + 递归空值裁剪 | 未提及/不清楚项 **100% 省略**，稀疏病例耗时降至 **4.19s（↓57.8%）** |

---

## 🏗 一、系统架构与核心设计

<div align="center">
  <img src="docs/assets/architecture_overview.png" alt="8-Node Parallel Modular EMR Pipeline" width="100%" />
</div>

### 工作流实时执行链路（Mermaid 拓扑）

```mermaid
flowchart LR
    A["开始节点 (21变量)<br/>4路临床文本 + preset + 16开关"] --> B["获取当前时间<br/>Asia/Shanghai"]
    B --> C["Python: 筛选与拆分模板<br/>按勾选组装 templates_list (225.3ms)"]
    C --> D{"并行模块提取<br/>is_parallel=true, parallel_nums=5"}
    D --> E["vLLM: Qwen3.8-27B<br/>T=0.1 · 关思考 · json_object"]
    E --> F["Python: 合并与过滤输出<br/>容错解析 + prune_empty (54.0ms)"]
    F --> G["结束输出<br/>标准化病历 JSON"]
```

### Dify 画布全景实景

<div align="center">
  <img src="docs/assets/screenshots/workflow_topology.jpg" alt="Dify 8-Node Workflow Topology" width="100%" />
  <br />
  <sub>图：<code>病历模板生成（衍生测试版）.yml</code> 在 Dify 0.5.0 中的 8 节点完整编排视图（左：21 变量入口；中：筛选拆分 + 最大并行度 5 迭代核；右：确定性裁剪汇总）</sub>
</div>

---

## ⚡ 二、多源输入与并发编排细节

工作流入口面向真实临床采集场景设计，不要求上游对语音转写文本做任何预清洗：

- **4 路平行原始临床输入**：`doctor_patient_dialogue`（医患对话）、`past_medical_history`（既往病历）、`examination_reports`（检查检验报告）、`past_surgical_history`（既往手术史）。
- **2 种模板选配方式（开始节点保持 21 变量不变）**：
  - `template_preset` 8 种快捷预设：含`问诊常用`、`全部9个基础通用模板`、`儿科与儿外科入院通用`、`新生儿科入院通用`、`精神科入院通用`、`戒毒科入院通用`、`全部模板（含全部专科检查）`；
  - `personal_history_type` 个人史互斥单选下拉：`不启用` / `通用成人` / `儿科与儿外科` / `新生儿` / `精神科`，从交互上避免成人与新生儿个人史同时误开，并隔离精神科“不详”选项规则冲突；
  - 其余通用及专科检查独立启用开关，实现跨科室精细点选。
- **并发与容错机制**：`并行模块提取` 采用 Dify Iteration 并行模式，设置 `parallel_nums = 5` 与 `error_handle_mode = continue-on-error`，将长上下文单次巨型推理拆解为并发微任务，单批最多同时并发 5 个模块，兼顾 vLLM 吞吐与单路故障隔离。

<div align="center">
  <table>
    <tr>
      <td align="center" width="50%">
        <img src="docs/assets/screenshots/multi_source_input.png" alt="Multi-Source Clinical Input UI" height="360" />
        <br /><sub>四路原始文本输入表单界面</sub>
      </td>
      <td align="center" width="50%">
        <img src="docs/assets/screenshots/parallel_iteration_config.png" alt="Parallel Iteration Settings" height="360" />
        <br /><sub>并行迭代节点配置（<code>parallel_nums=5</code> + <code>忽略错误并继续</code>）</sub>
      </td>
    </tr>
  </table>
</div>

---

## 🧩 三、19 模块通用与专科表单体系

<div align="center">
  <img src="docs/assets/module_size_benchmark.png" alt="Template Size Benchmark vs 80K Limit" width="100%" />
</div>

全套模板合计 **726 个结构化节点 / 156,478 压缩字符**，已通过 [`scripts/validate_repo.py`](scripts/validate_repo.py) 校验与 Dify YML 一致性及互斥路由验证：

<details>
<summary><b>📋 点击展开：19 个模块详细清单、压缩字符数与节点数统计（9 通用 + 10 专科）</b></summary>

| 分类 | 模块文件 | 模板名称 (`template_name`) | 压缩字符数 | Schema 节点数 | 状态 |
| :---: | :--- | :--- | :---: | :---: | :---: |
| 通用 | [`基本信息与主诉现病史.json`](templates/general/基本信息与主诉现病史.json) | 通用患者基本信息与主诉现病史模板 | 5,272 | 25 | ✅ < 80K |
| 通用 | [`既往史.json`](templates/general/既往史.json) | 通用既往史模板 | 18,869 | 70 | ✅ < 80K |
| 通用 | [`个人史.json`](templates/general/个人史.json) | 通用个人史模板 | 4,563 | 16 | ✅ 成人通用 |
| 通用 | [`婚育史.json`](templates/general/婚育史.json) | 通用婚育史模板（含戒毒配偶/性伙伴扩展） | 4,416 | 18 | ✅ < 80K |
| 通用 | [`月经史.json`](templates/general/月经史.json) | 通用月经史模板 | 2,327 | 9 | ✅ < 80K |
| 通用 | [`家族史.json`](templates/general/家族史.json) | 通用家族史模板 | 1,796 | 7 | ✅ < 80K |
| 通用 | [`体格检查.json`](templates/general/体格检查.json) | 通用体格检查模板 | 52,759 | 268 | ✅ < 80K |
| 通用 | [`专科情况.json`](templates/general/专科情况.json) | 通用专科情况模板 | 542 | 1 | ✅ < 80K |
| 通用 | [`辅助检查与初步诊断.json`](templates/general/辅助检查与初步诊断.json) | 通用辅助检查与初步诊断模板 | 906 | 2 | ✅ < 80K |
| 专科个人史 | [`个人史_儿科与儿外科.json`](templates/specialty/个人史_儿科与儿外科.json) | 个人史_儿科与儿外科模板 | 6,804 | 30 | ✅ 互斥单选 |
| 专科个人史 | [`个人史_新生儿.json`](templates/specialty/个人史_新生儿.json) | 个人史_新生儿模板 | 8,614 | 40 | ✅ 互斥单选 |
| 专科个人史 | [`个人史_精神科.json`](templates/specialty/个人史_精神科.json) | 个人史_精神科模板 | 9,352 | 40 | ✅ 互斥单选 |
| 专科检查 | [`专科检查_产科.json`](templates/specialty/专科检查_产科.json) | 专科检查_产科模板 | 2,680 | 11 | ✅ 独立插件 |
| 专科检查 | [`专科检查_新生儿.json`](templates/specialty/专科检查_新生儿.json) | 专科检查_新生儿模板 | 6,162 | 33 | ✅ 独立插件 |
| 专科检查 | [`专科检查_泌尿外科.json`](templates/specialty/专科检查_泌尿外科.json) | 专科检查_泌尿外科模板 | 7,355 | 37 | ✅ 独立插件 |
| 专科检查 | [`专科检查_神经与康复.json`](templates/specialty/专科检查_神经与康复.json) | 专科检查_神经与康复模板 | 6,287 | 32 | ✅ 独立插件 |
| 专科检查 | [`专科检查_耳鼻咽喉科.json`](templates/specialty/专科检查_耳鼻咽喉科.json) | 专科检查_耳鼻咽喉科模板 | 6,393 | 33 | ✅ 独立插件 |
| 专科检查 | [`专科检查_创伤外科.json`](templates/specialty/专科检查_创伤外科.json) | 专科检查_创伤外科模板 | 8,478 | 41 | ✅ 独立插件 |
| 专科检查 | [`专科检查_戒毒.json`](templates/specialty/专科检查_戒毒.json) | 专科检查_戒毒模板 | 2,903 | 13 | ✅ 独立插件 |

</details>

---

## 🛡 四、六类表单语义与四重防幻觉治理

完整规范详见 [`specs/病历动态模板配置规范_v0.6.md`](specs/病历动态模板配置规范_v0.6.md) 与 [`prompts/通用病历生成提示词_v0.6.md`](prompts/通用病历生成提示词_v0.6.md)。

### 1. 六类标准化“问卷星式”题型语义

| `field_type` | 语义定位 | 输出结构示例 | 关键约束 |
| :--- | :--- | :--- | :--- |
| `text` | 自由文本 / 叙述段 | `"患者<mark>3年</mark>前出现..."` | 未提及直接省略；禁止输出空串 |
| `single_select` | 单选题 | `{"selected": "男"}` | 必须命中 `options` 预设值 |
| `multi_select` | 多选题（独立/分支内） | `["尿频", "尿急", "其他"]` | 仅当包含 `"其他"` 时才允许附带 `other_description` |
| `quantity` | 数值 / 日期 / 时长 | `{"value": "<mark>5</mark>", "unit": "个月"}` | 优先使用 `default_unit`，若为时长而非日期则如实改写 `unit` |
| `select_with_fields` | 选择 + 条件联动子字段 | `{"selected": "有", "allergic_drug_name": "青霉素", "clinical_manifestation": "未提及"}` | 按 `required_when_triggered` 决定缺失输出 `"未提及"` 或省略 |
| `group` | 逻辑嵌套分组 | `{"respiratory_symptoms": {...}}` | 递归裁剪；若所有子字段均未提及则整组省略 |

### 2. 测试中定位并已修复的四类“乱猜 / 答非所问”问题

```mermaid
flowchart TB
    P1["问题1: 跨字段常识推断<br/>如 '武汉钢铁厂' → 猜职业 '工人'<br/>'陪同女儿' → 猜 '紧急联系人'"] --> S1["治理: 增加模块级 prompt_hint<br/>严格禁止无原文依据的外推"]
    P2["问题2: 答非所问强行填 '无'<br/>患者说 '没体检过 / 不清楚' 被强归为 '无'"] --> S2["治理: 若选项无 '不详' 则整字段省略<br/>严禁模糊回答归入 '无' 或 '正常'"]
    P3["问题3: 分支内 multi_select 嵌套漂移<br/>以及可选扩展子项错填 '未提及'"] --> S3["治理: 联动分支内拉平为扁平数组<br/>并引入 required_when_triggered=false"]
    P4["问题4: 代码节点 80,000 字符上限报错<br/>与创伤/戒毒/儿科/精神科规则冲突"] --> S4["治理: 拆分 19 独立模块 JSON (≤52.8K)<br/>个人史按人群互斥下拉，解耦专科边界"]
```

<details>
<summary><b>📄 点击查看：标准病例结构化提取 JSON 输出示例（含 &lt;mark&gt; 高亮与单位自适配）</b></summary>

```json
{
  "selected_templates": [
    "通用患者基本信息与主诉现病史模板",
    "通用既往史模板",
    "通用个人史模板"
  ],
  "extracted_records": [
    {
      "template_id": "past_medical_history_general",
      "template_name": "通用既往史模板",
      "module_key": "past_medical_history",
      "data": {
        "system_review": {
          "respiratory_symptoms": {
            "selected": "有",
            "symptoms": ["慢性咳嗽", "咳痰"],
            "detail": "反复咳嗽咳痰<mark>3年</mark>，最近<mark>5天</mark>加重伴喘"
          },
          "digestive_symptoms": { "selected": "无" }
        },
        "drug_allergy_history": {
          "selected": "有",
          "allergic_drug_name": "青霉素",
          "clinical_manifestation": "未提及"
        }
      }
    },
    {
      "template_id": "personal_history_general",
      "template_name": "通用个人史模板",
      "module_key": "personal_history",
      "data": {
        "smoking_cessation": {
          "selected": "是",
          "time": { "value": "<mark>5</mark>", "unit": "个月" }
        },
        "drug_exposure_history": {
          "selected": "有",
          "drug_name": "冰毒",
          "time": { "value": "<mark>2024年6月</mark>", "unit": "年/月" }
        }
      }
    }
  ]
}
```

</details>

---

## 📊 五、阶段实测遥测与工程排障记录

> **状态说明**：以下实测数据来自 `v0.6`（3 模块并发测试：`基本信息 + 既往史 + 个人史`）的真实 Dify 运行日志；最新 `病历模板生成（衍生测试版）.yml` 已完成 `vLLM` 接入、7 科专科彻底拆分与创伤外科 41 节点补全，全量 16 模块并发压测将在后续迭代补充。

<div align="center">
  <img src="docs/assets/latency_and_trace.png" alt="Observed Dify Execution Telemetry" width="100%" />
</div>

### 实测详情与超限排障截图归档

<div align="center">
  <table>
    <tr>
      <td align="center" width="33%">
        <img src="docs/assets/screenshots/test_run_standard.jpg" alt="Case 1 Standard" height="360" />
        <br /><sub>标准复杂病例：<code>9.914s · 18,854 Tokens</code></sub>
      </td>
      <td align="center" width="33%">
        <img src="docs/assets/screenshots/test_run_sparse.jpg" alt="Case 3 Sparse" height="360" />
        <br /><sub>稀疏/不清楚病例：<code>4.186s · 18,206 Tokens</code></sub>
      </td>
      <td align="center" width="33%">
        <img src="docs/assets/screenshots/test_run_trace.png" alt="6-Step Node Trace" height="220" />
        <br /><sub>6 步追踪：前后脚本总耗时仅 <code>~279ms</code></sub>
        <br /><br />
        <img src="docs/assets/screenshots/code_limit_debug.png" alt="Code String Limit Debug" width="240" />
        <br /><sub>排查定界：单串 <code>95,863</code> 超 Dify 8 万上限</sub>
      </td>
    </tr>
  </table>
</div>

---

## 🚀 六、快速部署与本地校验

### 1. 一键校验 16 个模板与 Dify 工作流同步状态

```bash
git clone https://github.com/Jensen-Yang-CN/Dify-modular-emr-workflow.git
cd Dify-modular-emr-workflow

pip install pyyaml
python scripts/validate_repo.py
```

### 2. 导入 Dify 运行

1. 打开 Dify 工作室 → **导入 DSL 文件** → 选择 [`workflows/病历模板生成（衍生测试版）.yml`](workflows/病历模板生成（衍生测试版）.yml)（若使用 OpenAI 兼容接口版本，可选 [`通用模块化病历结构化提取工作流_v0.6.yml`](workflows/通用模块化病历结构化提取工作流_v0.6.yml)）。
2. 在插件/模型设置中确认模型供应商 `yangyaofei/vllm`（或切换到您自己的 OpenAI-Compatible 模型节点）并启用 `qwen3.8-27b`（建议保持 `temperature=0.1`、`response_format=json_object`、`enable_thinking=false`）。
3. 点击 **运行 / Test Run**，填入临床原始文本并勾选预设或对应模块开关即可输出标准化病历 JSON。

---

## 📂 仓库目录结构

```text
Dify-modular-emr-workflow/
├── workflows/
│   ├── 病历模板生成（衍生测试版）.yml             # 最新 Dify 0.5.0 + vLLM 工作流（8节点·16模块·并行度5）
│   └── 通用模块化病历结构化提取工作流_v0.6.yml     # OpenAI-Compatible 基线版工作流（Dify 0.3.1）
├── templates/
│   ├── general/                                  # 9 个全院通用基础 JSON 模板
│   └── specialty/                                # 7 个独立专科检查 JSON 插件
├── prompts/
│   ├── 通用病历生成提示词_v0.6.md                 # 单模块结构化提取核心提示词
│   └── 综合归纳与病历小结提示词_v0.6.md            # 多模块聚合与临床小结生成提示词
├── specs/
│   └── 病历动态模板配置规范_v0.6.md               # 题型、单位、高亮与条件联动配置规范
├── scripts/
│   └── validate_repo.py                          # 16 模块 Schema 校验、8万字符限制与 YML 同步检查
└── docs/
    └── assets/                                   # 架构图、基准图与 Dify 实测截图
```

---

## 🗺 后续规划 Roadmap

- [x] 完成湖北 2025 规范 9 基础 + 7 专科检查 + 3 专病个人史解耦（19 模块）与婚育史戒毒扩展
- [x] 修复跨字段常识推理、“不清楚”误归“无”与分支 `multi_select` 漂移问题
- [ ] 使用 `病历模板生成（衍生测试版）.yml` 补齐多模块及专科（含儿科/新生儿/精神科/创伤）`vLLM` 并发压测对比
- [ ] 基于同病例建立新旧工作流在耗时、Token 消耗及字段准确率上的自动化评测集
