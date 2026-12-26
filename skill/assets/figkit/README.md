# figkit —— 离线科学出图与公式排版工具

给讲义、笔记、题目讲解出高清图。全部离线（除首次 pip 安装依赖、下载随包资源），所有图都是白底 PNG，能直接进 Word/PDF。

## 环境（本机已装好）

解释器：`C:\Users\<user>\LectureNotes\python\python.exe`（Python 3.12）
已装包：`matplotlib 3.9.4`、`schemdraw 0.23`、`rdkit 2026.09.3`（另有原先的 numpy / Pillow / python-docx）。
随包离线资源在 `vendor/`：KaTeX 0.19.1（公式）、abcjs 6.7.3（五线谱）、world-atlas `countries-110m.json`（Natural Earth 教学示意地图）。

查环境：`python figkit.py doctor`

## 最省事的用法

在 DSH 里直接用「scientific-figures」技能（已为本机安装），说人话就行：
- “画 y=x²−2x 的图象，标出顶点和对称轴”
- “画乙醇的结构式；再画乙烯和溴加成的反应式”
- “把这段推导排成公式：……”
- “画一个交换图 A→B→D”
- “画个 RC 串联电路的图”
- “画一张标注北京和巴黎的世界地图”
- “把这段 ABC 记谱排成五线谱”

也可以自己跑命令。包装脚本：`figkit.cmd <命令> ...`（内部调用上面的便携 Python）。直接调 `python figkit.py ...` 时记得用便携 Python，**不要用 DSH 的 python（它没有 matplotlib/rdkit）**。

输出建议：正文图存 `figs/fig-Kx-01.png`，源文件放 `figs/src/`，Markdown 用 `![图 Kx-1 说明](figs/fig-Kx-01.png)` 引用（讲义自带的 md2html/build_docx 已支持本地图片）。

## 命令一览

```bat
figkit.cmd plot examples\plot_parabola.json out\plot.png
figkit.cmd chem "CCO" out\ethanol.png
figkit.cmd reaction "C=C.BrBr>>BrCCBr" out\ethylene.png
figkit.cmd tex formula.tex out\formula.png
figkit.cmd commdiag examples\commdiag_square.json out\square.png
figkit.cmd music examples\twinkle.abc out\music.png
figkit.cmd jianpu examples\jianpu_twinkle.json out\jianpu.png
figkit.cmd map examples\map_world.json out\world.png
figkit.cmd mech examples\mech_incline.json out\incline.png
```

### 1. plot：函数图 / 统计图 / 几何示意图（Matplotlib）

`plot` 吃一个 JSON（UTF-8）。例子见 `examples/plot_parabola.json`。字段：
- `title` / `xlabel` / `ylabel`、`xlim` / `ylim`、`figsize:[宽,高]`（英寸）、`grid:false`、`axhline0` / `axvline0`、`legend`、`dpi`（命令参数）。
- `series` 数组，每项 `type`：
  - `function`：`expr`（关于 x 的表达式，支持 `sin cos tan exp log sqrt abs` 等）、`from/to` 或 `domain:[a,b]`、`samples`、`label`、`color`、`lw`。
  - `line`：`x`,`y`,`linestyle`,`marker`,`label`。
  - `scatter`：`x`,`y`,`size`。
  - `bar`：`x`（分类名或数字）、`y`、`width`、`alpha`。
  - `hline`：`y`；`vline`：`x`。
  - `fill_between`：`x`,`y1`,`y2`；`polygon`：`points:[[x,y],...]`（可加 `fill`,`alpha`,`edgecolor`）。
- 更复杂的图（多子图、误差棒、矢量场、几何标注）直接用 Matplotlib 写 Python 脚本——用便携 Python 运行即可。风格与中文已在本模块里配好（微软雅黑、去上右边框、淡网格）。

### 2. chem / reaction：化学结构式与反应式（RDKit）

