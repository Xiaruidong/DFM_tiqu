const pptxgen = require("pptxgenjs");
const p = new pptxgen();
p.layout = "LAYOUT_WIDE";
p.author = "DFM项目组";
p.title = "工程图纸信息提取系统 项目汇报";

// 工程图纸主题配色：深工程蓝为主、标记橙为强调
const BG = "FFFFFF", DARK = "14273D", PRIMARY = "1B3A5C", ACCENT = "E8590C";
const TEXT = "1E293B", MUTED = "4A5A6E", TINT = "EEF3F8", LINE = "D7E1EB";
const F = "微软雅黑";
const W = 13.33, H = 7.5, M = 0.55;
const sh = () => ({ type: "outer", color: "000000", blur: 6, offset: 2, angle: 45, opacity: 0.12 });

// ============ 1 封面（深底） ============
let s = p.addSlide();
s.background = { color: DARK };
s.addShape(p.shapes.OVAL, { x: 9.2, y: -2.2, w: 7.5, h: 7.5, fill: { color: "1E3E62" } });
s.addShape(p.shapes.OVAL, { x: 11.2, y: 4.8, w: 4.5, h: 4.5, fill: { color: "234870" } });
s.addText("工程图纸信息提取系统", { x: M, y: 2.5, w: 11, h: 1.0, fontSize: 44, bold: true, color: "FFFFFF", fontFace: F, margin: 0 });
s.addText("面向 DFM 评估的图纸自动识别与数据提取", { x: M, y: 3.55, w: 10, h: 0.5, fontSize: 20, color: "9FB8D4", fontFace: F, margin: 0 });
s.addText([
  { text: "项目汇报", options: { color: ACCENT, bold: true } },
  { text: "  ｜  2026年10月", options: { color: "9FB8D4" } },
], { x: M, y: 4.25, w: 8, h: 0.4, fontSize: 15, fontFace: F, margin: 0 });

// ============ 2 背景与目标 ============
s = p.addSlide(); s.background = { color: BG };
s.addText("项目背景与目标", { x: M, y: 0.45, w: 9, h: 0.6, fontSize: 30, bold: true, color: PRIMARY, fontFace: F, margin: 0 });
// 左：痛点
s.addText("现状痛点", { x: M, y: 1.5, w: 5.6, h: 0.4, fontSize: 17, bold: true, color: TEXT, fontFace: F, margin: 0 });
const pains = [
  ["人工抄录慢", "DFM 工程师逐张读图抄录尺寸、材料、技术要求，复杂图纸单张 20–40 分钟"],
  ["易漏项出错", "磁性能参数、环保要求等项目多且分散，人工核对易遗漏"],
  ["格式不统一", "各家供应商图纸风格不同，尺寸标注形式多样（带圈序号/形位公差/粗糙度符号）"],
];
pains.forEach((it, i) => {
  const y = 2.0 + i * 1.15;
  s.addShape(p.shapes.RECTANGLE, { x: M, y: y, w: 0.26, h: 0.26, fill: { color: ACCENT } });
  s.addText(it[0], { x: M + 0.42, y: y - 0.05, w: 5, h: 0.35, fontSize: 15, bold: true, color: TEXT, fontFace: F, margin: 0 });
  s.addText(it[1], { x: M + 0.42, y: y + 0.3, w: 5.3, h: 0.6, fontSize: 12, color: MUTED, fontFace: F, margin: 0 });
});
// 右：目标（深色卡）
s.addShape(p.shapes.ROUNDED_RECTANGLE, { x: 7.0, y: 1.5, w: 5.78, h: 3.7, fill: { color: PRIMARY }, rectRadius: 0.08, shadow: sh() });
s.addText("项目目标", { x: 7.4, y: 1.85, w: 5, h: 0.4, fontSize: 17, bold: true, color: "FFFFFF", fontFace: F, margin: 0 });
s.addText([
  { text: "图纸上传 → 结构化数据 → DFM 评估表初稿", options: { fontSize: 18, bold: true, color: "FFD9B8", breakLine: true } },
  { text: "", options: { breakLine: true } },
  { text: "自动提取：尺寸及公差、关键尺寸、材料牌号、", options: { breakLine: true } },
  { text: "镀层规格、磁性能参数、技术要求、粗糙度标注", options: { breakLine: true } },
  { text: "", options: { breakLine: true } },
  { text: "机器提取 + 快速人工核对，替代人工读图抄录", options: {} },
], { x: 7.4, y: 2.35, w: 5.0, h: 2.6, fontSize: 13.5, color: "E6EEF6", fontFace: F, margin: 0, paraSpaceAfter: 4 });
s.addText("数据来源：DFM评估表-301010600011-中心磁铁 业务流程调研", { x: M, y: 6.9, w: 8, h: 0.3, fontSize: 10, color: MUTED, fontFace: F, margin: 0 });

