# InkSlab

**为静态 TrueType 明体／宋体提供的定向目标字宽加粗工具。**

InkSlab 可以把一份明体母版转成低对比度的**宋黑**字重。它不是简单地把轮廓
整体外扩：程序会逐边量测笔画宽度，让细横画比主竖画增长得更多，在灰度高、
空间窄的交接处刹车，并尽量保留撇、捺、点、挑等细节端。方法是确定性的
轮廓几何运算，不做栅格描摹，也不依赖学习模型。

本仓库是内部宋黑研究原型的通用化重构。它**不包含**早期全字重案例的专有
母版字体、生成字体或私有数据；本代码仓库也不包含配套论文稿件及其源文件／
数据。公开验证使用采用 SIL Open Font License 1.1 的 Noto Serif SC。

[English](README.md) · [方法](docs/METHOD.md) · [参数](docs/PARAMETERS.md) ·
[开源发布指南](docs/OPEN_SOURCE.md)

## 功能

- 先对可能重叠的源轮廓做并集归一，再在超采样轮廓栅格上用法向弦线／中轴球
  量测笔画宽度。
- 按方向设定目标宽度：以竖画为主目标，横画与斜画按比例取目标。
- 提供相对增宽上限、间隙保护、逐字密度补偿、面积预算与共线连续性处理。
- 以局部邻域覆盖率作灰控；针对竖／斜边和横边分别校准，并对粗主干设置例外。
- 用acute节点簇和flat cap（平切端）簇两套几何规则保护细节端，后者可以
  处理钝角帽边。
- 对由至少四根横条组成、且源宽差在限制内的口／日／目／田类连通组件，做最终
  横画厚度的一致化；小规模或源宽差异较大的组件不处理。
- 在**舍入后的字形**上校验内白；若内白丢失则缩小偏移重试，仍失败则安全
  回退为源字形。
- 参数以 2048 upem 为参考空间，自动缩放到任意字体的 `unitsPerEm`。
- 提供标定、构建、审计、细节端审计、预览与配置命令以及 Python API。

## 适用范围与状态

- 0.2.0 是研究／工程版本，不是零售字体的全自动生产线。
- 配套论文稿件及其源文件／数据不包含在本仓库中。
- 输入仅支持静态 TrueType `glyf` 轮廓；CFF/CFF2 与可变字体会被明确拒绝。
  可变字体请先用 fontTools 实例化成静态字重。
- 只处理简单字形；复合字形会被计数并原样保留。
- 会移除 hinting；保留 advance，并更新 sidebearing。
- 输出母版仍需人工检查、hinting、布局／特性工程与授权审查，才适合发布。

## 安装

需要 Python 3.10 或更高版本。目前尚未发布到 PyPI；请从源码安装：

```bash
git clone https://github.com/RiyipuSipino/InkSlab.git
cd InkSlab
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

运行依赖为 `fonttools`、`numpy`、`scipy`、`skia-pathops`（导入名为
`pathops`）与 `Pillow`，详见 `pyproject.toml`。

## 快速开始

使用你拥有修改权的静态明体／宋体母版：

```bash
inkslab calibrate fonts/MyMing-Regular.ttf
inkslab build fonts/MyMing-Regular.ttf \
  -o build/MyMing-SongHei-Regular.ttf \
  --family "My Ming SongHei" --style Regular --weight 400 --jobs 2 \
  --report build/my-ming-regular.json
inkslab audit fonts/MyMing-Regular.ttf build/MyMing-SongHei-Regular.ttf
inkslab audit-terminals fonts/MyMing-Regular.ttf build/MyMing-SongHei-Regular.ttf
inkslab specimen fonts/MyMing-Regular.ttf build/MyMing-SongHei-Regular.ttf \
  --out-png build/my-ming-specimen.png
```

默认目标模式是 `auto`：在内置样本上量测源字体的竖画中位宽度，并以它作为
目标值（折算到 2048 upem 参考空间）。`--target-scale 1.1` 会得到更重的
结果；`--target-mode fixed --target-v 150` 可以指定固定目标。

建议先生成完整配置再编辑：

```bash
inkslab init-config inkslab.json
inkslab build fonts/MyMing-Regular.ttf -o build/MyMing-SongHei-Regular.ttf \
  --config inkslab.json --family "My Ming SongHei" --style Regular --weight 400
