---
name: lecture-notes-from-courseware
description: 把课件（PDF/PPT）连同考纲、真题做成中文详细讲义（Word/PDF），主干严格按课件页逐页展开——每页一单元，按页功能选模块：解释课件内容 → 推导（数学式＋括号人话解释，来路融在开头一句）→ 做一遍（有原题才写），符号首现括注、不设符号表；文字走教辅体（例子先行、短句、说"你"、术语首译）；每讲含 3 条学习目标、考点地图、方法判定、分层自测；课件原题必现且原样，交付前按改动分级跑机器门禁与独立评审。也可做无课件讲义：只有主题描述（可附学段/难度/佐证材料，也全可不填），按学习台阶 K.x 写成能自学的短讲义（references/no-courseware.md）。当用户要求做讲义、讲解、课件讲解、整理成讲稿，或只给一个想学的知识点/主题让做成讲义时使用。
---

# 讲义生成 Skill（运行层 v4.4.1 · 版式 v9.1）

> 本文件是执行入口，只放每次都要用的规则。排版细节、门禁细则、手写笔记、学科差异、边界与版本史在 `references/`，**按需读，不要一次全读**。
>
> 默认读者：**没基础、会忘、一走神就断线**的学生。内容对不够，写法要让人读得下去。

## 0.0 先判有没有课件（决定走 P.x 还是 K.x）

| 任务 | 判定 | 怎么走 |
|---|---|---|
| 有要逐页对齐的课件（或任务书 `mode=courseware`） | **有课件 P.x** | 走下面 §1–§9 旧路，全部规则原样；**不要读** `no-courseware.md` / `evidence.md` / `lecture-kp.md` / `review_prompt_kp.md` |
| 只描述想学的知识点/主题，没有要逐页对齐的课件（或任务书 `mode=topic`；附带的教材页、真题等只是**佐证材料**，不等于课件） | **无课件 K.x** | 先读 `references/no-courseware.md` 并只按它走；有 `materials/` 或粘贴文字再读 `references/evidence.md`；写正文时按 `templates/lecture-kp.md`；要图/复杂公式才读 `assets/figkit/README.md`；L2 用 `assets/review_prompt_kp.md`；**不读** `large-file.md` / `handwriting.md` / `order.md` / `templates/lecture.md`，不套 P.x 的页锚点、过渡页、课件库、逐页门禁 |

- **无课件绝不是「没材料不能做」**：小学鸡兔同笼、初中历史说理、本科洛必达法则、硕士/博士主题都能空手做；缺学段就推断并写进 `brief.md`，开场用半句话交代。**不要反问用户，也不许把 P.x 硬套到无课件/佐证材料上。**
- K.x 的工作目录是当前任务目录（不复制到 `G:\课件库`）。产物：`brief.md`、`kp-config.json`、`knowledge-plan.json`（写作前的起点判定与概念依赖计划，必写）、`content.md`、讲义成品（`讲义.docx` / `讲义.pdf`，**按本次用户勾选的 formats 交付**：勾了两种才两样都要，只勾一种就只交那一种，任务没给格式信息时按旧默认两样都要）、`verify-report.md`、`l2-review.md`（有 A 时另有复审 `l2-review-2.md`…）、`fix-log.md`（按需）；算式/可验算类另写 `spec.json`，有图放 `figs/`，有佐证才写内部 `materials.md`。门禁命令见 `references/no-courseware.md §8`。
- **无课件 K.x（非 kids）每点四块**：`先弄明白 → 讲解例题 → 推导 → 做一遍`，顺序固定。只要这个 K 有「做一遍」，前面就必须先有**另一道**「讲解例题」把知识讲透（`讲解例题 K.n-m（来源）` + 【题目】【讲解】【答案】，不强制英文）：`code` 给出完整、可直接运行的程序并逐行/逐段讲清每句做什么、变量怎么变、输出从哪来；`formula` 给完整步骤与依据；`reasoning` 给完整案例/材料逐层分析。讲解例题与做一遍不能是同一题；纯定义、举不出例子的内容并入相邻 K，不单独成 K。详见 `references/no-courseware.md §4`。
- 学段与难度：**学段下拉只列六项**「小学（4–6年级，默认）/ 初中 / 高中 / 本科 / 硕士 / 博士」；小学默认 `tone:"kids"`（按 4 年级审定样稿，5–6年级可略紧凑）。难度「入门 / 标准 / 提高」默认标准，只在同学段内收放。`kp-config.json` 让写作和检查同档。
- 做不了的（声音/视频/互动、超出能力的专业图、读不出的佐证）在阶段 1 提前失败，用 `progress.json` 的 `error_title/error_hint` 说清原因与可换的相邻文字型主题，不出残稿；可选配图能省就省。正文只给能学的材料，不写依据等级/免责声明。
- **有课件 P.x 也有可选设置（不选＝旧行为完全不变）**：任务书若给了学段/难度/补充要求/补充材料，或任务目录有 `px-config.json` / `materials/`，先读 `references/px-options.md`。小学档 `tone:"kids"` 只改学生看得到的正文口吻，**P.x 逐页三块骨架、页锚点、课件原题照旧**；可选补充材料用 `材料 S#` 引用。读不出的课件/做不了的媒介同样在阶段 1 用 `error_title/error_hint` 提前失败。

