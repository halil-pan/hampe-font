# Hampe

<!-- hl-brand:block:halio-badges -->
<a href="https://github.com/halil-pan#gh-light-mode-only"><img alt="HL: open source" src="https://raw.githubusercontent.com/halil-pan/hampe-font/main/.badges/light/signature.svg#gh-light-mode-only"></a>
<a href="https://github.com/halil-pan#gh-dark-mode-only"><img alt="HL: open source" src="https://raw.githubusercontent.com/halil-pan/hampe-font/main/.badges/dark/signature.svg#gh-dark-mode-only"></a>
<a href="https://github.com/halil-pan/hampe-font/blob/main/OFL.txt#gh-light-mode-only"><img alt="license: OFL-1.1" src="https://raw.githubusercontent.com/halil-pan/hampe-font/main/.badges/light/license.svg#gh-light-mode-only"></a>
<a href="https://github.com/halil-pan/hampe-font/blob/main/OFL.txt#gh-dark-mode-only"><img alt="license: OFL-1.1" src="https://raw.githubusercontent.com/halil-pan/hampe-font/main/.badges/dark/license.svg#gh-dark-mode-only"></a>
<!-- /hl-brand:block:halio-badges -->

面向网页、编程和 Markdown 的开源中英文字体家族，基于 **Goeist** 与**文渊圆体 SC** 合成，保留全部上游版权和 OFL 授权。

**[在线预览](https://halil-pan.github.io/hampe-font/)** · **[下载字体](https://github.com/halil-pan/hampe-font/releases/tag/v0.1.0-preview.2)** · [授权与来源](#授权与来源)

![Hampe 中英文、数字、标点、编程连字和 Markdown 预览](docs/assets/preview.png)

## 两种字体

| 字体 | 用途 | 西文基底 | 中文基底 |
| --- | --- | --- | --- |
| **Hampe Sans** | 网页正文、界面、Markdown 阅读 | Goeist Sans 0.1.0 | 文渊圆体 SC 1.110 |
| **Hampe Mono** | 代码、终端、Markdown 源码与代码块 | Goeist Mono 0.1.0 | 文渊圆体 SC 1.110，经等宽适配 |

每种字体提供 **Regular 400、Medium 500、Bold 700**，均包含中文、西文、数字和标点。Sans 每款覆盖 33,195 个 Unicode 字符，Mono 每款覆盖 33,223 个。

Mono 保留编程连字：`!=` 占两格、`===` 占三格，四字符连字占四格。连字开关改变字形，保持后续代码的位置。中文页面的连字功能也已适配。

## 安装与使用

1. 从 [Releases](https://github.com/halil-pan/hampe-font/releases/tag/v0.1.0-preview.2) 下载并解压字体包。
2. 打开 `dist/ttf`，安装需要的字体文件；安装过旧版时，请替换旧文件并重启应用。
3. 在支持自定义字体的应用中选择 `Hampe Sans` 或 `Hampe Mono`。

VS Code 可使用以下设置开启编程连字：

```json
{
  "editor.fontFamily": "Hampe Mono, monospace",
  "editor.fontLigatures": true
}
```

在线预览把中英文、数字、标点、代码块和 Markdown 放在同一区域。字号滑杆和三个字重单选项控制全部样张，编程连字默认开启。

## 网页接入

下载包中的 `web.css` 引用 `dist/woff2`。保持这两个路径的相对关系，再在网页中引用：

```html
<link rel="stylesheet" href="/fonts/hampe/web.css">
```

```css
body {
  font-family: "Hampe Sans", sans-serif;
}
pre, code {
  font-family: "Hampe Mono", monospace;
  font-variant-ligatures: common-ligatures contextual;
}
```

完整中文 WOFF2 较大，生产网站应按需要制作子集或分块加载。[在线预览](https://halil-pan.github.io/hampe-font/)仅内嵌样张所需字符；下载包提供完整构建字符集。

## 从源码构建

需要 Python 3.11 或更新版本。以下命令适用于 macOS/Linux；首次构建会下载已锁定版本的上游文件并验证 SHA-256。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/build.py
.venv/bin/python scripts/validate.py
.venv/bin/python scripts/make_specimen.py
```

输出字体位于 `dist/ttf` 和 `dist/woff2`。最后一步同时生成本地 `specimen.html` 和 Pages 使用的 `docs/index.html`。仓库保留源配置、脚本和网页预览，完整字体二进制通过 Releases 分发。

验证脚本检查字符覆盖、上游轮廓、字宽、版权、命名及 WOFF2 布局表。安装 [HarfBuzz](https://github.com/harfbuzz/harfbuzz) 的 `hb-shape` 后，还会检查真实排版及三个字重在英文、简体中文、繁体中文环境下的编程连字。

更新上游版本时，请同步审阅许可和字形变化，更新 `sources.lock.json`，重新构建并验收。具体选字、等宽和连字处理见 [设计说明](docs/design.md)。

运行 `.venv/bin/python scripts/package_release.py` 可把验证后的字体、源码、预览和授权打包到 `dist/releases`，同时生成 SHA-256 校验文件。

## 预览页部署

预览页是无框架的静态 HTML，字体样本已内嵌，无须运行后端或访问字体 CDN。

GitHub Pages 发布源为 **`main` 分支的 `/docs` 目录**。更新预览源码后，运行 `scripts/make_specimen.py`，提交生成的 `docs/index.html`；推送后由 GitHub Pages 部署。

## 当前状态

`0.1.0-preview.2` 为预览版。已验证 macOS CoreText 字体识别与排版、浏览器实际字体加载、字号和字重交互、中文环境编程连字及小屏布局。三个 Mono 字重各检查 69 种连字，并补充了 621 组语言环境检查。

Windows、Linux，以及常用编辑器中的光标、选区和换行体验仍需实机验收。当前没有斜体、可变字体或专门的竖排版本；缺字和 Emoji 可能使用系统回退字体。更多范围和限制见 [QA.md](QA.md)。

## 授权与来源

Hampe 是衍生字体，原始字形版权仍属于各上游作者。

- 字体与本项目构建脚本采用 **[SIL Open Font License 1.1](OFL.txt)**。允许使用、修改、合并、嵌入及商业使用；分发时须保留版权和 OFL，衍生字体继续按 OFL 发布，字体文件不得单独售卖。
- [Goeist](https://github.com/shadcn-labs/goeist-font) 原始许可见 [licenses/Goeist-OFL.txt](licenses/Goeist-OFL.txt)，包含 Aniket Pawar、Vercel、basement.studio 和 Geist Project Authors 的声明。
- [文渊字体](https://github.com/takushun-wu/WenYuanFonts) v1.110 原始许可见 [licenses/WenYuan-LICENSE.md](licenses/WenYuan-LICENSE.md)，保留其完整上游声明及保留字体名称。
- 完整版权汇总见 [UPSTREAM-NOTICES.txt](UPSTREAM-NOTICES.txt)。这些声明也写入字体内部。上游名称仅用于说明来源，不表示原作者为 Hampe 背书。
