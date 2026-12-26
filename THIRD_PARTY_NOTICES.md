# 第三方组件与许可说明

本仓库代码/技能中直接内置或使用的第三方组件：

| 组件 | 用途 | 许可 | 内置位置/说明 |
|---|---|---|---|
| latex2mathml 3.81.1 | LaTeX → MathML | MIT | `skill/assets/_vendor/latex2mathml/`，元数据/许可见 `_vendor/latex2mathml.METADATA` |
| mathml2omml 0.0.2 | MathML → Office Math | MIT | `skill/assets/_vendor/mathml2omml/`，许可见 `_vendor/mathml2omml.LICENSE` |
| KaTeX 0.19.2 + mhchem | 化学式/反应式 → MathML | MIT | `skill/assets/_vendor/katex/`，许可见 `katex/LICENSE` |
| KaTeX（figkit vendor） | 复杂公式出图 | MIT | `skill/assets/figkit/vendor/katex/` |
| abcjs、world-atlas 等 | 简谱/地图等出图 | MIT / ISC 等 | `skill/assets/figkit/vendor/`，见各目录说明 |
| Python / Node.js | 运行时（不随本源码仓库分发，安装包/发布目录中另附） | PSF / MIT | 构建时准备便携运行时 |

可选 Python 依赖（用于文档生成/读取/画图/校验，不在本源码仓库中分发二进制）：`python-docx`、`lxml`、`PyMuPDF`、`numpy`、`Pillow`、`matplotlib`、`schemdraw`、`rdkit` 等，其许可归各自作者所有。

模型/账号接入（WorkBuddy、DeepSeek API、OpenAI 兼容接口等）均使用各服务官方接口；本项目不包含这些服务的可执行文件或账号，使用者需自行遵守对应服务条款与隐私政策。
