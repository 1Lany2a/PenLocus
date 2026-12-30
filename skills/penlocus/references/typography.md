# 从表格找到书写位置

## 把预览换算成毫米

使用 render_page 返回的实际图像宽高和页面毫米宽高，左上角为零点，向右、向下为正。对原图像素坐标 (u, v)，令 sx = width_mm / width_px，sy = height_mm / height_px。左上角是 (u × sx, v × sy)，框宽高同样分轴换算。若看的是裁剪图或缩略图，先还原缩放、补回裁剪偏移，扣除查看器边框。

例如 A4 原图 1050 × 1485 像素，每像素对应 0.2 mm。格子从 (225,195) 延伸到 (830,290)，即左上角 (45,39) mm、宽 121 mm、高 19 mm。左右各留 6 mm、上下各留 3 mm，可从 x=51、y=42、宽 109、高 13 mm 试排。所有块一直使用页面坐标，原点偏移由域笔计算。

## 根据版面试排

- 单行表格从可用高度的约六成试字号。例如上例先试 8 mm。先留出框内边距，再用预览看实际笔画的上下留白。长文本先看剩余宽度，避免覆盖表头和邻格。
- 横线正文先量多条横线的间隔。第一条到第四条相距 57 mm 时，行距试 19 mm。第一行偏高或偏低就改 y_mm，逐行偏离才调 line_height_mm。不同高度的行拆成不同块。
- 同一段落优先保持字号一致。长段落按用户给出的换行与语义分段，续页只使用用户指定的空白区域。禁止为塞下文字擅自删句。
- 紧凑表格先减少字间距、降低随机强度，必要时再小幅缩小字号。宽松便签可沿用默认随机手写。字号和字间距调整后重新查看最后一字及末行，笔尖粗细由实际笔决定。
- 校验通过仅表示笔迹能放进书写区。格线、表头、印刷文字和其他书写区是否重叠仍需看叠加图。

## 选字体和模拟手写

list_fonts 返回的 outline 为 true 时沿字形外轮廓走笔，可能写出空心字。单线需求优先选择笔画字体。试写示例用 render_font，完整正文用 check_glyphs。import_font 支持单款笔画 JSON、JSON.GZ、指定版本的 graphics.txt、TTF 和 OTF。导入前核对来源，交付工程时说明所需字体，不随工程附送字体文件。

add_block 与 update_block 使用相同的手写参数。仅传需要改动的值。

| 需求 | 参数 |
| --- | --- |
| 随机笔迹 | random_handwriting 开关，random_strength 总强度也联动上下浮动，显式指定的 vertical_shift 优先。variation_height、variation_width、variation_rotation、variation_stroke、variation_bend 分别控制字高、字宽、倾斜、偏移和弯曲，均为 0 至 100，单项优先。 |
| 随机涂改 | random_correction 默认关闭。单字随机半写或写形近错字，双字写错一字或调换顺序，划掉后重写原文。correction_rate 为频率，correction_strength 为涂改强度，pair_chance 为双字涂改占比，swap_chance 为双字中写反顺序的概率（默认 30%），均为 0 至 100。strike_height 为划线位置，范围 25 至 75，默认 50 居中。rewrite_gap_mm 为重写间隔，范围 0 至 5 mm。 |
| 换一组效果 | 改 variation_seed 或 correction_seed，范围 0 至 4294967295。保留种子可复现。只想换笔迹时不改涂改种子。 |

涂改会写进 PDF 和 G-code，重写还会占用行宽。检查 validate_layout 和 render_preview。锁定前确认最终版面。查看 list_blocks 时，笔迹开关为 variation_enabled，涂改记录在 simulation 内。

先用 check_glyphs 检查缺字。fallback_fonts 按顺序补充主字体，fallback_limit 为 1–8。调整 vertical_shift（上下浮动）与 variant_rate（单字多形）时使用 0–100，单一字形无法产生替代形。确认排版后再锁定。