- `chem "SMILES" out.png`：如 `CCO`（乙醇）、`c1ccccc1`（苯）、`CC(=O)O`（乙酸）。可选 `--width 1000 --height 650`。
- `reaction "反应SMILES" out.png`：如 `C=C.BrBr>>BrCCBr`（乙烯 + 溴 → 1,2-二溴乙烷）。可选宽度/高度。
- 支持手性/立体化学标注（RDKit 画）；SMILES 必须正确，错了解析会报错。
- 晶胞、轨道、配位化学三维图不在本命令内（可用 Matplotlib 画或先不用）。

### 3. tex：复杂公式排版（KaTeX 离线）

把 LaTeX 公式写入 `.tex`（UTF-8）再：
`figkit.cmd tex formula.tex out.png [--font-size 34 --width 1600 --height 1200]`

- 支持 `aligned`、`cases`、`matrix/pmatrix`、`\frac`、`\sum`、`\int`、上下标、多行推导等。
- 行内简单符号仍建议用 Unicode 文本；**大型多行推导用独立公式块 + 本命令**。
- 公式错误会在图上显示红色 `KaTeX ERROR: ...`（并不要交付这种图）；先看输出图。
- 窗口 1600×1200 对绝大多数公式够用；特别高/宽的公式可调 `--height/--width`。

### 4. commdiag：交换图 / 因果框图 / 机制框图

JSON 网格布局，生成 `out.png` 和同名 `.svg`（SVG 可再编辑）。例子 `examples/commdiag_square.json`。
- `cols`,`rows`（或自动按最大 col/row+1），`col_w`,`row_h` 间距；`nodes:[{id,label,col,row, box?, width?, height?, color?, font_size?, italic?}]`。
- `arrows:[{from,to,label,dir:"->"|"<-"|"<->", style:"dashed"?, color?, label_dx?, label_dy?}]`。箭头自动在节点处收头。
- `box:true` 画圆角矩形（框 / 因果图 / 流程图节点），默认是无框斜体字母（交换图）。
- 节点 label 写 Unicode（如 `f′`、`g∘f`）；不想用标签可省略 `label`。

### 5. music / jianpu：五线谱与基础简谱

`figkit.cmd music score.abc out.png [--staff-width 760 --scale 1.25]`
ABC 记谱例子见 `examples/twinkle.abc`。只出图，不放音频/MIDI。

`figkit.cmd jianpu SPEC.json out.png`：基础数字简谱（自己排的 SVG，不走 abcjs），同时出 `.svg`。JSON 例子 `examples/jianpu_twinkle.json`：
`title/key/time/tempo/lines`；`lines` 是若干行，每行字符串（空格分隔）或 token 数组。token：`1`–`7`、`0` 休止、`-` 延长、`|` 小节线；前缀 `#`/`b` 变音；后缀 `^` 高八度、`v` 低八度（可叠加）、`_` 减时线（一条八分，两条十六分），例如 `5^`、`3v`、`4_`。支持小节线、八度点、变音号、减时线；不做歌词/连音线/附点/反复/多声部等完整记谱。

### 6. map：教学示意地图（Matplotlib + Natural Earth 离线）

`map` 吃 JSON，例子 `examples/map_world.json`。字段：`title`、`highlight:["China",...]`（用 Natural Earth 国家英文名，如 `United States of America`, `China`, `Japan`）、`highlight_color`、`color_map`、`points:[{lon,lat,label,size,dx,dy}]`、`lines:[{points:[{lon,lat}...], color,lw,style}]`、`xlim:[西,东]`、`ylim:[南,北]`、`figsize`、`grid_step`、`show_graticule`、`ocean/land/border`、`source_text`。
- 只用于教学示意（经纬网、海陆轮廓、国家着色、标注点线）。

### 7. 电路 / 光路 / 框图与工程示意图（Schemdraw / Matplotlib / mech 模板）