// ============ 3 系统架构 ============
s = p.addSlide(); s.background = { color: BG };
s.addText("系统总体架构", { x: M, y: 0.45, w: 9, h: 0.6, fontSize: 30, bold: true, color: PRIMARY, fontFace: F, margin: 0 });
s.addText("Vue3 + Element Plus 前端 ｜ FastAPI 后端 ｜ DeepSeek 视觉大模型 ｜ OpenCV / OCR", { x: M, y: 1.12, w: 12, h: 0.35, fontSize: 13, color: MUTED, fontFace: F, margin: 0 });
// 流程链
const steps = ["图纸上传\nPDF/图片", "格式检测\nPDF高清渲染", "符号检测\nOpenCV带圈序号", "AI精读\n双问法+投票", "人工逐行确认", "合入完整提取\n→ DFM数据"];
const bw = 1.85, gap = 0.28, y0 = 1.9;
steps.forEach((t, i) => {
  const x = M + i * (bw + gap);
  const last = i === steps.length - 1;
  s.addShape(p.shapes.ROUNDED_RECTANGLE, { x, y: y0, w: bw, h: 1.15, fill: { color: last ? ACCENT : (i < 2 ? TINT : PRIMARY) }, rectRadius: 0.06, shadow: sh() });
  s.addText(t, { x, y: y0, w: bw, h: 1.15, fontSize: 12.5, bold: true, color: (i < 2) ? PRIMARY : "FFFFFF", align: "center", valign: "middle", fontFace: F, margin: 0.04 });
  if (i < steps.length - 1) {
    s.addText("▸", { x: x + bw - 0.02, y: y0 + 0.32, w: gap + 0.06, h: 0.5, fontSize: 18, color: MUTED, align: "center", fontFace: F, margin: 0 });
  }
});
// 下方两大能力模块
const mods = [
  ["完整信息提取（信息提取页）", ["整页多路并发提取：尺寸 + 材料镀层 + 磁性能 + 技术要求", "HD高清切片：600DPI + 4×4重叠切片 + 空白片本地跳过", "历史记录、CSV/JSON导出、md5结果缓存"]],
  ["符号级高精度提取（核对页）", ["带圈序号检测 → 圈号/尺寸双问 → 两轮投票", "灰色标注图 + 符号墙即时展示，SSE流式进度", "逐行确认（裁剪图佐证）→ 存后端历史 → 按文件名合入"]],
];
mods.forEach((m, i) => {
  const x = M + i * 6.35;
  s.addShape(p.shapes.RECTANGLE, { x, y: 3.6, w: 5.9, h: 2.9, fill: { color: TINT } });
  s.addText(m[0], { x: x + 0.25, y: 3.85, w: 5.4, h: 0.4, fontSize: 15, bold: true, color: PRIMARY, fontFace: F, margin: 0 });
  s.addText(m[1].map((t, j) => ({ text: t, options: { bullet: { code: "25B8", indent: 10 }, breakLine: j < m[1].length - 1 } })),
    { x: x + 0.25, y: 4.35, w: 5.45, h: 2.0, fontSize: 12.5, color: TEXT, fontFace: F, margin: 0, paraSpaceAfter: 8 });
});