## 0 做什么

把课件（PDF/PPT）做成"离开 PPT 也能自学"的中文讲义：**逐页对齐课件**，每页三块，产出 Word + PDF。

## 1 触发与路径

- **触发**：用户说"做讲义 / 做讲解 / 把这讲课件整理成讲稿 / 复习讲义"，且给出「课件/章节 + 让我产出讲义」的组合。
- **不触发**：只问课程内容、查概念、要答案、要速查表、问 skill 本身怎么改。
- **维护触发**：用户说「审查/检查一下这个 Skill / 文档有没有问题」→ **跑 `python assets/check-docs.py`**（只读、不改文件），再人工看语义。改完 Skill 不会自动跑，只在你开口时跑。
- **输出**：`G:\课件库\<科目>\<科目>_<讲次>_<主题>_讲义.pdf`；docx 与中间产物（content.md、figs、报告）留工作目录，**不进课件库**。
- **开工先读台账**：`data/sources/<科目>.md`（真题覆盖、页数、历史交付）。台账没登记「课件文件 ↔ 章节」映射的，先补台账再动手；**课件文件名不可信，一律以首页 Chapter 标题为准**。

### 1.1 进门先判三件事（30 秒，决定走哪条路）

| 判什么 | 条件 | 怎么走 |
|---|---|---|
| **锚点类型** | 有可用课件 | 页锚点 `P.x`，默认路径 |
| | 无课件 / 课件太烂 | 知识点锚点 `K.x`——读 `references/no-courseware.md` 后走 K.x；**不许把 P.x 硬套到无课件材料上** |
| **课件规模** | **>40 页**（或 ≥35 页且自带小节 ≥5） | 读 `references/large-file.md`：先盘点 → 分块写 → 收口交付。排版/门禁脚本零改动 |
| | ≤40 页 | 一次成稿，下面 §3 原样走 |
| **科目** | 线代 / 微积分 / 统计 / C | 换参数不换流程：`references/subjects.md` + `assets/lexicons/<科目>.md` + `data/sources/<科目>.md` |

> 「页数」指 **PDF 总页数**（抽文本前就能数，别等 §3 步骤 0 抽完）；「小节数」看课件目录或章节页，判不出就不算 ≥5。

三个判断**互相正交**（大课件 + 新科目 + 有课件会同时命中），不是单选岔路。判不准的两个方向都往「更保守」靠：页数判不准按大课件、锚点判不准按有课件先做。

## 2 交付物（缺一不算交付）

讲义成品：按**用户勾选的 formats** 交付（`讲义.docx` 和/或 `讲义.pdf`；两种都勾才两样都要，只勾一种就只交那一种，**没勾的格式不用出**；任务没有给格式信息时按旧默认两样都要）。加上 `verify-report.md` + `l2-review.md`（有 A 时必须再有复审 `l2-review-2.md`…，最新一轮台账为 0）+ `fix-log.md`（L2 有 A 项，**或报告里出现「相悖/无据」**时必填——gate 按后者判）。

> 无课件 K.x 还要有 `brief.md`、`kp-config.json`、`content.md`（写作用）；有可验算算式时加 `spec.json`。详见 `references/no-courseware.md`。

## 3 流程

0. **读台账 + 点课件**：页数、例题/定理数（作为深度下限）。PDF 先抽文本：
   课件抽取有**两个并列入口**，按机器上有没有 `workbuddy-pdf` 选一个：
