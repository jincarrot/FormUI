# FormUI 字库生成

工程已带运行时三张 PNG 和字宽表，直接使用时不需要安装字体。只有更换字体或裁剪字符集时才需要重新生成。

## 生成与项目相同的字库

在开发机上使用 Python 3 和 PyQt5。读取 WOFF2 还需要 `fonttools` 和 `brotli`，这些依赖仅供生成器使用。将开源字体素材目录 `FormUI-Symbols-18.0` 、项目提供的 `MinecraftTen.ttf` 和 `MinecraftSeven.woff2` 放在同一位置，修改下方 `$source` 后在 FormUI 根目录运行。生成器会覆盖已有字库和字宽表。

```powershell
$source = 'D:/Fonts'
$fonts = Join-Path $source 'FormUI-Symbols-18.0'
python tools/generate_react_font.py "$fonts/families/NotoSansSC-Regular.otf" `
    --symbols "$fonts" `
    --family "MinecraftTen=$source/MinecraftTen.ttf" `
    --family "Pixelify Sans=$fonts/families/pixelify-sans-latin.ttf" `
    --family "Silkscreen=$fonts/families/silkscreen-latin.ttf" `
    --family "MinecraftSeven=$source/MinecraftSeven.woff2"
```

- 已生成的字库可用 `python tools/generate_react_font.py --append --family "新字体=字体路径"` 增加新字体族。原有索引保持不变。空间不足时生成器先比较新增字形的字宽和全部采样点，完全相同的字形共享格子。索引中的 `FAMILY_ALIASES` 会保留这些码位。
- `--family "名称=路径"` 可以重复使用。同名的多份字体按传入顺序合并分区。CSS 和 JSX 中使用等号左侧的名称。每个字体族会收录有字形的基本多文种平面字符，以及基础字库中该字体能绘制的补充平面字符。
- `--symbols` 读取目录中的 Unicode 分类表，依次查找主字体、按文件名排序的 TTF、OTF 和 Unifont Upper。未找到实际轮廓或位图时停止生成并列出缺字。U+2800 是有宽度的盲文空格。
- 省略 `--symbols` 将只生成基础字符和指定的附加字体。可重复使用 `--text "项目用字.txt"`，用指定 UTF-8 文件中的字替代默认的 GB2312 范围。未使用的图集页写为空白占位纹理，保留材质的三个采样器。
- 生成结果在 `resource/textures/ui/fui_fonts/sans_00.png` 至 `sans_02.png` 及 `behavior/scripts/FormUI/react/_fontData.py`。这四个文件应当同时更新。切换字体只需要重建字库，客户端实体定义已经随工程提供。
- 当前三张图集一共 18,432 格，随工程提供的版本用了 18,393 格，还剩 39 格。图集采用 RGBA8 时，三页基础纹理分别为 32、32、8 MiB。这里不计 mipmap、驱动缓存或 Python 索引占用。

## 随包字形

| 用途 | 数量 | 来源 |
| --- | ---: | --- |
| 基础字符 | 7,550 | Noto Sans SC Regular，保留原有顺序与字宽 |
| 新增标点和符号 | 9,381 | Noto Sans SC、Noto 分区字体和 GNU Unifont |
| MinecraftTen | 550 | 项目提供的 `MinecraftTen.ttf` |
| Pixelify Sans | 217 | Fontsource 5.3.1，Latin 常规字重 |
| Silkscreen | 214 | Fontsource 5.3.1，Latin 常规字重 |
| MinecraftSeven | 481 | 项目提供的 Minecraft Seven v2 Regular，覆盖 554 个可绘制字符，其中 73 个复用相同字形 |

基础字符中已有 239 个标点和符号。[Unicode 18.0 分类表](https://www.unicode.org/Public/18.0.0/ucd/extracted/DerivedGeneralCategory.txt) 中的 P 和 S 两类合计 9,620 个码位。生成器只补齐差额。部分罕见符号使用点阵字形，放大时会看到像素边缘。

## 开源素材目录

`DerivedGeneralCategory.txt` 放在素材目录根部。以下各行对应一个补充字体文件，编号决定选择次序。常规字重的字体来自 Fontsource 的 WOFF 分区，解包为 TTF 后供 PyQt5 读取。附加字体和主字体放在 `families` 子目录，避免被当作默认回退字体。

```text
01-noto-sans-math-latin.ttf
02-noto-music-music.ttf
03-noto-sans-cuneiform-cuneiform.ttf
04-noto-sans-signwriting-signwriting.ttf
05-noto-sans-linear-b-linear-b.ttf
06-noto-sans-symbols-symbols.ttf
07-noto-sans-symbols-2-symbols.ttf
08-noto-emoji-emoji.ttf
09-noto-sans-symbols-2-latin-ext.ttf
10-noto-sans-symbols-2-latin.ttf
unifont-18.0.02.otf
unifont_upper-18.0.02.hex.gz
```

Noto Emoji 使用 5.3.3 的单色轮廓，Noto Music 使用 5.3.2。Noto Sans Math、Cuneiform、SignWriting、Linear B、Symbols 及 Symbols 2 均使用 5.3.1。部分补充字形来自 [GNU Unifont 18.0.02](https://unifoundry.com/pub/unifont/unifont-18.0.02/font-builds/)。素材目录的 `licenses` 子目录保存各开源字体和分类数据的原始许可。

资源包内有[字形来源和许可说明](../resource/textures/ui/fui_fonts/LICENSE.txt)。MinecraftTen 和 Minecraft Seven v2 的字体文件由项目提供，开源素材目录不含这两款字体。使用自己的字体时请一并维护相应的许可说明。