// ============ 4 技术演进 ============
s = p.addSlide(); s.background = { color: BG };
s.addText("技术演进：与模型幻觉的三轮较量", { x: M, y: 0.45, w: 11, h: 0.6, fontSize: 30, bold: true, color: PRIMARY, fontFace: F, margin: 0 });
const evo = [
  ["V1.0", "整页直接送模型", "低分辨率整图 + 提示词允许“推断”，模型读不清就编造数字", "示例4：0/13行正确，且为编造值", "失败"],
  ["V2.0", "HD高清切片 + 防幻觉提示词", "600DPI渲染、4×4重叠切片、禁止编造，两轮投票合并", "召回12–13行，约8行数值正确", "可用"],
  ["V3.0", "符号级检测 + 双问法 + 人工确认", "OpenCV定位每个带圈序号，逐符号“圈号/尺寸”精读，界面逐行核对", "11–13行召回，确认后即100%可信", "生产"],
];
evo.forEach((e, i) => {
  const y = 1.4 + i * 1.75;
  s.addShape(p.shapes.ROUNDED_RECTANGLE, { x: M, y, w: 12.23, h: 1.55, fill: { color: i === 2 ? PRIMARY : TINT }, rectRadius: 0.06, shadow: sh() });
  const fg = i === 2 ? "FFFFFF" : TEXT, fg2 = i === 2 ? "BCD2E8" : MUTED;
  s.addText(e[0], { x: M + 0.3, y: y + 0.18, w: 1.0, h: 0.5, fontSize: 20, bold: true, color: i === 2 ? ACCENT : PRIMARY, fontFace: F, margin: 0 });
  s.addText(e[3], { x: M + 0.3, y: y + 0.78, w: 2.9, h: 0.65, fontSize: 11.5, bold: true, color: fg, fontFace: F, margin: 0 });
  s.addText(e[1], { x: M + 3.4, y: y + 0.22, w: 5.6, h: 0.4, fontSize: 16, bold: true, color: fg, fontFace: F, margin: 0 });
  s.addText(e[2], { x: M + 3.4, y: y + 0.68, w: 6.8, h: 0.7, fontSize: 12, color: fg2, fontFace: F, margin: 0 });
  s.addText(e[4], { x: M + 10.6, y: y + 0.5, w: 1.4, h: 0.5, fontSize: 14, bold: true, color: i === 0 ? "B91C1C" : (i === 1 ? MUTED : "4ADE80"), fontFace: F, margin: 0, align: "center" });
});
s.addText("关键教训：提示词中“基于上下文推断”= 授权模型编造；小字读不清时模型不会示弱，只会给一个“看起来合理”的数", { x: M, y: 6.85, w: 12.2, h: 0.4, fontSize: 12, italic: true, color: ACCENT, fontFace: F, margin: 0 });

// ============ 5 符号级提取（配真实标注图） ============
s = p.addSlide(); s.background = { color: BG };
s.addText("核心功能：符号级高精度提取", { x: M, y: 0.45, w: 11, h: 0.6, fontSize: 30, bold: true, color: PRIMARY, fontFace: F, margin: 0 });
s.addImage({ path: "../test_results/callouts_ex4/annotated_p0.png", x: M, y: 1.3, w: 5.4, h: 3.81, shadow: sh() });
s.addText("自动检测的带圈序号（灰色标记）— 示例4 实测", { x: M, y: 5.2, w: 5.4, h: 0.3, fontSize: 11, color: MUTED, fontFace: F, margin: 0 });
const feats = [
  ["① 检测", "OpenCV 圆形轮廓检测带圈序号，原图灰色标注，20–30秒出结果"],
  ["② 精读", "紧裁符号读圈号 + 宽裁读尺寸标注，双问法规避序号错位"],
  ["③ 投票", "两轮独立识别投票，不一致自动标“待核对”"],
  ["④ 确认", "每行附裁剪图佐证，人工核对后即为可信数据"],
  ["⑤ 沉淀", "核对结果存后端，同名文件自动合入完整提取"],
];
feats.forEach((f, i) => {
  const y = 1.35 + i * 1.02;
  s.addText(f[0], { x: 6.4, y, w: 1.1, h: 0.4, fontSize: 15, bold: true, color: ACCENT, fontFace: F, margin: 0 });
  s.addText(f[1], { x: 7.55, y, w: 5.2, h: 0.85, fontSize: 12.5, color: TEXT, fontFace: F, margin: 0 });
  if (i < 4) s.addShape(p.shapes.LINE, { x: 6.4, y: y + 0.88, w: 6.35, h: 0, line: { color: LINE, width: 0.75 } });
});
s.addImage({ path: "../test_results/pairs_v3/pair_00.png", x: M, y: 5.55, w: 2.3, h: 1.42, shadow: sh() });
s.addImage({ path: "../test_results/pairs_v3/pair_04.png", x: 3.0, y: 5.55, w: 2.3, h: 1.42, shadow: sh() });
s.addText("符号-标注配对裁剪图（模型精读输入）", { x: M, y: 6.98, w: 5, h: 0.3, fontSize: 11, color: MUTED, fontFace: F, margin: 0 });