- 电路、光路、框图用 `schemdraw`（已装）。写 Python 脚本后 `python your_script.py`。参见 `examples/circuit_rc.py`。
  ```python
  import schemdraw, schemdraw.elements as elm
  schemdraw.config(font="Microsoft YaHei", fontsize=16, lw=2.0, bgcolor="white")
  with schemdraw.Drawing(show=False) as d:
      d += elm.SourceSin().up().label("$u_s(t)$")
      d += elm.Resistor().right().label("$R$")
      d += elm.Capacitor().down().label("$C$")
      d += elm.Line().left().length(3.0)
  d.save("out/circuit_rc.png", dpi=240)
  ```
- **起步模板** `figkit.cmd mech SPEC.json out.png`（`fk_mech.py`），JSON `kind`：
  - `incline`：斜面受力图（`angle_deg`、`mass`、`show_normal`、`show_friction`、`friction_dir:"up"|"down"`、`show_components` 拆出 `mg sinθ`/`mg cosθ`）；例 `examples/mech_incline.json`。
  - `lever`：杠杆示意图（`length`、`fulcrum` 支点比例、`F1`/`F2` 箭头长度、`l1_label`/`l2_label`）；例 `examples/mech_lever.json`。
  - `threeview`：长方体简单三视图（`width/height/depth` 与对应尺寸标注、长对正/高平齐辅助线）；例 `examples/mech_threeview.json`。
  - 更复杂的机构运动简图/工程图仍用 Matplotlib 的 `patches`/`FancyArrowPatch`/`annotate` 写脚本（模板库持续积累）。
- **不做**：CAD 级装配图；需要审图号的标准行政边界/专题地图（涉及标准边界时用有资质来源或用户给的数据）；解剖/病理图不由代码凭空画（需开放授权图库/现成素材）。

## 产物检查

`python check_figures.py FIG_DIR [--content content.md]`：查每张 PNG 能打开、尺寸够大、不是空白/全黑；带 `--content` 时检查正文引用的图都存在。合格输出示例：`plot_parabola.png` 1693×989，`chem_ethanol.png` 1000×650，`tex_aligned.png` 1012×371，`music.png` 1556×342，`jianpu_twinkle.png` 1957×355，`map_world.png` 1884×1081，`commdiag.png` 567×338，`mech_incline.png`、`mech_lever.png`、`mech_threeview.png`。

**Word / PDF 嵌图验收（2026-12-19）**：用 `assets/build_docx.py` 生成了含图 DOCX（`word/media/` 4 张图：函数图、反应式、公式、五线谱），LibreOffice 转 PDF 后 3 页实看无裁切；用 `assets/md2html.py` + `html2pdf.js` 生成的 3 页 PDF 也实看无裁切（图片宽 10.5cm，Word 里公式因分页落到下一页，内容完整）。测试产物在 `runtime/_embed_test/`。

## 依赖来源 / 许可

- Matplotlib (PSF/BSD-like)、Schemdraw (MIT)、RDKit (BSD)、Pillow (MIT-CMU)、numpy (BSD) —— 通过 PyPI 安装。
- KaTeX 0.19.1 (MIT)，abcjs 6.7.3 (MIT)，world-atlas 2 / Natural Earth 1:110m (public domain / ISC)。
- 字体用系统自带的 Microsoft YaHei / Cambria Math / Times New Roman；不随包分发字体。

## 排错

- `FIGKIT ERROR: Edge headless 渲染失败`：确认 `msedge.exe` 路径，或设 `FIGKIT_EDGE`；Edge 的临时 profile 在 `%TEMP%\figkit_edge_profile`，不要清它正在用的文件。
- 中文输出在 PowerShell 里乱码是字体/代码页问题，图本身没事；命令行看路径可 `chcp 65001`。
- 重装依赖（梯子/网络可用时）：
  `C:\Users\<user>\LectureNotes\python\python.exe -m pip install --index-url https://pypi.org/simple matplotlib==3.9.4 schemdraw rdkit`