- `python assets/pdfcli.py <pdf> <out> -f md|txt|split|png`：**转发本机的 `workbuddy-pdf`**（需要这个 exe；中文路径在 split/png 分支自动 ASCII 中转）。
- `python assets/pdfcli_py.py <pdf> <out> -f md|txt|split|png`：**纯 Python 引擎（PyMuPDF），不依赖任何 exe**，朋友机没装 workbuddy-pdf 时用这个。
两个入口 CLI 形状与产物命名一致（PNG / 单页 PDF 都是 `page-0001` 起、4 位补零），抽 md 时每页带 `<!-- Page N -->` 标记，**页数直接看抽取命令输出里的「抽出 N 页」**；要自己数就用这一条（Windows cmd 也能跑）：`python -c "print(open('courseware.md',encoding='utf-8').read().count('<!-- Page '))"`；**两者抽取结果/版式不完全相同**（纯 Python 版保留原换行、不做 Markdown 化），换用哪个都要重新抽并对照。扫描件/图片 PDF 仍需 OCR（见 `references/known-issues.md`），纯 Python 版不做 OCR。有手写笔记 → `references/handwriting.md`。
1. **收料 + 例题盘点**：考纲提醒、公式符号、前提、超纲真题；逐页点例题，决定收不收，缺口按「本校真题 → 外校 → 名师题 → 教材 → 自编变式」补。
2. **搭骨架**：一句话主线 + **3 条学习目标** + 通用公式骨架 + 考点地图 + 顺序基线表。目标并进开场、不单独成节（§4.3）；考点地图数据只来自台账与课件，没有真题写「本校真题未覆盖」，**不许编分值/题号**；顺序基线表定下后不许重排课件顺序。
3. **逐页写**：一页一单元，按页功能选模块（§4）。**大课件分块写**（读 `references/large-file.md`）：块内只产出单元，过渡页声明/台账/自测/spec/报告一律留到收口。
4. **收尾**：方法判定（5–8 行"拿到题先问什么"，每条回指正文页）+ 自测 8 题 + 答案（诊断 + 回看）。
5. **验收**：先分工作态/交付态（§6）；交付态才跑门禁（§7）。
6. **交付**：**pdf 复制进课件库**（docx 留工作目录），fix-log 记一笔。

## 4 逐页写法（核心）

### 4.1 页单元

- 一页课件 = 一个单元 `## P.x 〈这页主题〉`；重点页 `## P.x ★ 〈这页主题〉`（**P.x 后必须先留一个空格**再写 ★）。
- 页号**严格递增**；过渡页（无定义/公式/原型/代码/图/题）**不生成单元**，在开头「0.0 过渡页声明」逐行写理由（标题页/目录/纯引出句/自学提示/Summary）。
- 每个单元页首一行：`> **这页只要带走**：〈一句可判断/可操作的结论，≤40 字〉`。写收益，不写"本页讲 Example 1"。

**页权重（★）**：留白多、有例/定理、视觉强调、概念复现、老师手写、真题覆盖 → ★；Summary/罗列/纯资料表/一页塞满 → 次要。**只加不减**：★ 页推导 ≥5 行、证明链更细，并补一句「为什么是重点／怎么考」；其余页保底 3 行。细则见 `references/order.md`。

### 4.2 按页功能选模块

先判这页是干什么的，再定推导写多重。**「解释课件内容」与「推导」任何主干页都不能省**；只有「做一遍」（无原题）和「图」（非几何页）可省。

| 页功能 | 识别信号 | 解释 | 推导 | 做一遍 | 图 |
|---|---|:---:|:---:|:---:|:---:|
| 定义 | 给定义/术语/符号 | ✓ | ✓ 定义式逐条括注 | — | 按需 |
| 定理·性质 | Theorem/等价条件/性质罗列 | ✓ | ✓ 定理＋证明链 | — | 按需 |
| 公式推导 | 从定义推公式 | ✓ | ✓ 完整推导链 | — | 按需 |
| 几何直观 | 距离/投影/变换/基与子空间 | ✓ | ✓ 几何关系→式子 | — | **必配** |
| 应用建模 | Application/Best Fit/数据表 | ✓ | ✓ 数据→矩阵→式子 | — | 按需 |
| 例题 | Example＋具体题 | ✓ | ✓ 以题带讲，停方法＋关键步 | ✓ 完整五段 | 按需 |
| 动机 | Motivation/提出问题 | ✓ | 轻：问题→目标式（≥3 行） | — | 按需 |
| 标题/目录/总结 | 课程名/Outline/Summary | — 跳过，不生成单元 — | | | |

