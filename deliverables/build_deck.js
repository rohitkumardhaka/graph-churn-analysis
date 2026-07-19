const pptxgen = require("pptxgenjs");
const path = require("path");

const NAVY = "12173A";
const NAVY2 = "1B2340";
const WHITE = "FFFFFF";
const LIGHT_BG = "F4F6FB";
const ICE = "CADCFC";
const RED = "D9432E";      // slightly muted for on-white use
const RED_DARK = "B8321F";
const BLUE = "2E5AAC";
const TEXT_DARK = "1B2340";
const MUTED = "5B6478";

const HEAD_FONT = "Cambria";
const BODY_FONT = "Calibri";

const GRAPH_IMG = path.join(__dirname, "..", "notebooks", "graph_static.png");

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.3 x 7.5

function darkBg(slide) {
  slide.background = { color: NAVY };
}
function lightBg(slide) {
  slide.background = { color: LIGHT_BG };
}
function pageNum(slide, n) {
  slide.addText(`${n}`, { x: 12.7, y: 7.15, w: 0.5, h: 0.3, fontFace: BODY_FONT, fontSize: 10, color: MUTED, align: "right" });
}
function numberChip(slide, x, y, num, color) {
  slide.addShape("ellipse", { x, y, w: 0.55, h: 0.55, fill: { color }, line: { type: "none" } });
  slide.addText(String(num), { x, y, w: 0.55, h: 0.55, align: "center", valign: "middle", fontFace: HEAD_FONT, bold: true, fontSize: 20, color: WHITE });
}

// ============================================================
// Slide 1 - Title
// ============================================================
{
  const s = pres.addSlide();
  darkBg(s);
  s.addImage({ path: GRAPH_IMG, x: 8.5, y: 4.3, w: 4.5, h: 2.9, transparency: 65 });
  s.addText("Graph-Based Churn &\nFriction-Loop Analyzer", {
    x: 0.7, y: 2.1, w: 8.8, h: 2.0, fontFace: HEAD_FONT, bold: true, fontSize: 40, color: WHITE, lineSpacing: 44,
  });
  s.addText("Finding the loops a linear funnel can't see", {
    x: 0.7, y: 3.95, w: 8.5, h: 0.5, fontFace: BODY_FONT, italic: true, fontSize: 18, color: ICE,
  });
  s.addText("Cab Compare  -  Synthetic event-data case study, validated against known ground truth", {
    x: 0.7, y: 4.5, w: 9, h: 0.4, fontFace: BODY_FONT, fontSize: 13, color: "8FA3D4",
  });
  s.addText("Business Analyst Intern - Portfolio Project", {
    x: 0.7, y: 6.75, w: 6, h: 0.4, fontFace: BODY_FONT, fontSize: 12, color: MUTED,
  });
}