// ============ 6 实测数据 ============
s = p.addSlide(); s.background = { color: BG };
s.addText("实测效果（示例4：13 行人工标准答案）", { x: M, y: 0.45, w: 11, h: 0.6, fontSize: 30, bold: true, color: PRIMARY, fontFace: F, margin: 0 });
// 大数字
const bigs = [
  ["13", "行", "符号召回（11–13行稳定）"],
  ["1", "分钟", "人工核对耗时（含修正）"],
  ["74", "次", "模型调用（原180次，-60%）"],
  ["2.1", "秒", "重复上传（缓存命中，0调用）"],
];
bigs.forEach((b, i) => {
  const x = M + i * 3.12;
  s.addText([
    { text: b[0], options: { fontSize: 44, bold: true, color: i === 0 ? ACCENT : PRIMARY } },
    { text: " " + b[1], options: { fontSize: 15, color: MUTED } },
  ], { x, y: 1.35, w: 2.9, h: 0.75, fontFace: F, margin: 0 });
  s.addText(b[2], { x, y: 2.12, w: 2.9, h: 0.55, fontSize: 12, color: MUTED, fontFace: F, margin: 0 });
});
// 对比表
s.addTable([
  [
    { text: "指标", options: { bold: true, color: "FFFFFF", fill: { color: PRIMARY } } },
    { text: "项目初期", options: { bold: true, color: "FFFFFF", fill: { color: PRIMARY } } },
    { text: "当前", options: { bold: true, color: "FFFFFF", fill: { color: PRIMARY } } },
  ],
  ["尺寸提取方式", "整页低清送模型（幻觉编数）", "符号检测 + 逐符号精读 + 人工确认"],
  ["示例4 召回 / 正确率", "0/13（编造值）", "11–13行召回，确认后100%可信"],
  ["完整提取耗时（复杂图）", "超时失败（>6分钟）", "约3分钟（并发+快速模式双通道）"],
  ["首屏反馈", "3–6分钟黑盒", "20–30秒标注图+符号墙"],
  ["技术要求/材料/镀层", "—", "30+条技术要求、磁性能、镀层规格结构化输出"],
], { x: M, y: 3.0, w: 12.23, colW: [3.2, 4.4, 4.63], fontSize: 12.5, fontFace: F, color: TEXT, border: { pt: 0.75, color: LINE }, rowH: 0.52, valign: "middle", margin: 0.08 });
s.addText("来源：test_results/ 系列实测记录（2026.09–10）", { x: M, y: 6.95, w: 8, h: 0.3, fontSize: 10, color: MUTED, fontFace: F, margin: 0 });

// ============ 7 专项结论 ============
s = p.addSlide(); s.background = { color: BG };
s.addText("两个关键专项的结论", { x: M, y: 0.45, w: 11, h: 0.6, fontSize: 30, bold: true, color: PRIMARY, fontFace: F, margin: 0 });
const specs = [
  { t: "超时问题（已解决）", c: PRIMARY, items: ["复杂图纸完整提取从“必然超时(240–720s)”降到约3分钟", "四路AI调用并发执行（-40~60%耗时）", "快速模式单次调用 27 秒出主要尺寸", "前端超时 2分钟→5分钟，SSE流式防断连"] },
  { t: "批量多图调用（验证不可行）", c: ACCENT, items: ["一次携带4–8图按编号返回：召回 11行→3行", "根因：模型对多图无位置绑定，编号错位无告警", "错位数据“看起来正常但内容错误”，无法兜底", "结论：精度敏感场景必须逐图调用（报告已存档）"] },
];
specs.forEach((sp, i) => {
  const x = M + i * 6.35;
  s.addShape(p.shapes.RECTANGLE, { x, y: 1.4, w: 5.9, h: 4.9, fill: { color: TINT } });
  s.addText(sp.t, { x: x + 0.3, y: 1.7, w: 5.3, h: 0.45, fontSize: 17, bold: true, color: sp.c, fontFace: F, margin: 0 });
  s.addText(sp.items.map((t, j) => ({ text: t, options: { bullet: { code: "25B8", indent: 12 }, breakLine: j < sp.items.length - 1 } })),
    { x: x + 0.3, y: 2.3, w: 5.3, h: 3.6, fontSize: 13, color: TEXT, fontFace: F, margin: 0, paraSpaceAfter: 12 });
});