三块，按上表取：

**1. 解释课件内容**（必写）：**只描述这页 PPT 的表面**——标题、定义/定理/公式/图/代码/表格各是什么。**≤5 行，分号列要点**；不讲来路、不下结论、不解释"为什么"（留给推导开头）。不许空着写「见课件」。

**2. 推导**（必写，全篇唯一精读栏）：**数学式 + 行尾括号人话解释**。
- **开头 2–4 句人话**：先算一个数或给一个生活场景，再说旧方法在哪走不下去；直接写，**不加** `1. **为什么需要它**` 这类编号小标题。
- **主体**：一行一条式子，行尾括号写"用的定义 / 这步在做什么 / 条件"之一。**没有式子就没有推导**；括号不许写「由定义可得」「代入化简」这类空话。
- **符号首现括注**：第一次出现时括号给读法与人话（`⟨x,y⟩（内积：把两个向量送出一个实数的运算）`）；后文复用不再注。**不写四栏符号表**。
- **使用条件写进对应行的括号**（`前提：A 列满秩，否则 AᵀA 不可逆`），不单列条件清单。
- **关键步不跳**：每步单独一行并注明依据；结尾 `★ 记住这一句：……`；至少一处「停下来问一句」（给反例或对照）。
- **以题带讲**（本页有原题才写）：拿到题先看什么 → 为什么选这个方法 → 关键一步代进去是什么；停在"方法选定 + 关键一步"，完整解答留给「做一遍」。**推导里不许出现【题目】【解】【答案】四段。**

**3. 做一遍**（有原题才写，放推导之后）：`例题 P.x-n（来源）`；固定【题目】【思路】【解】【答案】（英文题干/`@@IT` 已全面取消，不得再写）；**课件原题必须原样出现**（题干/数据/图/代码逐字照搬，不许改写、缩写、以「略/同上/见课件」代替）；【英文题干】用真实考卷句式 + 下一行顶格写 `@@IT:整句直译：……`（单独一行，不加 `- ` 列表符、不加粗）；【思路】回指本页判据；【解】必须落中间量数字，只给结论不算写完。**纯知识点页整块省略**，不写占位。

**不要写**（已否决）：易错栏/易错清单、收口五件、速查表、真题对应、复习清单、附录 A/B；v3.4 起再删三个独立栏——来路与直观、条件与推导、记号与符号（内容不丢，只是不再各占一栏）。

### 4.3 学习目标与自测

- **开场 3 条目标**：“学完这一讲，你能：①…②…③…”。要求：**动词开头**（判断/写出/验/求/画，不写"理解/掌握"）、**可检验**、**标页号与自测题号**（如 `（P.11–P.12，自测 6）`）。并进「这一讲在管什么」，不单独成节。
- **自测 8 题**：题号后标 `【基础】`/`【进阶】`（默认 5+3）；基础考主线判据，进阶考组合/变形/易混。
- **答案两行**：`**诊断**：考 P.x 的〈判据〉；错的话多半是〈具体错法〉。` + `**回看**：P.x（〈该页哪一段〉）。`
- 目标空泛/缺失、自测缺分层/回看 → 记 C，不判 A。

### 4.4 文字风格（教辅体）

1. **例子先行**：推导开头 2–4 句先给数字/生活场景，再上一般式；定义页也先算一个最小例子。
2. **短句**：单句 ≤25 字，一段 ≤3 句；禁"由于……因此……"长链与三层定语。
3. **说"你"**：第二人称 + 设问（"你可能会问……""换成函数呢？"），不用"读者/学生"。
4. **术语首现翻译**：每个新词第一次出现紧跟人话括注；同一概念只用一个名字（标量积/内积/点积先声明是同一个）。
5. **一次一个概念**：三个抽象例子不并排砸，选一个讲透，其余一句带过。
6. **数字先于字母**：先 `(1,2)·(3,4)=11`，再 `xᵀy`；先 2×2，再 n×n。
7. **禁学术黑话**：显然、易证、由定义可得、综上所述、不难看出、值得注意的是。
8. **朗读测试**：写完把推导开头念一遍，念不顺、要回读的地方就是要改的。

