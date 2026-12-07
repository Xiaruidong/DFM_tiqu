const pptxgen = require("pptxgenjs");

const p = new pptxgen();
p.layout = "LAYOUT_WIDE";
p.author = "DFM项目组";
p.title = "工程图纸信息提取系统 周工作汇报";

// 调色板：工程图纸主题——深蓝(图纸线条)+橙(标记强调)
const BG = "FFFFFF";
const PRIMARY = "1B3A5C";   // 深工程蓝
const ACCENT = "E8590C";    // 标记橙
const TEXT = "1E293B";
const MUTED = "4A5A6E";
const TINT = "EEF3F8";      // 浅蓝底
const F = "微软雅黑";

const W = 13.33, H = 7.5, M = 0.55;
let s = p.addSlide();
s.background = { color: BG };

// ---- 标题区 ----
s.addText([
  { text: "工程图纸信息提取系统", options: { bold: true, color: PRIMARY, fontSize: 30 } },
  { text: "  周工作汇报", options: { color: MUTED, fontSize: 20 } },
], { x: M, y: 0.42, w: 9.5, h: 0.62, fontFace: F, margin: 0, align: "left" });
s.addText("2026.10.16 – 10.23 ｜ 尺寸提取准确性专项", { x: M, y: 1.04, w: 9, h: 0.32, fontSize: 13, color: MUTED, fontFace: F, margin: 0 });
s.addText("符号级检测 + 人工逐行确认", { x: 9.4, y: 0.5, w: 3.4, h: 0.5, fontSize: 14, bold: true, color: "FFFFFF", fill: { color: PRIMARY }, align: "center", valign: "middle", fontFace: F, margin: 0, rectRadius: 0.05 });

// ---- 左列：核心指标（大数字） ----
s.addText("本周核心指标", { x: M, y: 1.62, w: 3.6, h: 0.4, fontSize: 16, bold: true, color: PRIMARY, fontFace: F, margin: 0 });

const metrics = [
  { num: "11–13", unit: "行", label: "尺寸召回（示例4标准13行）", sub: "上周：0行（模型幻觉编造）", hot: true },
  { num: "-60", unit: "%", label: "模型调用量 180→74次", sub: "圈号前置过滤 + 自适应二轮" },
  { num: "30", unit: "秒", label: "首屏反馈（标注图+符号墙）", sub: "原先3–6分钟黑盒等待" },
  { num: "0", unit: "次", label: "重复上传模型调用", sub: "文件md5结果缓存，2.1秒返回" },
];
metrics.forEach((m, i) => {
  const y = 2.08 + i * 1.22;
  s.addText([
    { text: m.num, options: { fontSize: 40, bold: true, color: m.hot ? ACCENT : PRIMARY } },
    { text: " " + m.unit, options: { fontSize: 15, color: MUTED } },
  ], { x: M, y: y, w: 3.6, h: 0.62, fontFace: F, margin: 0 });
  s.addText(m.label, { x: M, y: y + 0.6, w: 3.7, h: 0.3, fontSize: 12.5, bold: true, color: TEXT, fontFace: F, margin: 0 });
  s.addText(m.sub, { x: M, y: y + 0.88, w: 3.7, h: 0.26, fontSize: 10.5, color: "5A6B7E", fontFace: F, margin: 0 });
});

// ---- 右上：本周主要工作（行式列表） ----
const RX = 4.75, RW = W - RX - M;
s.addText("本周主要工作", { x: RX, y: 1.62, w: RW, h: 0.4, fontSize: 16, bold: true, color: PRIMARY, fontFace: F, margin: 0 });

const works = [
  ["符号级高精度提取上线", "OpenCV检测带圈序号 → 双问法精读 → 逐行确认界面，每行附裁剪图佐证，可编辑/删除/导出"],
  ["提取过程流式可视化", "SSE流式接口：20–30秒先出灰色标注图与符号墙，实时显示批次进度与圈号识别结果"],
  ["批量多图方案验证（不可行）", "3组对照实验：召回11→3行，模型多图编号错位且无告警；已出分析报告，代码路径保留复测"],
  ["核对结果并入完整提取", "核对尺寸存后端历史，完整提取按文件名匹配合入尺寸表，形成完整DFM数据"],
  ["新增GB/T 131粗糙度识别", "按国标识别Ra/Rz参数与符号类型（去除/不去除材料），结果附裁剪图佐证"],
];
works.forEach((wk, i) => {
  const y = 2.1 + i * 0.86;
  s.addShape(p.shapes.OVAL, { x: RX, y: y + 0.06, w: 0.3, h: 0.3, fill: { color: i === 2 ? ACCENT : PRIMARY } });
  s.addText(String(i + 1), { x: RX, y: y + 0.06, w: 0.3, h: 0.3, fontSize: 12, bold: true, color: "FFFFFF", align: "center", valign: "middle", fontFace: F, margin: 0 });
  s.addText(wk[0], { x: RX + 0.45, y: y, w: RW - 0.45, h: 0.3, fontSize: 14, bold: true, color: TEXT, fontFace: F, margin: 0 });
  s.addText(wk[1], { x: RX + 0.45, y: y + 0.3, w: RW - 0.45, h: 0.42, fontSize: 11, color: MUTED, fontFace: F, margin: 0 });
});

// ---- 右下：下一步计划（浅蓝底带） ----
const PY = 6.55;
s.addShape(p.shapes.RECTANGLE, { x: RX, y: PY, w: RW, h: 0.62, fill: { color: TINT } });
s.addText([
  { text: "下一步：", options: { bold: true, color: PRIMARY } },
  { text: "粗糙度锚点收紧 ｜ 单符号一键重读 ｜ 扩充真值样本建准确率周报 ｜ 对接DFM评估表自动生成", options: { color: TEXT } },
], { x: RX + 0.15, y: PY, w: RW - 0.3, h: 0.62, fontSize: 12, fontFace: F, margin: 0, valign: "middle" });

// 底部来源
s.addText("数据来源：示例4-图纸.pdf 13行人工标准答案对照实测（test_results/）", { x: M, y: 7.1, w: 8, h: 0.3, fontSize: 10, color: MUTED, fontFace: F, margin: 0 });

p.writeFile({ fileName: "D:/vue_project/DFM_TiQu/docs/周工作汇报_2026-10-23.pptx" }).then(() => console.log("done"));