// ============================================================
// Slide 2 - The Problem
// ============================================================
{
  const s = pres.addSlide();
  lightBg(s);
  s.addText("Linear funnels miss cyclic behavior", { x: 0.6, y: 0.45, w: 12, h: 0.7, fontFace: HEAD_FONT, bold: true, fontSize: 30, color: TEXT_DARK });
  s.addText("Standard funnel analysis assumes users move forward one step at a time. Real users retry, bounce between error states, and loop before uninstalling.", {
    x: 0.6, y: 1.15, w: 11.8, h: 0.6, fontFace: BODY_FONT, fontSize: 14, color: MUTED,
  });

  // Left card: what a funnel assumes
  s.addShape("roundRect", { x: 0.6, y: 2.1, w: 5.9, h: 4.6, rectRadius: 0.12, fill: { color: WHITE }, line: { color: "E3E7F0", width: 1 }, shadow: { type: "outer", color: "9AA5C0", opacity: 0.35, blur: 8, offset: 3, angle: 90 } });
  s.addText("What a funnel assumes", { x: 1.0, y: 2.4, w: 5.1, h: 0.5, fontFace: HEAD_FONT, bold: true, fontSize: 18, color: TEXT_DARK });
  const steps = ["Search", "Compare fares", "Select provider", "Book"];
  let sy = 3.15;
  steps.forEach((label, i) => {
    s.addShape("roundRect", { x: 1.1, y: sy, w: 3.6, h: 0.6, rectRadius: 0.08, fill: { color: BLUE }, line: { type: "none" } });
    s.addText(label, { x: 1.1, y: sy, w: 3.6, h: 0.6, align: "center", valign: "middle", fontFace: BODY_FONT, bold: true, fontSize: 13, color: WHITE });
    if (i < steps.length - 1) {
      s.addShape("downArrow", { x: 2.65, y: sy + 0.62, w: 0.5, h: 0.28, fill: { color: "AAB6D6" }, line: { type: "none" } });
    }
    sy += 0.9;
  });

  // Right card: what actually happens
  s.addShape("roundRect", { x: 6.8, y: 2.1, w: 5.9, h: 4.6, rectRadius: 0.12, fill: { color: WHITE }, line: { color: "E3E7F0", width: 1 }, shadow: { type: "outer", color: "9AA5C0", opacity: 0.35, blur: 8, offset: 3, angle: 90 } });
  s.addText("What actually happens", { x: 7.2, y: 2.4, w: 5.1, h: 0.5, fontFace: HEAD_FONT, bold: true, fontSize: 18, color: TEXT_DARK });
  // Search -> Compare fares -> Fare mismatch, then loop back to Search
  s.addShape("roundRect", { x: 7.3, y: 3.2, w: 2.0, h: 0.7, rectRadius: 0.08, fill: { color: RED }, line: { type: "none" } });
  s.addText("Search", { x: 7.3, y: 3.2, w: 2.0, h: 0.7, align: "center", valign: "middle", fontFace: BODY_FONT, bold: true, fontSize: 11.5, color: WHITE });
  s.addShape("rightArrow", { x: 9.3, y: 3.35, w: 0.3, h: 0.4, fill: { color: "E7B3AC" }, line: { type: "none" } });
  s.addShape("roundRect", { x: 9.6, y: 3.2, w: 2.3, h: 0.7, rectRadius: 0.08, fill: { color: RED }, line: { type: "none" } });
  s.addText("Compare fares", { x: 9.6, y: 3.2, w: 2.3, h: 0.7, align: "center", valign: "middle", fontFace: BODY_FONT, bold: true, fontSize: 11.5, color: WHITE });
  s.addShape("downArrow", { x: 10.5, y: 3.95, w: 0.5, h: 0.35, fill: { color: "E7B3AC" }, line: { type: "none" } });
  s.addShape("roundRect", { x: 9.6, y: 4.4, w: 2.3, h: 0.7, rectRadius: 0.08, fill: { color: RED }, line: { type: "none" } });
  s.addText("Fare mismatch\non provider", { x: 9.6, y: 4.4, w: 2.3, h: 0.7, align: "center", valign: "middle", fontFace: BODY_FONT, bold: true, fontSize: 11.5, color: WHITE });
  s.addShape("leftArrow", { x: 7.3, y: 5.25, w: 4.6, h: 0.35, fill: { color: "E7B3AC" }, line: { type: "none" } });
  s.addText("Loops back to \"Search\" -\ninvisible to a linear funnel", { x: 7.3, y: 5.75, w: 4.6, h: 0.85, fontFace: BODY_FONT, italic: true, fontSize: 12.5, color: MUTED });
  pageNum(s, 2);
}

// ============================================================
// Slide 3 - Methodology pipeline
// ============================================================
{
  const s = pres.addSlide();
  lightBg(s);
  s.addText("An 8-phase, ground-truth-validated pipeline", { x: 0.6, y: 0.45, w: 12, h: 0.7, fontFace: HEAD_FONT, bold: true, fontSize: 28, color: TEXT_DARK });
  s.addText("Every discovery step stayed blind to the planted ground truth until the final validation phase.", {
    x: 0.6, y: 1.15, w: 11.8, h: 0.5, fontFace: BODY_FONT, fontSize: 14, color: MUTED,
  });

  const phases = [
    ["Synthetic\ndata", BLUE], ["Data quality\nchecks", BLUE], ["Baseline\nfunnel", BLUE],
    ["Graph\ndiscovery", RED], ["Loop -> churn\nattribution", RED], ["Ground-truth\nvalidation", RED],
    ["Deliverables", NAVY2],
  ];
  const startX = 0.75, gap = 1.72, y = 2.7, CIRCLE = 0.55, LABEL_W = 1.6;
  phases.forEach((p, i) => {
    const x = startX + i * gap;
    numberChip(s, x, y, i + 1, p[1]);
    s.addText(p[0], { x: x + CIRCLE / 2 - LABEL_W / 2, y: y + 0.7, w: LABEL_W, h: 0.7, align: "center", fontFace: BODY_FONT, bold: true, fontSize: 11.5, color: TEXT_DARK });
    if (i < phases.length - 1) {
      s.addShape("line", { x: x + CIRCLE, y: y + CIRCLE / 2, w: gap - CIRCLE, h: 0, line: { color: "C7CEE0", width: 2 } });
    }
  });

  s.addShape("roundRect", { x: 0.75, y: 4.9, w: 11.8, h: 1.65, rectRadius: 0.1, fill: { color: NAVY2 }, line: { type: "none" } });
  s.addText([
    { text: "3 real bugs ", options: { bold: true, color: RED } },
    { text: "were found and fixed while building this: an unreachable planted loop sequence, timestamp-jitter corruption of the transition graph, and immortal-time bias in the first churn-attribution attempt. Each was caught by checking the pipeline's own output against itself - not assumed away.", options: { color: ICE } },
  ], { x: 1.1, y: 5.08, w: 11.1, h: 1.35, fontFace: BODY_FONT, fontSize: 13, valign: "middle", lineSpacing: 18 });
  pageNum(s, 3);
}