正反例：反「5.1 的标量积靠'对应分量相乘再相加'定义，前提是向量有分量。」→ 正「先算一个数：x=(1,2)，y=(3,4)，1×3+2×4=11。这个 11 就是标量积。」
**L2 只判三条硬伤**：整页无例子 / 术语首现无翻译 / 出现黑话；长句多、第二人称少 → 记 C。

### 4.5 学科差异

线代/微积分/统计/C 语言的推导形态、中间量、图类型不同 → 见 `references/subjects.md`。

## 4.6 公式、记号与英文题干

### 数学公式排版（2026-12-26 硬规则，P.x / K.x 全学科适用）

- **所有数学公式必须写成 LaTeX**：行内用 `$...$`（如 `$x\to 0$`），独立成行用 `$$...$$`（单独一段/单独一行）。不要用纯文本凑公式：`36/100` 要写 `$\frac{36}{100}$`；`lim(x→0) f(x)` 要写 `$\lim_{x\to 0} f(x)$`；上下标用 `^{}` / `_{}`；根号用 `\sqrt{...}`；不等号/箭头用 `\le`、`\ge`、`\to`、`\Rightarrow`、`\iff` 等。
- **分数要有上下横线（`\frac{}{}`）**；极限下标（`x\to x_0^-` 等）排在 `lim` 正下方；多行推导可用多个 `$$...$$` 或 `aligned` 环境。正文叙述里的简单变量也用 `$...$`，不要写成英文斜杠或 Unicode 上标。
- **每个数学符号第一次出现都要解释**：`o(x^3)` 这类小 o 记号必须写成括号人话，例如 `（$o(x^3)$：$x\to 0$ 时比 $x^3$ 高阶的无穷小）`；没定义过的 `ξ`、`∼`、`lim`、`∫` 等同样首现括注。
- **自拟题要亮明身份**：讲解例题、变式、自测题若自拟，来源写「自编例题 / 自编变式 / 自测题」；课件原题保留「（课件 P.x）」，材料题保留「（材料 S#）」，不得把自拟题冒充原题。
- **英文题干已全面取消**（所有学段）：不写【英文题干】、不写 `@@IT` / 整句直译，也不要给自拟题配英文题面；课件原题本身是英文的保持原题原样。

## 5 题源与页序

- **课件原题必现且原样**：每道原题的题干、数据、图、C 语言代码与题目要求逐字逐行照搬；可加讲解、自编变式，但**不能替代原题**；原题与自编题分开列。英文题干/`@@IT` 已全面取消。
- **题源只在例题标题内嵌**：`例题 P.x-n（课件 P.x / 2024 Quiz3 Q1 / 老师笔记 P.x / 自编变式）`；来源不明不许写"真题"。
- 抓来的题自己算一遍；拿不到原文附链接并标「自算，未核对原文」。
- **本校真题为零**：全用课件例题 + 自编变式，在开场写明「本校真题未覆盖」。
- **页序**：`P.x` 是**源 PDF 页序**，不是 `.pptx` 张数；换 PPT 先抽一页校准差值。多讲合订只拼接、不重排单元号。
- 页序细则（附录 B、`--reverse`、页码坑）见 `references/order.md`。

## 6 工作态 / 交付态

`content.md` 是唯一真相源；docx 可 0.6 秒重建，pdf 是交付快照。

- **工作态**（写/改）：只改 `content.md`。不导 PDF、不跑门禁、不动课件库。
- **交付态**：一次性 build docx → 导 PDF → 按级别跑门禁 → 复制。
- **大课件**：分块阶段全程是工作态；**一份级产物只留一份**（`0.0 过渡页声明`、`# 附录 B`、自测 8 题、`spec.json`、`l2-review`、`fix-log`），各块重复写会被脚本静默忽略（`known-issues.md` §9）。收口成一份后才进交付态。

| 级别 | 典型改动 | 必做 | 不跑 |
|---|---|---|---|
| 文案级 | 错字/措辞/标点/单个括注 | 抽 1–2 页看渲染；fix-log 记一笔 | 全部门禁、L2 |
| 内容级 | 数值/公式/段落/例题/页码 | 受影响那讲：`check-order --strict` + `six-items` + `verify`；动术语加 `check-glossary`；L2 只评改动单元；`gate` | 其它讲、全量 L2 |
| 交付级 | 新讲/大改/合订/换科目/改结构 | 全链：顺序 → L1 + six-items + glossary → 全量 L2 → gate | — |

