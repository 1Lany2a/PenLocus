# 书写字体和笔画数据

域笔需要每一笔的起点、落笔轨迹和抬笔顺序。普通字体通常只提供字形轮廓，直接沿轮廓走笔可能写出空心字。

| 资源 | 用途 | 授权 |
| --- | --- | --- |
| [Make Me a Hanzi](https://github.com/skishore/makemeahanzi/tree/bddc96d41bef78427ed0e034e9f7e31d71fd1b92) | 域笔可读取其中的 9,574 个简繁汉字中线。适合测试单线走笔，折线精度和笔顺应逐字校对 | [文鼎公众授权书](ARPHICPL.TXT) |
| [霞鹜文楷](https://github.com/lxgw/LxgwWenKai) | 偏楷书，适合中文正文、表格底稿 | [OFL 1.1](https://github.com/lxgw/LxgwWenKai/blob/main/OFL.txt) |
| [小赖字体](https://github.com/lxgw/kose-font) | 较随意的手写风格，适合便签与短文 | [OFL 1.1](https://github.com/lxgw/kose-font/blob/master/OFL.txt) |
| [芫荽](https://github.com/ButTaiwan/iansui) | 偏台湾繁体书写习惯，适合繁体底稿 | [OFL 1.1](https://github.com/ButTaiwan/iansui/blob/main/OFL.txt) |

后三款可免费用于商业排版。新版桌面源码可通过「字体库」导入 TTF、OTF，写字机会沿字形轮廓走笔，无法自动提取单线笔顺。分发字体文件须保留版权和许可声明，不得单独售卖字体，修改时请核对保留字体名和上游附加许可。详见 [OFL 官方问答](https://openfontlicense.org/ofl-faq/)。

## 内置笔画数据

Windows 版已附带原始文件。[源码版](README.md#从源码运行)只下载固定版本的 `graphics.txt`。该文件源自文鼎字体，允许按文鼎公众授权书使用，包括商用。原始数据和修改版的分发需遵循该许可。请保留未改动的授权书，修改文件时显著注明修改方式和日期，并按原许可向第三方开放修改版。项目不下载词典，也不将这些字形改授 AGPL。

程序在内存中反转纵轴并换算尺寸，不改写上游数据。工程快照可能保存具体字形轨迹。请勿将公开分享字库或提取出的字形数据与普通文档输出混为一谈。
