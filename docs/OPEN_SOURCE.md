# InkSlab 开源发布指南

这份指南给维护者使用，描述把当前工作目录变成一个干净、可长期维护的 GitHub
仓库，并进一步发布 PyPI 包与软件归档的步骤。当前代码仓库包含代码、测试、
文档、示例配置和 `.gitignore`，不包含专有字体文件、生成字体或配套论文。

## 1. 发布前必须替换或确认的内容

以下字段在公开前应由作者确认：

1. `CITATION.cff` 中的作者姓名、单位、公开仓库 URL 与联系信息；
2. 如果将来另行公开论文，确认论文中的作者、单位、通讯作者、基金与致谢；
3. `README.md` / `README.zh-CN.md` 中的仓库链接与安装地址；
4. `CODE_OF_CONDUCT.md` 与 `SECURITY.md` 中的联系渠道；
5. `LICENSE` 和 `NOTICE.md` 中的版权主体；
6. 是否公开“原四字重明体案例”的名称、数据与截图。该案例的字体文件不能进
   仓库；若公开其名称或测量数据，应确认拥有相应授权或许可；
7. 代码包的 PyPI 名称 `inkslab` 与 CLI 名称是否可用。若已被占用，请改成
   唯一名称，并同步修改 `pyproject.toml`、`src/inkslab/` 与文档。

这些内容以外，当前目录已经可以直接作为初始版本提交。

## 2. 许可证与所有权

- **代码**采用 MIT License（`LICENSE`）。代码渊源见 `NOTICE.md`。
- **文档**采用 CC BY 4.0（`LICENSE-docs.md`）。配套论文不在当前仓库中；
  如果将来加入论文，请为论文目录补充独立的许可声明。若希望全部统一，也可以
  把论文一并采用 MIT；但学术论文通常更常用 CC BY。
- **字体**不随仓库分发。MIT 只覆盖 InkSlab 的源代码，不覆盖任何输入字体的
  版权，也不授权把某个商业字体再分发或改名为新字体。输出字体应遵守上游字体的
  EULA / OFL / 私有授权。发布字体文件前，维护者应单独确认授权与命名要求。
- 若以后加入第三方字体、图像或数据，应逐项确认许可证并在 `NOTICE.md` 记录；
  不要因为没有源代码文件就忽略图片或字体许可。

## 3. 第一次公开提交

本仓库已在 GitHub 公开，默认分支为 `main`。以下步骤适用于准备一个新的发布
副本或新的镜像；如果只是维护当前仓库，请从发布前检查开始，不要改写已发布
历史。准备新副本时，先设置身份并更新作者，然后执行检查：

```powershell
git config user.name "你的姓名"
git config user.email "you@example.com"
git commit --amend --reset-author --no-edit
git status --short
git ls-files | Select-String -Pattern '\.(ttf|otf|ttc|otc|woff2?|eot|ufo)$'
git grep -n -I -E 'ZhiyiSerif|SourceCodes|C:\\Users|/Users/|password|secret|token' -- ':!docs/OPEN_SOURCE.md' ':!.gitignore'
```

若你从没有 `.git` 的压缩包开始，则先执行 `git init -b main`、设置身份并
`git add .` / `git commit`，再执行后面的检查。上述最后两条检查命令应当没有
输出。若出现字体文件、个人路径、私密数据或未经授权的内容，先处理再提交。
特别检查：

- 仓库中不应出现 `.ttf`、`.otf`、`.ttc`、`.woff2`、`out/`、`_work/`；
- 不应出现 Windows 用户目录、真实姓名/邮箱之外的隐私信息；
- 不应把生成字体作为 release asset。

确认后，设置 Git 身份并创建首个提交：

```powershell
git config user.name "你的姓名"
git config user.email "you@example.com"
git add .
git commit -m "Initial public release of InkSlab 0.2.0"
git branch -M main
```

如果希望保留原先提交历史，可先完成 `git filter-repo` 等清理，再用
`--force-with-lease` 推送；不建议在公开后改写共享分支历史。

## 4. 创建 GitHub 仓库

安装并登录 GitHub CLI（`gh auth login`）后：

```powershell
gh repo create <你的GitHub用户名>/inkslab --public --source=. --remote=origin --push
```

也可以先在 GitHub 网页创建空仓库，然后：

```powershell
git remote add origin https://github.com/<你的GitHub用户名>/inkslab.git
git push -u origin main
```

建议在 GitHub 的 About 栏填写：

- Description：Target-width emboldening for static TrueType Ming/Song typefaces
- Topics：`font`, `typography`, `ming`, `song`, `cjk`, `opentype`, `python`
- Website：论文或项目页面
- License：MIT

仓库设置中建议开启：

- `Issues` 与 `Discussions`（如果愿处理社区问题）；
- Branch protection / required checks：至少要求 `tests` 与 `ruff` 通过；
- `Allow maintainers to edit`、`Dependabot alerts`、私密安全公告；
- 禁止把字体二进制加入仓库（`.gitignore` 已经覆盖）。