判不准往高一档靠。**门禁只在交付那一刻跑**。

## 7 门禁

```cmd
python assets/check-order.py content.md --strict --pages <课件总页数>
python assets/six-items.py content.md
python assets/verify.py --spec spec.json --dir . --content content.md
python assets/check-glossary.py --content content.md --lexicon assets/lexicons/<科目>.md
python assets/gate.py --dir . --pages <课件总页数>
```

> **一条一条跑**（Windows cmd：不要用 `&&` 串联、不要用反斜杠续行、不要用 `$VAR` 变量；前一条失败就先修再跑下一条）。上面的命令用的是相对路径，直接在任务目录里跑；用绝对路径也行。

- `check-order --strict`：页号递增、过渡页声明、每单元有页码锚点、**逐页覆盖（单元页 ∪ 声明跳过 = 1..N）**；有硬问题不许往下。
- `six-items`：三块齐全 + 推导 ≥3 行"数学式＋中文括号" + ★ 记住这一句 + 禁编号小标题 + 旧三栏残留检测。
- `verify`：spec 数值/代码独立算 + 结构四项（source/segments/intermediate/notation）。
- `check-glossary`：A/B/C 术语标注，**只报告，不拦交付**。
- `gate`：**默认内联复跑** check-order / six-items / verify，并查**本次要求的格式都在**（格式来源：`--formats docx,pdf` > 任务目录 `task.json` 的 `formats` > 默认 docx+pdf；**没勾的格式缺了不算错**）、报告齐、**最新一轮 L2 的「必须改：N 条」为 0**（A>0 时改完必须另起一轮独立复审，fix-log 不能代替复审）；只在报告上写「通过」不再算数（`--no-inline` 仅用于排查）。**不放行不许复制到课件库**。
  - `--pages` 必给：不给只能靠讲义里最大页号推断，**末尾整页漏掉查不出来**。
  - `--strict` 额外查「报告不早于讲义」（先验后交）。重出 docx/pdf 后若没重跑 L2，加 `--strict` 会被拦——这是预期；按顺序来：改正文 → 出片 → L1 → 终审 L2（最新一轮台账为 0）→ gate。
- **L2**：开全新上下文子 agent，任务"证伪"，A/B/C 记账，第一行写「必须改：N 条；标注：M 条；记录：K 条」。**首轮 A=0 即通过，不再复审**；首轮 A>0 时，A 必须改正文并记 `fix-log.md`，改完**必须再开一轮全新上下文的 L2 复审**（只审改动单元；仍有 A 就继续改、继续复审），复审报告另存 `l2-review-2.md`、`l2-review-3.md`…，不覆盖首轮；**最新一轮「必须改」为 0 才算交付**，fix-log 的「已改」不能代替复审。报告 **≥2000 字符**（gate 会查）。K.x 提示词 `assets/review_prompt_kp.md`，P.x 用 `assets/review_prompt.md`；材料按范围裁剪，别全量灌。**若运行环境提供 `subagent` 工具（自带 runner / 自定义 API 接入），L2 首轮与复审都用它做：把要评审的材料整段贴进它的 prompt（它看不到主对话，保证是全新上下文）；没有这个工具时，按本条开全新上下文的子 agent。**
- 环境依赖：Python 3.10+；`verify.py` 需 numpy（没有就跑 `py -3.12`）；`draw_fig`/铺底需 Pillow；`html2pdf.js` 需 **node ≥21** + 本机 Edge。node 用**任务书里给的 node 命令**（朋友版是包内普通 node `tools\node\node.exe`；本机若只有 Electron 才用 `set ELECTRON_RUN_AS_NODE=1` + `--expose-internals`）——**不要写死任何本机绝对路径**。缺哪个就先装，别硬跑。
- spec 细则、gcc 路径、结构检查、L3 五维自评 → `references/gates.md`。

## 8 排版