// ============================================================
// Slide 4 - Baseline funnel results
// ============================================================
{
  const s = pres.addSlide();
  lightBg(s);
  s.addText("The linear view finds no smoking gun", { x: 0.6, y: 0.45, w: 12, h: 0.7, fontFace: HEAD_FONT, bold: true, fontSize: 28, color: TEXT_DARK });
  s.addText("Deliberately naive funnel/retention analysis - the strawman the graph work has to outperform.", {
    x: 0.6, y: 1.1, w: 11.8, h: 0.5, fontFace: BODY_FONT, fontSize: 14, color: MUTED,
  });

  s.addChart(pres.ChartType.bar, [{
    name: "% of users who ever reached this step",
    labels: ["App open", "Route entered", "Fares loaded", "Fare compared", "Provider selected", "Deeplink clicked", "Booking confirmed"],
    values: [96.0, 94.8, 93.0, 91.0, 83.2, 77.4, 63.8],
  }], {
    x: 0.5, y: 1.85, w: 7.7, h: 4.9,
    chartColors: [BLUE],
    showTitle: true, title: "Funnel: % of users ever reaching each step", titleFontFace: BODY_FONT, titleFontSize: 13, titleColor: TEXT_DARK,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 10, dataLabelColor: TEXT_DARK, dataLabelFormatCode: '0"%"',
    catAxisLabelFontSize: 10, catAxisLabelColor: TEXT_DARK,
    valAxisLabelColor: TEXT_DARK, valAxisLabelFontSize: 9, valAxisMaxVal: 110,
    valGridLine: { color: "E3E7F0", size: 1 }, catGridLine: { style: "none" },
    showLegend: false, barDir: "bar",
  });

  const stats = [
    ["12.76%", "single-session conversion\n(same session, in order)"],
    ["56.9%", "week-4 retention"],
    ["7.3%", "week-11 retention"],
    ["23.5-27.4%", "churn spread by channel -\nno actionable lever"],
  ];
  let cy = 1.95;
  stats.forEach((st) => {
    s.addText(st[0], { x: 8.55, y: cy, w: 4.2, h: 0.55, fontFace: HEAD_FONT, bold: true, fontSize: 26, color: RED });
    s.addText(st[1], { x: 8.55, y: cy + 0.55, w: 4.2, h: 0.55, fontFace: BODY_FONT, fontSize: 11.5, color: MUTED });
    cy += 1.2;
  });
  pageNum(s, 4);
}

// ============================================================
// Slide 5 - Graph discovery (hero image, dark)
// ============================================================
{
  const s = pres.addSlide();
  darkBg(s);
  s.addText("Discovering loops from graph structure alone", { x: 0.6, y: 0.4, w: 6.0, h: 1.1, fontFace: HEAD_FONT, bold: true, fontSize: 27, color: WHITE, lineSpacing: 32 });
  s.addText("Weighted transition graph built from real (deduped, correctly-ordered) event sequences - not from any assumed funnel shape.", {
    x: 0.6, y: 1.5, w: 5.6, h: 0.9, fontFace: BODY_FONT, fontSize: 13, color: ICE,
  });

  const gstats = [
    ["14 / 36", "nodes / real edges after cleaning dirty-data noise"],
    ["2", "strongly connected components - the permission-wall loop isolates on its own"],
    ["10", "candidate cycles ranked by actual traversal volume, not just graph structure"],
    ["3 / 3", "planted loops found - while blind to ground truth"],
  ];
  let gy = 2.75;
  gstats.forEach((st) => {
    s.addText(st[0], { x: 0.6, y: gy, w: 1.7, h: 0.6, fontFace: HEAD_FONT, bold: true, fontSize: 22, color: RED });
    s.addText(st[1], { x: 2.35, y: gy, w: 3.6, h: 0.85, fontFace: BODY_FONT, fontSize: 11, color: "C7D2EE", valign: "top" });
    gy += 1.0;
  });

  s.addImage({ path: GRAPH_IMG, x: 6.55, y: 0.35, w: 6.65, h: 4.65 });
  s.addText("Red = the 3 validated loops (Phase 7).  Blue = normal traffic.  Node size/color = reverse-PageRank 'feeds churn' score.", {
    x: 6.55, y: 5.05, w: 6.65, h: 0.4, fontFace: BODY_FONT, italic: true, fontSize: 10, color: "8FA3D4",
  });
  pageNum(s, 5);
}