## 5. CI、标签与发布

`.github/workflows/ci.yml` 会在 Python 3.10–3.12 上安装开发依赖、运行
`pytest`、`ruff` 并检查包能否构建。建议先让 CI 通过再发版本。

```powershell
git tag -a v0.2.0 -m "InkSlab 0.2.0"
git push origin v0.2.0
gh release create v0.2.0 --title "InkSlab 0.2.0" --notes-file CHANGELOG.md
```

Release assets 只放源码归档、wheel 与 sdist；**不要放字体**。之后每次版本
发布都更新 `CHANGELOG.md`，并保持 `pyproject.toml` 与 `src/inkslab/__init__.py`
的版本号一致。

如果仓库通过 GitHub Actions 发布 PyPI：

1. 在 PyPI 创建项目，配置下文的 Trusted Publishing；
2. 在仓库添加 `pypi` 环境；
3. 由 tag 触发 `python -m build` 和 `twine upload`；
4. 先在 TestPyPI 验证安装，再发正式版本。

Python 打包示例：

```powershell
python -m pip install -q build twine
python -m build
python -m twine check dist/*
```

在 GitHub 仓库的 Settings → Environments 中增加 `pypi`，并在 PyPI 的
Publishing 设置中填写 owner、repository、workflow 名称与环境名称即可使用
OIDC，无需长期 token。若名称 `inkslab` 已被占用，请改用项目名再走流程。

## 6. 永久标识、引用与论文

1. 在 GitHub 创建 release（例如 `v0.2.0`）；
2. 在 Zenodo 的 GitHub 集成中为仓库启用归档；
3. 创建 release 后获取 DOI，例如 `10.5281/zenodo.xxxxxxx`；
4. 把 DOI、仓库 URL 和版本写进 `CITATION.cff`；
5. 如果论文单独归档，也给它一个 Zenodo DOI，并在论文的 Data/Code
   Availability 段落引用；
6. 论文中引用的是**代码版本 DOI**，不是字体输出；若将来发布字体，
   字体应有自己的版本与 EULA/OFL 说明。

`CITATION.cff` 的 `authors` 至少应填写真实姓名和（如适用）ORCID。发布前
请运行 `cff-validator` 或在 GitHub 查看 Citation 文件渲染是否正常。

## 7. 论文与开源的先后关系

建议顺序：

1. 确认论文作者、单位、数据与代码版本；
2. 提交代码并打 tag；
3. 运行 `pytest`、CI 与一次干净环境安装；
4. 在 Zenodo 归档该 tag；
5. 上传论文预印本（如 arXiv、SSRN、机构仓储）并在论文中补上 DOI；
6. 发 GitHub Release，最后在字体/排版/开源社区宣传。

如果目标会议或期刊要求匿名评审，应先把仓库设为私有，或使用不含作者信息的
审稿副本；正式录用后再公开仓库与论文。若使用 Zenodo，请确认评审双盲策略
是否允许带 DOI 的公开预印本。

## 8. 维护与社区治理

- 按 SemVer 管理版本；破坏参数语义或默认值时升 major/minor；
- 所有行为变更写在 `CHANGELOG.md`；
- 新参数必须更新 `docs/PARAMETERS.md`、默认配置和测试；
- 字形处理变更必须增加最小合成字型测试，并用开源字体验证；
- 收到字体相关 issue 时，不要要求用户上传受版权保护的字体；请他们提供可公开
  的最小样例或描述；
- 安全和行为准则渠道应在发布前换成真实可用的地址；
- 不建议承诺“全自动可商用”。工具生成的是 master，不是经过 hinting、布局、
  字偶间距与人工评审的零售字体。

## 9. 验证清单

发布前逐项确认：

- [ ] `pytest` 全部通过；
- [ ] `ruff check src tests` 通过；
- [ ] 在干净虚拟环境中 `pip install .` 成功；
- [ ] `python -m inkslab --version` 与 `inkslab --version` 正常；
- [ ] 用开源 Noto Serif SC 的静态实例跑通 build、audit、specimen；
- [ ] `git ls-files` 中没有字体、输出、缓存、私密配置、绝对路径；
- [ ] `LICENSE`、`NOTICE.md`、`CITATION.cff`、`CHANGELOG.md` 完整；
- [ ] GitHub Actions 为绿色；
- [ ] README 中的 URL 与包名指向真实地址；
- [ ] 如果另行公开论文，论文作者、致谢与 Data/Code Availability 正确；
- [ ] 输出字体的上游许可证和命名权已确认。

## 10. 如何告知用户

发布公告可以简洁地说明：

> InkSlab 0.2.0 已开源：一个针对静态 TrueType 明体/宋体的定向目标字宽加粗工具，
> 支持自动校準、细端保护、灰度控制与可复现的字形审计。代码使用 MIT 许可。
> 仓库不分发任何字体文件，生成字体请遵守上游字体许可。

不要在没有测试过的平台上承诺“完全等价手工设计”或“任意字体均可完美转换”。