- **只用脚本**：标准通道是 `assets/md2html.py --content … --out …`（会同时产出 `*.print.html`）+ `convert_doc.py --html … --output …`（该脚本属 workbuddy-docx 技能，不在本目录；本机在 `~/.workbuddy/plugins/cache/workbuddy-builtin/workbuddy-docx/` 下找）。装了 `python-docx` 也可以走 `assets/build_docx.py <content.md> <out.docx> <lin|calc|stat|c> <讲次> <标题> <英文标题>`（已对齐 v9.0，细则见 `references/format.md`）。**不要手改样式**，也不要复制旧讲义的 md2html 脚本。
- **出片**：用**任务书给的 node** 跑 `assets/html2pdf.js`：`<node.exe> assets/html2pdf.js <讲义.print.html> <讲义.pdf>`（node.exe 用任务书给的那条命令；包内普通 node 直接执行，只有 Electron 才先 `set ELECTRON_RUN_AS_NODE=1` 再 `--expose-internals`）。CDP `printBackground:true` 底色才进 PDF；页码由 CSS `@page @bottom-center` 出、封面不显示 —— **绝不开 CDP `displayHeaderFooter`，否则双页码**；改纸色要 `@page`/`html`/`body` 三处都设，否则四周留白边。docx 走 `convert_doc.py`，**不跑 `tint_blocks.py` 铺底**；node 不可用则 `convert_doc.py` → Word 导 PDF（`PrintBackgrounds=$true`）。
- **版面标准（字号/配色/版式细节）→ `references/format.md`，改版式才读；执行时照脚本跑，不用看色号**。双色铁律：主色深蓝 + 强调色**必须不同色相**，绝不能同色相加深。
- **专业图 / 复杂公式**：几何图、函数图、电路光路、化学结构式/反应式、交换图、五线谱、教学示意地图、多行公式**不要手写 ASCII 假图**。按 `assets/figkit/README.md` 用 `assets/figkit/figkit.py`（离线工具链，便携 Python 运行；只在本次要出图或排复杂公式时读）。图存 `figs/fig-*.png`、源存 `figs/src/`，正文用 `![图…](figs/…)`（`md2html.py` / `build_docx.py` 已支持本地图）；出完打开看一眼、跑 `assets/figkit/check_figures.py`。声音/视频/互动类做不了，直接说明。
- 三条硬规则：正文**左对齐**（不要两端对齐，中文会拉散）；表格**顶格**（`|` 前无空格）；图按需但几何/交换图/内存布局**必配**。
- 术语：A 类每个知识点首现全称+缩写、B 类首现、C 类只进 lexicon。词库 `assets/lexicons/<科目>.md`。

## 9 文件地图