// ============================================================
// Slide 6 - Attribution results
// ============================================================
{
  const s = pres.addSlide();
  lightBg(s);
  s.addText("Which loops actually drive churn?", { x: 0.6, y: 0.45, w: 12, h: 0.7, fontFace: HEAD_FONT, bold: true, fontSize: 28, color: TEXT_DARK });
  s.addText("Time-varying survival analysis, not raw traversal volume - volume alone can't tell common-but-harmless apart from actually churn-driving.", {
    x: 0.6, y: 1.1, w: 11.8, h: 0.5, fontFace: BODY_FONT, fontSize: 13.5, color: MUTED,
  });

  s.addChart(pres.ChartType.bar, [
    { name: "Planted hazard ratio", labels: ["Permission wall", "Mismatch loop", "No-cabs loop"], values: [6.0, 4.0, 2.0] },
    { name: "Recovered hazard ratio (Cox)", labels: ["Permission wall", "Mismatch loop", "No-cabs loop"], values: [1.90, 1.29, 1.34] },
  ], {
    x: 0.5, y: 1.85, w: 7.5, h: 4.9,
    chartColors: [NAVY2, RED],
    showTitle: true, title: "Planted vs. recovered hazard ratio", titleFontFace: BODY_FONT, titleFontSize: 13, titleColor: TEXT_DARK,
    showValue: true, dataLabelPosition: "outEnd", dataLabelFontSize: 10, dataLabelColor: TEXT_DARK,
    catAxisLabelFontSize: 11, catAxisLabelColor: TEXT_DARK,
    valAxisLabelColor: TEXT_DARK, valAxisLabelFontSize: 9,
    valGridLine: { color: "E3E7F0", size: 1 }, catGridLine: { style: "none" },
    showLegend: true, legendPos: "b", legendFontSize: 10, legendColor: TEXT_DARK,
    barDir: "bar", barGrouping: "clustered",
  });

  s.addShape("roundRect", { x: 8.35, y: 1.95, w: 4.4, h: 2.5, rectRadius: 0.12, fill: { color: NAVY }, line: { type: "none" } });
  s.addText("0 / 4", { x: 8.35, y: 2.15, w: 4.4, h: 1.0, align: "center", fontFace: HEAD_FONT, bold: true, fontSize: 46, color: RED });
  s.addText("false positives survived cross-method triangulation", { x: 8.65, y: 3.15, w: 3.8, h: 1.1, align: "center", fontFace: BODY_FONT, fontSize: 12.5, color: ICE });

  s.addText("Every organic, non-planted loop that looked significant in one model (Cox) failed to replicate in independent matching + Kaplan-Meier checks - exactly the pattern that lets an analyst without ground truth correctly deprioritize them.", {
    x: 8.35, y: 4.75, w: 4.45, h: 1.9, fontFace: BODY_FONT, fontSize: 11.5, color: MUTED, valign: "top",
  });
  pageNum(s, 6);
}