// ============ 8 问题与计划 ============
s = p.addSlide(); s.background = { color: BG };
s.addText("现存问题与下一步计划", { x: M, y: 0.45, w: 11, h: 0.6, fontSize: 30, bold: true, color: PRIMARY, fontFace: F, margin: 0 });
s.addText("现存问题", { x: M, y: 1.35, w: 5, h: 0.4, fontSize: 16, bold: true, color: ACCENT, fontFace: F, margin: 0 });
const probs = [
  "模型运行间波动：同一图纸召回 7–13 行不等（视觉模型固有不稳定性）",
  "个别数字精读错误：0.830→0.827 类一位之差，靠人工核对兜底",
  "粗糙度识别有少量误检（√磁极标记误入），锚点规则待收紧",
  "完整提取端到端约3分钟，体验仍有优化空间",
];
s.addText(probs.map((t, j) => ({ text: t, options: { bullet: { code: "2022", indent: 12 }, breakLine: j < probs.length - 1 } })),
  { x: M, y: 1.8, w: 5.7, h: 3.2, fontSize: 13, color: TEXT, fontFace: F, margin: 0, paraSpaceAfter: 12 });
s.addText("下一步计划", { x: 6.75, y: 1.35, w: 5, h: 0.4, fontSize: 16, bold: true, color: PRIMARY, fontFace: F, margin: 0 });
const plans = [
  ["对接 DFM 评估表", "提取结果映射评估表字段，生成初稿（核心业务闭环）"],
  ["准确率体系", "扩充真值样本，字段级准确率周报；调研更强视觉模型"],
  ["体验优化", "单符号一键重读；完整提取目标1分钟内"],
  ["覆盖扩展", "更多图纸风格验证、粗糙度锚点收紧、批量图纸处理"],
];
plans.forEach((pl, i) => {
  const y = 1.85 + i * 1.15;
  s.addShape(p.shapes.OVAL, { x: 6.75, y: y + 0.03, w: 0.3, h: 0.3, fill: { color: PRIMARY } });
  s.addText(String(i + 1), { x: 6.75, y: y + 0.03, w: 0.3, h: 0.3, fontSize: 12, bold: true, color: "FFFFFF", align: "center", valign: "middle", fontFace: F, margin: 0 });
  s.addText(pl[0], { x: 7.2, y: y - 0.03, w: 5.3, h: 0.35, fontSize: 14, bold: true, color: TEXT, fontFace: F, margin: 0 });
  s.addText(pl[1], { x: 7.2, y: y + 0.32, w: 5.5, h: 0.6, fontSize: 11.5, color: MUTED, fontFace: F, margin: 0 });
});

// ============ 9 结尾 ============
s = p.addSlide(); s.background = { color: DARK };
s.addShape(p.shapes.OVAL, { x: -2.5, y: 3.8, w: 7, h: 7, fill: { color: "1E3E62" } });
s.addText("谢谢", { x: M, y: 2.8, w: 6, h: 1.0, fontSize: 48, bold: true, color: "FFFFFF", fontFace: F, margin: 0 });
s.addText("图纸上传 → 结构化数据 → DFM 评估表", { x: M, y: 4.0, w: 9, h: 0.5, fontSize: 18, color: ACCENT, bold: true, fontFace: F, margin: 0 });
s.addText("系统运行中：前端 localhost:3001 ｜ 后端 localhost:8000/docs", { x: M, y: 4.6, w: 9, h: 0.4, fontSize: 13, color: "C9DAEC", fontFace: F, margin: 0 });

p.writeFile({ fileName: "D:/vue_project/DFM_TiQu/docs/项目汇报_工程图纸信息提取系统.pptx" }).then(() => console.log("done"));