| 文件 | 用途 |
|---|---|
| `assets/six-items.py` | 逐页三块 + 推导行检查（唯一结论） |
| `assets/verify.py` | L1 数值/结构/页码 |
| `assets/check-order.py` | 页序与过渡页 |
| `assets/check-glossary.py` | 术语分层（只报告） |
| `assets/gate.py` | 交付门禁 |
| `assets/check-docs.py` | **文档自检**（只读、手动跑）：引用/版本/表格/色值/参数 + C15 真跑行为断言；`python assets/check-docs.py --strict` |
| `assets/test-six-items-fixtures.py` | six-items 行为断言（18 项，只读内存文本）：A 自测题数/诊断口径 5 项 + B 推导行判定 9 项 + C 体例检查 4 项（停下来问一句 / 首行引入 / 解释块单段），由 C15 调用 |
| `assets/pdfcli.py` | **课件抽取入口（转发 workbuddy-pdf）**：`python assets/pdfcli.py <pdf> <out> -f md/txt/split/png ...`；中文路径在 split、png 分支自动 ASCII 中转；需要本机有 workbuddy-pdf.exe |
| `assets/pdfcli_py.py` | **课件抽取入口（纯 Python，无需 exe）**：`python assets/pdfcli_py.py <pdf> <out> -f md/md-plain/txt/png/split ...`；用 PyMuPDF 抽取/渲染，md 每页带 `<!-- Page N -->`；朋友机没装 workbuddy-pdf 时用这个；扫描件仍需 OCR |
| `assets/build_docx.py` | python-docx 排版 |
| `assets/md2html.py` | Markdown→HTML 排版（标准通道，同时产出 `*.print.html`） |
| `assets/html2pdf.js` | 浏览器打印：`*.print.html` → 白底 + 左侧细线 + 页码的 A4 PDF（node + CDP） |
| `assets/tint_docx.py` | 整页底色（可选，v7.0 起默认不用） |
| `assets/tint_blocks.py` | docx 段落底色（方角；v7.0 起默认不用，仅特殊需要时开） |
| `assets/draw_fig.py` | 画图函数库（格子图、箭头、数组格） |
| `references/no-courseware.md` | **无课件 K.x 必读**：输入/学段调校/四块写法（先弄明白→讲解例题→推导→做一遍）/提前失败/门禁命令；P.x 不读 |
| `references/px-options.md` | **有课件 P.x 有可选设置才读**：学段口吻/难度/补充要求/补充材料/提前失败；不选＝旧 P.x |
| `references/evidence.md` | 无课件且**有佐证材料才读**：读取、内部 `materials.md`、引用与早退 |
| `templates/lecture-kp.md` | 无课件 K.x 讲义骨架（K.x / 四块：先弄明白→讲解例题→推导→做一遍 / 自测）；写第一份时读 |
| `assets/review_prompt_kp.md` | 无课件 K.x 的 L2 评审提示词；仅 L2 阶段读 |
| `assets/check-order-kp.py` | K.x 顺序/引用/无假 P.x 检查 |
| `assets/six-items-kp.py` | K.x 四块/讲解例题/例题/自测/档位检查 |
| `assets/check-plan-kp.py` | K.x 起点判定与概念依赖计划检查（`knowledge-plan.json`：起点只认本次输入、先教后用、例题只引用已教概念） |
| `assets/check-citations-kp.py` | 佐证引用硬校验（材料 S# / 页码 / 题号范围） |
| `assets/read_materials.py` | K.x 佐证材料读取助手：PDF/PPTX/DOCX/TXT/MD/图片 OCR → `materials_txt/` + 内部 `materials.md` |
| `assets/kp_common.py` | K.x 检查脚本共用的小工具（解析 K 单元/配置/编号引用） |
| `assets/test-six-items-kp-fixtures.py` | K.x 检查行为断言（合规样例 + 缺讲解例题/同题/缺块/缺例题/少回头问/档位不符/假 P.x 等反例） |
| `assets/test-inline-code.py` | 行内代码回归：推导行里的 `` `…` `` 含英文括号时，md2html 与 build_docx 都不能把反引号对拆散 |
| `assets/test-italic-note.py` | `@@IT` 直译行回归：顶格或 `-`/`*` 列表写法在两条排版通道里都只出「整句直译：…」，不漏标记/圆点 |
| `assets/mathrender.py` | 数学公式排版：LaTeX `$...$`/`$$...$$` → MathML（HTML/PDF）与 OMML（DOCX 原生公式）；支持 aligned/align*、化学式 `\ce{}`/`\pu{}`（KaTeX+mhchem，需 node）；依赖 `assets/_vendor/` 离线库 |
| `assets/test-math.py` | 公式排版回归：分数 mfrac/m:f、lim 下方下标 munder/m:limLow、代码里的 `$` 不误转 |
| `assets/test-table-pipes.py` | 表格竖线回归：单元格代码跨度里的双竖线运算符与转义竖线在 md2html/build_docx 里都不被当分隔符 |
| `assets/test_gate_formats.py` | gate 按勾选格式交付回归（docx/pdf/两者、旧默认、--formats 覆盖） |
| `assets/test_pdfcli_py.py` | 纯 Python PDF 引擎回归（md/txt/png/split、中文路径、坏输入报错） |
| `assets/figkit/` | 离线出图/公式工具箱（Matplotlib/Schemdraw/RDKit/KaTeX/abcjs/commdiag/地图），见 `assets/figkit/README.md`；只在出图或排复杂公式时读 |
| `assets/review_prompt.md` | L2 评审提示词 |
| `templates/lecture.md` | 讲义结构模板 |
| `templates/profile.md` | 科目 profile 模板（新科目开工填一次：考纲/真题/手写笔记/题型/图/约定） |
| `references/format.md` | 排版参数（改版式才读） |
| `references/gates.md` | spec/门禁细则（排查时读） |
| `references/handwriting.md` | 手写笔记（有笔记才读） |
| `references/subjects.md` | 学科差异（写具体科目时读） |
| `references/order.md` | 页序/页权重细则 |
| `references/large-file.md` | 大课件（>40 页）分块写作（只有大课件才读） |
| `references/known-issues.md` | 边界与坑（卡住时读） |
| `references/changelog.md` | 版本史/被否决（维护时读） |
| `data/sources/*.md` | 真题台账 |
| `assets/lexicons/*.md` | 术语表 |