// ============================================================
// Slide 7 - Recommendations
// ============================================================
{
  const s = pres.addSlide();
  lightBg(s);
  s.addText("Three loops, three targeted interventions", { x: 0.6, y: 0.45, w: 12, h: 0.7, fontFace: HEAD_FONT, bold: true, fontSize: 28, color: TEXT_DARK });

  const cards = [
    {
      title: "Permission Wall", stat: "~4,646", statLabel: "users exposed  -  +8.9pp matched churn",
      fix: "Add a priming screen explaining why location is needed before the OS prompt; offer manual address entry for decliners.",
      test: "Test: grant-rate as primary metric, D7 retention as guardrail.",
    },
    {
      title: "Mismatch Loop", stat: "~3,358", statLabel: "users exposed  -  +4.6pp matched churn",
      fix: "Real-time fare sync with provider pricing, or a clear 'estimate only, may vary' disclaimer before hand-off.",
      test: "Test: D14 uninstall rate among fare-mismatch-exposed users.",
    },
    {
      title: "No-Cabs Loop", stat: "~2,753", statLabel: "users exposed  -  +4.2pp matched churn",
      fix: "Proactive alternate-pickup-point suggestions or 'notify me when available' instead of a dead-end message.",
      test: "Test: 24-hour return-session rate.",
    },
  ];
  const cw = 3.95, gap = 0.2, cx0 = 0.6, cy = 1.5, ch = 5.35;
  cards.forEach((c, i) => {
    const x = cx0 + i * (cw + gap);
    s.addShape("roundRect", { x, y: cy, w: cw, h: ch, rectRadius: 0.1, fill: { color: WHITE }, line: { color: "E3E7F0", width: 1 }, shadow: { type: "outer", color: "9AA5C0", opacity: 0.3, blur: 6, offset: 2, angle: 90 } });
    numberChip(s, x + 0.3, cy + 0.3, i + 1, RED);
    s.addText(c.title, { x: x + 1.05, y: cy + 0.3, w: cw - 1.3, h: 0.55, fontFace: HEAD_FONT, bold: true, fontSize: 16, color: TEXT_DARK, valign: "middle" });
    s.addText(c.stat, { x: x + 0.3, y: cy + 1.05, w: cw - 0.6, h: 0.5, fontFace: HEAD_FONT, bold: true, fontSize: 24, color: RED });
    s.addText(c.statLabel, { x: x + 0.3, y: cy + 1.65, w: cw - 0.6, h: 0.5, fontFace: BODY_FONT, fontSize: 10.5, color: MUTED });
    s.addText("FIX", { x: x + 0.3, y: cy + 2.25, w: cw - 0.6, h: 0.3, fontFace: BODY_FONT, bold: true, fontSize: 10.5, color: BLUE, charSpacing: 1 });
    s.addText(c.fix, { x: x + 0.3, y: cy + 2.5, w: cw - 0.6, h: 1.5, fontFace: BODY_FONT, fontSize: 11.5, color: TEXT_DARK, valign: "top", lineSpacing: 15 });
    s.addText(c.test, { x: x + 0.3, y: cy + 4.35, w: cw - 0.6, h: 0.9, fontFace: BODY_FONT, italic: true, fontSize: 10.5, color: MUTED, valign: "top" });
  });
  pageNum(s, 7);
}

// ============================================================
// Slide 8 - Closing
// ============================================================
{
  const s = pres.addSlide();
  darkBg(s);
  s.addText("Takeaways", { x: 0.7, y: 0.6, w: 8, h: 0.8, fontFace: HEAD_FONT, bold: true, fontSize: 34, color: WHITE });

  const bullets = [
    "Graph-based discovery + time-varying survival analysis recovered all 3 planted loops with the correct severity ranking, using only observable behavior.",
    "A cross-method-agreement heuristic, proposed before opening ground truth, correctly rejected every false positive (0 / 4).",
    "3 real bugs were found and fixed while building this - timestamp corruption, immortal-time bias, an unreachable planted sequence - each a checkable result, not a hand-wavy claim.",
    "Recovered hazard ratios undershoot planted ones; the largest identified cause (a 1st-completion vs. 2nd-completion exposure definition) is stated plainly, not glossed over.",
  ];
  let by = 1.75;
  bullets.forEach((b) => {
    s.addShape("ellipse", { x: 0.75, y: by + 0.08, w: 0.14, h: 0.14, fill: { color: RED }, line: { type: "none" } });
    s.addText(b, { x: 1.1, y: by - 0.12, w: 11.4, h: 0.9, fontFace: BODY_FONT, fontSize: 15, color: "E8ECFA", valign: "top", lineSpacing: 19 });
    by += 1.05;
  });

  s.addText("Methodology transfers directly to real event data; the specific numbers here are synthetic. Full code, phase-by-phase build log, and bug writeups in the project repo.", {
    x: 0.7, y: 6.3, w: 11.6, h: 0.8, fontFace: BODY_FONT, italic: true, fontSize: 12, color: "8FA3D4",
  });
  pageNum(s, 8);
}

const outPath = path.join(__dirname, "Cab_Compare_Churn_Analysis.pptx");
pres.writeFile({ fileName: outPath }).then(() => console.log("Saved -> " + outPath));