```

命名是可选的。不给 `--family`／`--style` 时会保留源字体名称记录，适合
设计实验，但不推荐用于公开发布的字族。四字重配置示例见
[examples/](examples/)。

## 参数

完整字段表见 [docs/PARAMETERS.md](docs/PARAMETERS.md)。所有参数都可以用
JSON、命令行选项或 `--set key=value` 设置：

```json
{
  "target": {
    "mode": "auto",
    "scale": 1.0,
    "h_ratio": 0.95,
    "d_ratio": 0.97
  },
  "params": {
    "gray_radius_em": 0.08,
    "gray_protect": 0.35,
    "gray_h_protect": 0.45,
    "gray_h_isolated_scale": 0.0,
    "clearance_ratio": 0.32,
    "terminal_cap_protect": true,
    "bar_consistency_protect": true,
    "max_retries": 8,
    "counter_fallback": true
  },
  "output": {
    "family": "My Ming SongHei",
    "style": "Regular",
    "weight": 400
  }
}
```

`target`、`k`、`max_offset` 与 `continuity_pos_tol` 使用 2048 upem 参考
设计空间，会按源字体自动缩放；以 `_em` 结尾的字段是 em 的比例，不需要
缩放。若要更积极地抑制灰区增长，可提高 `gray_protect`／`gray_h_protect`
或降低对应的 `*_hi` 阈值；`gray_radius_em` 控制局部覆盖率邻域的宽度。
水平刹车只对平行堆叠横条全额启用，孤立横条保留的比例由
`gray_h_isolated_scale` 控制（默认 `0.0`）。`inkslab params` 可打印全部默认值。

## 验证

本仓库验证包含两组结果：

1. **一套四字重专有字族**：每份 60,955 个字形，2048 upem，由专门的生产
   分支构建。这是全量规模案例；字体本身不随仓库分发。
2. **Noto Serif SC v2.02**（SIL OFL 1.1）：在 wght 400/500/700/900 处实例化，
   子集化为 U+4E00–U+5FFF 加上标定／审计字符，每份 4,654 个字形，
   1000 upem。这是公开、可复现的验证。

审计指标包括横／竖笔画中位数、对比度、墨面积比、内白丢失与 advance
不一致。测量协议、脚本、Noto 具体版本与文件哈希见
[docs/REPRODUCIBILITY.md](docs/REPRODUCIBILITY.md)。

公开验证速览（Noto Serif SC，69 字审计）：

| wght | H/V（源→输出） | 面积比 |
|---:|---:|---:|
| 400 | 0.486 → 0.838 | 1.260 |
| 500 | 0.398 → 0.787 | 1.272 |
| 700 | 0.293 → 0.607 | 1.266 |
| 900 | 0.254 → 0.547 | 1.210 |

四份构建均处理 4,654 个非空字形，构建错误 0、内白丢失 0、advance 不一致 0。
原始测量报告不包含在本代码仓库中，可按
[docs/REPRODUCIBILITY.md](docs/REPRODUCIBILITY.md) 的协议重新生成。

## 仓库结构

```
src/inkslab/      引擎、配置、命令行、审计与预览
tests/            使用合成 TrueType 字体的 pytest 测试
examples/         默认配置、字族清单与 API 示例
docs/             方法、参数、可复现性与治理文档
.github/          CI、issue 模板与安全设置
```

## 字体授权与使用责任

MIT 许可证只覆盖**软件本身**，不覆盖任何字体。你必须拥有修改输入字体的
权利；输出字体的授权与命名义务由输入字体以及修改成果上的任何额外权利
决定。不要把字体二进制、生成母版或专有输出提交到本仓库。`.gitignore`
已经排除了常见字体／输出模式；发布检查步骤见开源指南。

测试不随附任何字体。测试使用 `tests/conftest.py` 动态生成的合成字体；
公开验证用字体需要另行下载。

## 引用

如果使用本软件，请按 `CITATION.cff` 引用。代码采用 MIT 许可，文档采用
CC BY 4.0（见 `LICENSE-docs.md`）。取得 Zenodo DOI 后，请替换
`CITATION.cff` 中的占位符。

## 维护者

发布检查表、授权审查、GitHub／PyPI／Zenodo 步骤以及公开前必须替换的
占位符，见 [docs/OPEN_SOURCE.md](docs/OPEN_SOURCE.md)。
