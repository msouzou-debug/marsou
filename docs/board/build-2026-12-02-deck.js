// eCapital board slides, ΟΚΥπΥ brand: what it does, Phase 1 and 2, timeline (from the rollout plan of 02/12/2026).
const pptxgen = require("pptxgenjs");
const React = require("react");
const { renderToStaticMarkup } = require("react-dom/server");
const sharp = require("sharp");
const md = require("react-icons/md");
const path = require("path");

const SKILLS = "/root/.claude/skills/synced/0c67c4d7-e3ad-4f60-8dbc-7a7f198acac8_453ce857-9d2d-4a99-9355-5a899ff4599f";
const LOGO = path.join(SKILLS, "okypy-brand-guidelines/assets/logo/okypy_logo_full.png");
const APPLY = path.join(SKILLS, "pptx/scripts/apply_theme.js");
const OUT = process.argv[2] || "eCapital-ΔΣ.pptx";
const DATE = "02/12/2026";

const HEX = { green: "8BC53F", blue: "069FEC", blueLogo: "25A3DC", deep: "1B75BB", grey: "58595B", light: "EAEAEA", white: "FFFFFF" };
const THEME = {
  name: "ΟΚΥπΥ",
  headFontFace: "Arial",
  bodyFontFace: "Arial",
  colors: {
    dk1: HEX.grey, lt1: HEX.white, dk2: HEX.deep, lt2: HEX.light,
    accent1: HEX.blue, accent2: HEX.green, accent3: HEX.deep, accent4: HEX.blueLogo,
    accent5: "7FCFF5", accent6: "C5E29F", hlink: HEX.deep, folHlink: HEX.deep,
  },
};

async function icon(name, color, size = 256) {
  const svg = renderToStaticMarkup(React.createElement(md[name], { color: "#" + color, size }));
  const png = await sharp(Buffer.from(svg)).resize(size, size).png().toBuffer();
  return "image/png;base64," + png.toString("base64");
}

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  pres.author = "ΟΚΥπΥ";
  pres.title = "eCapital: τι κάνει και πώς ξεκινά";
  const C = pres.SchemeColor;
  const W = 13.333;

  pres.defineSlideMaster({
    title: "CONTENT",
    background: { color: C.background1 },
    objects: [
      { rect: { x: 0, y: 7.2, w: W, h: 0.3, fill: { color: C.accent1 }, line: { color: C.accent1 } } },
      { image: { path: LOGO, x: (W - 0.72) / 2, y: 6.72, w: 0.72, h: 0.45 } },
      { text: { text: DATE, options: { x: 0.6, y: 6.8, w: 2, h: 0.3, fontSize: 10, color: C.text1, margin: 0 } } },
      { placeholder: { options: { name: "title", type: "title", x: 0.6, y: 0.35, w: 12.1, h: 0.7, fontSize: 32, bold: true, color: C.text2, align: "left", valign: "middle", margin: 0 }, text: "" } },
      { placeholder: { options: { name: "subtitle", type: "body", x: 0.6, y: 1.05, w: 12.1, h: 0.45, fontSize: 16, italic: true, color: C.text1, align: "left", valign: "top", margin: 0 }, text: "" } },
    ],
    slideNumber: { x: 12.23, y: 6.8, w: 0.5, h: 0.3, fontSize: 10, color: C.text1, align: "right" },
  });

  // ------------------------------------------------------------ slide 1 --
  pres.addSection({ title: "Σήμερα" });
  const s1 = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Σήμερα" });
  s1.addText("Τι κάνει σήμερα το eCapital", { placeholder: "title" });
  s1.addText("Ένα μητρώο για τα κεφαλαιουχικά έργα, τις συμβάσεις, τα πάγια και τη συντήρηση όλων των Μονάδων", { placeholder: "subtitle" });

  const stats = [
    ["12", "Μονάδες σε ένα μητρώο", "MdLocalHospital"],
    ["9", "ρόλοι χρηστών, ο καθένας με τα δικαιώματά του", "MdGroups"],
    ["46", "οθόνες, σε ελληνικά και αγγλικά", "MdDashboard"],
    ["7", "αναφορές σε Excel και PDF", "MdAssessment"],
  ];
  const sw = 2.9, sg = 0.167, sy = 1.7, sh = 0.95;
  for (let i = 0; i < stats.length; i++) {
    const [n, label, ic] = stats[i];
    const x = 0.6 + i * (sw + sg);
    s1.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: sy, w: sw, h: sh, rectRadius: 0.08, fill: { color: C.background2 }, line: { color: C.background2 }, objectName: `stat-${i + 1}` });
    s1.addImage({ data: await icon(ic, HEX.deep), x: x + 0.2, y: sy + 0.27, w: 0.42, h: 0.42 });
    s1.addText(n, { x: x + 0.75, y: sy + 0.08, w: 0.95, h: 0.8, fontSize: 40, bold: true, color: C.text2, valign: "middle", margin: 0, isTextBox: true });
    s1.addText(label, { x: x + 1.62, y: sy + 0.1, w: sw - 1.72, h: 0.75, fontSize: 12, color: C.text1, valign: "middle", margin: 0, isTextBox: true });
  }

  const modules = [
    ["Έργα", "Φάσεις, ορόσημα, κίνδυνοι, εγκεκριμένος προϋπολογισμός", "MdApartment", HEX.blue],
    ["Συμβάσεις", "Τροποποιήσεις, πιστοποιήσεις πληρωμής, ρήτρες, αξιώσεις", "MdHandshake", HEX.green],
    ["Κόστος", "Δεσμεύσεις και πληρωμές από SAP, ΦΠΑ, ταμειακή ροή", "MdEuro", HEX.deep],
    ["Άδειες εργασίας", "Διακοπές λειτουργίας, ICRA, κλινική και τεχνική έγκριση", "MdHealthAndSafety", HEX.green],
    ["Πάγια", "Μητρώο εξοπλισμού με ετικέτα QR, έγγραφα, κατάσταση", "MdQrCode2", HEX.deep],
    ["Συντήρηση", "Εντολές εργασίας με χρόνους SLA, προληπτικό πρόγραμμα", "MdBuild", HEX.blue],
  ];
  const cw = 3.92, cg = 0.17, ch = 1.38, cy0 = 2.85, rg = 0.17;
  for (let i = 0; i < modules.length; i++) {
    const [name, desc, ic, col] = modules[i];
    const x = 0.6 + (i % 3) * (cw + cg);
    const y = cy0 + Math.floor(i / 3) * (ch + rg);
    s1.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: cw, h: ch, rectRadius: 0.08, fill: { color: C.background1 }, line: { color: C.background2, width: 1.25 }, shadow: { type: "outer", color: "B0B0B0", blur: 6, offset: 2, angle: 90, opacity: 0.35 }, objectName: `module-${i + 1}` });
    s1.addShape(pres.shapes.OVAL, { x: x + 0.22, y: y + 0.3, w: 0.78, h: 0.78, fill: { color: col }, line: { color: col } });
    s1.addImage({ data: await icon(ic, HEX.white), x: x + 0.39, y: y + 0.47, w: 0.44, h: 0.44 });
    s1.addText(name, { x: x + 1.18, y: y + 0.18, w: cw - 1.35, h: 0.42, fontSize: 18, bold: true, color: C.text2, valign: "middle", margin: 0, isTextBox: true });
    s1.addText(desc, { x: x + 1.18, y: y + 0.6, w: cw - 1.35, h: 0.66, fontSize: 12, color: C.text1, valign: "top", margin: 0, isTextBox: true });
  }

  // Connections strip
  const ly = 5.98;
  s1.addText("Συνδέεται με", { x: 0.6, y: ly, w: 1.6, h: 0.5, fontSize: 12, bold: true, color: C.text1, valign: "middle", margin: 0, isTextBox: true });
  const links = [
    ["eFinance", "συμβάσεις, τιμολόγια, προμηθευτές", "MdSyncAlt"],
    ["eArchive", "πρωτόκολλο εγγράφων", "MdArchive"],
    ["SAP", "αρχεία κόστους", "MdUploadFile"],
    ["Outlook", "αλληλογραφία αναδόχων", "MdMail"],
  ];
  const lw = 2.55, lg = 0.13;
  for (let i = 0; i < links.length; i++) {
    const [n, d, ic] = links[i];
    const x = 2.2 + i * (lw + lg);
    s1.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y: ly, w: lw, h: 0.5, rectRadius: 0.25, fill: { color: C.background2 }, line: { color: C.background2 }, objectName: `link-${i + 1}` });
    s1.addImage({ data: await icon(ic, HEX.deep), x: x + 0.14, y: ly + 0.11, w: 0.28, h: 0.28 });
    s1.addText([
      { text: n + "  ", options: { bold: true, color: C.text2 } },
      { text: d, options: { color: C.text1 } },
    ], { x: x + 0.5, y: ly, w: lw - 0.58, h: 0.5, fontSize: 10.5, valign: "middle", margin: 0, isTextBox: true });
  }
  s1.addNotes("Το eCapital είναι ήδη σε λειτουργία στο ecapital.shso.online. Κρατά σε ένα σημείο ό,τι αφορά τα κεφαλαιουχικά έργα και τη συντήρηση των δώδεκα Μονάδων: από την ιδέα και τον προϋπολογισμό ενός έργου μέχρι τη σύμβαση, την πληρωμή, τον εξοπλισμό που παραδίδεται και τη συντήρησή του. Δεν αντικαθιστά το SAP ούτε το eFinance· παίρνει από αυτά τα στοιχεία κόστους και προμηθευτών και στέλνει τα έγγραφα στο eArchive.");

  // ------------------------------------------------------------ slide 2 --
  pres.addSection({ title: "Φάσεις" });
  const s2 = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Φάσεις" });
  s2.addText("Πώς ξεκινάμε: Φάση 1 και Φάση 2", { placeholder: "title" });
  s2.addText("Όλες οι λειτουργίες είναι ήδη έτοιμες. Οι φάσεις ορίζουν τη σειρά εκπαίδευσης και χρήσης.", { placeholder: "subtitle" });

  const phases = [
    {
      tag: "ΦΑΣΗ 1", head: "Από την πρώτη ημέρα", sub: "Το βασικό μητρώο: έργα, συμβάσεις, χρήμα, συντήρηση", col: HEX.green, x: 0.6,
      items: [
        ["Έργα και προϋπολογισμός", "MdApartment"],
        ["Κόστος και εισαγωγή από SAP", "MdEuro"],
        ["Χρονοδιάγραμμα και ορόσημα", "MdEvent"],
        ["Συμβάσεις, τροποποιήσεις, πιστοποιήσεις", "MdHandshake"],
        ["Προθεσμίες, ρήτρες, αξιώσεις", "MdGavel"],
        ["Εντολές εργασίας, προληπτική συντήρηση", "MdBuild"],
        ["Χρήστες και ρόλοι", "MdGroups"],
      ],
    },
    {
      tag: "ΦΑΣΗ 2", head: "Όταν λειτουργεί το μητρώο", sub: "Εργοτάξιο, πάγια, ασφάλεια ασθενών, έλεγχος", col: HEX.blue, x: 6.95,
      items: [
        ["Αιτήματα διευκρίνισης, οδηγίες εργοταξίου", "MdQuestionAnswer"],
        ["Ελλείψεις, κίνδυνοι και θέματα", "MdReportProblem"],
        ["Άδειες εργασίας, ICRA, εγκρίσεις, ημερολόγιο", "MdHealthAndSafety"],
        ["Πάγια και ετικέτες QR", "MdQrCode2"],
        ["Δεδουλευμένα", "MdAccountBalance"],
        ["Εκκρεμότητες συντήρησης", "MdPendingActions"],
        ["Αξιολόγηση αναδόχων", "MdStarHalf"],
        ["Αναφορές και πρόβλεψη αντικαταστάσεων", "MdInsights"],
      ],
    },
  ];
  const pw = 5.78, py = 1.7, ph = 4.85;
  for (const p of phases) {
    s2.addShape(pres.shapes.RECTANGLE, { x: p.x, y: py, w: pw, h: ph, fill: { color: C.background1 }, line: { color: C.background2, width: 1.25 }, shadow: { type: "outer", color: "B0B0B0", blur: 6, offset: 2, angle: 90, opacity: 0.35 }, objectName: `phase-${p.tag}` });
    s2.addShape(pres.shapes.RECTANGLE, { x: p.x, y: py, w: pw, h: 1.05, fill: { color: p.col }, line: { color: p.col } });
    s2.addText(p.tag, { x: p.x + 0.3, y: py + 0.12, w: 1.6, h: 0.4, fontSize: 14, bold: true, color: C.background1, charSpacing: 2, valign: "middle", margin: 0, isTextBox: true });
    s2.addText(p.head, { x: p.x + 0.3, y: py + 0.5, w: pw - 0.6, h: 0.45, fontSize: 20, bold: true, color: C.background1, valign: "middle", margin: 0, isTextBox: true });
    s2.addText(p.sub, { x: p.x + 0.3, y: py + 1.15, w: pw - 0.6, h: 0.35, fontSize: 12, italic: true, color: C.text1, valign: "middle", margin: 0, isTextBox: true });
    const rowH = 0.4, ry0 = py + 1.58;
    for (let i = 0; i < p.items.length; i++) {
      const [txt, ic] = p.items[i];
      const y = ry0 + i * rowH;
      s2.addShape(pres.shapes.OVAL, { x: p.x + 0.3, y: y + 0.04, w: 0.32, h: 0.32, fill: { color: p.col }, line: { color: p.col } });
      s2.addImage({ data: await icon(ic, HEX.white), x: p.x + 0.36, y: y + 0.1, w: 0.2, h: 0.2 });
      s2.addText(txt, { x: p.x + 0.8, y, w: pw - 1.0, h: 0.4, fontSize: 14, color: C.text1, valign: "middle", margin: 0, isTextBox: true });
    }
  }
  // arrow between the phases
  s2.addShape(pres.shapes.RIGHT_ARROW, { x: 6.42, y: py + 2.15, w: 0.5, h: 0.5, fill: { color: C.text2 }, line: { color: C.text2 }, objectName: "phase-arrow" });
  s2.addNotes("Η Φάση 1 είναι ό,τι εκπαιδεύεται πριν από την έναρξη του πιλότου και χρησιμοποιείται από την πρώτη ημέρα: το μητρώο των έργων με τον προϋπολογισμό και το κόστος, οι συμβάσεις και οι πληρωμές, οι εντολές εργασίας και η προληπτική συντήρηση. Η Φάση 2 είναι ήδη διαθέσιμη στο σύστημα, αλλά η κάθε Μονάδα την ξεκινά όταν το βασικό μητρώο λειτουργεί κανονικά. Ο διαχωρισμός αποφασίστηκε στις 20/09/2026· τα πάγια με τις ετικέτες QR μεταφέρθηκαν στη Φάση 2 στις 02/12/2026. Οι εντολές εργασίας της Φάσης 1 καταχωρίζονται και χωρίς πάγιο.");

  // ------------------------------------------------------------ slide 3 --
  pres.addSection({ title: "Χρονοδιάγραμμα" });
  const s3 = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Χρονοδιάγραμμα" });
  s3.addText("Χρονοδιάγραμμα: πιλοτική το β΄ τρίμηνο 2027", { placeholder: "title" });
  s3.addText("Το εργαλείο είναι έτοιμο. Η έναρξη εξαρτάται από οκτώ προϋποθέσεις εκτός της ομάδας ανάπτυξης.", { placeholder: "subtitle" });
  // "Πρόταση" badge, top right
  s3.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 11.35, y: 0.5, w: 1.35, h: 0.4, rectRadius: 0.2, fill: { color: C.background2 }, line: { color: C.background2 }, objectName: "proposal-badge" });
  s3.addText("Πρόταση", { x: 11.35, y: 0.5, w: 1.35, h: 0.4, fontSize: 12, bold: true, color: C.text2, align: "center", valign: "middle", margin: 0, isTextBox: true });

  const stages = [
    ["Δεκ 2026 – Μαρ 2027", "Προϋποθέσεις από IT, SAP και eFinance", "MdChecklist", HEX.deep],
    ["Απρ 2027", "Φόρτωση του πραγματικού μητρώου έργων", "MdUploadFile", HEX.blueLogo],
    ["Μάι – Ιουν 2027", "Πιλοτική εφαρμογή σε ένα ή δύο νοσοκομεία", "MdLocalHospital", HEX.green],
    ["Μετά την πιλοτική", "Αξιολόγηση και επέκταση στις 12 Μονάδες", "MdHub", HEX.blue],
  ];
  const tx0 = 0.6, tw = 3.06, tgap = -0.05, ty = 2.12, th = 0.72;
  for (let i = 0; i < stages.length; i++) {
    const [when, what, ic, col] = stages[i];
    const x = tx0 + i * (tw + tgap);
    s3.addText(when, { x: x + 0.1, y: 1.68, w: tw - 0.2, h: 0.38, fontSize: 15, bold: true, color: C.text2, valign: "middle", margin: 0, isTextBox: true });
    s3.addShape(i === 0 ? pres.shapes.PENTAGON : pres.shapes.CHEVRON, { x, y: ty, w: tw, h: th, fill: { color: col }, line: { color: C.background1, width: 2 }, objectName: `stage-${i + 1}` });
    s3.addImage({ data: await icon(ic, HEX.white), x: x + (i === 0 ? 0.3 : 0.5), y: ty + 0.14, w: 0.44, h: 0.44 });
    s3.addText(String(i + 1), { x: x + (i === 0 ? 0.85 : 1.05), y: ty, w: 0.6, h: th, fontSize: 24, bold: true, color: C.background1, valign: "middle", margin: 0, isTextBox: true });
    s3.addText(what, { x: x + 0.1, y: 2.92, w: tw - 0.35, h: 0.6, fontSize: 13, color: C.text1, valign: "top", margin: 0, isTextBox: true });
  }

  // The two phases of slide 2, placed on the same axis
  const stageX = (i) => tx0 + i * (tw + tgap);
  const endX = tx0 + 4 * (tw + tgap) - 0.1;
  const bars = [
    ["Φάση 1: από την πρώτη ημέρα της πιλοτικής", stageX(2), "C5E29F", HEX.grey, 3.62],
    ["Φάση 2: ανά Μονάδα, όταν λειτουργεί το μητρώο", stageX(3), "B5E1F9", HEX.grey, 4.06],
  ];
  for (const [label, x, fill, , y] of bars) {
    s3.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: endX - x, h: 0.36, rectRadius: 0.18, fill: { color: fill }, line: { color: fill }, objectName: `bar-${label.slice(0, 6)}` });
  }
  s3.addText("Φάση 1: εκπαίδευση και χρήση από την πρώτη ημέρα της πιλοτικής", { x: stageX(2) + 0.2, y: 3.62, w: endX - stageX(2) - 0.3, h: 0.36, fontSize: 12, bold: true, color: C.text1, valign: "middle", margin: 0, isTextBox: true });
  s3.addText("Φάση 2: ανά Μονάδα", { x: stageX(3) + 0.2, y: 4.06, w: endX - stageX(3) - 0.3, h: 0.36, fontSize: 12, bold: true, color: C.text1, valign: "middle", margin: 0, isTextBox: true });

  // Dependencies
  s3.addText("Από τι εξαρτάται", { x: 0.6, y: 4.62, w: 4, h: 0.35, fontSize: 15, bold: true, color: C.text2, valign: "middle", margin: 0, isTextBox: true });
  const deps = [
    ["IT", "Active Directory, e-mail, αντίγραφα ασφαλείας, χώρος στον server", "MdDns", HEX.deep],
    ["SAP", "Κέντρα κόστους, κωδικοί, WBS, προμηθευτές, πάγια", "MdUploadFile", HEX.deep],
    ["eFinance", "Κατανομή ρόλων για συμβάσεις, τιμολόγια, προϋπολογισμό", "MdSyncAlt", HEX.deep],
    ["eArchive", "Κατάθεση εγγράφων με αριθμό πρωτοκόλλου", "MdArchive", HEX.deep],
    ["eMAP", "Σύνδεση με τις συμβάσεις μέσω του αριθμού σύμβασης", "MdLink", HEX.green],
    ["Τεχνικές Υπηρεσίες", "Μητρώο έργων, υπεύθυνη Μονάδα, επιλογή νοσοκομείων", "MdEngineering", HEX.green],
    ["Έλεγχος Λοιμώξεων", "Έγκριση αδειών διακοπής με ICRA", "MdHealthAndSafety", HEX.green],
    ["Εξωτερικοί συνεργάτες", "Έλεγχος ασφαλείας· ρήτρες στις συμβάσεις αναδόχων", "MdSecurity", HEX.green],
  ];
  const dw = 2.9, dg = 0.167, dh = 0.78, dy0 = 5.02, drg = 0.12;
  for (let i = 0; i < deps.length; i++) {
    const [name, desc, ic, col] = deps[i];
    const x = 0.6 + (i % 4) * (dw + dg);
    const y = dy0 + Math.floor(i / 4) * (dh + drg);
    s3.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w: dw, h: dh, rectRadius: 0.08, fill: { color: C.background2 }, line: { color: C.background2 }, objectName: `dep-${i + 1}` });
    s3.addShape(pres.shapes.OVAL, { x: x + 0.13, y: y + 0.17, w: 0.44, h: 0.44, fill: { color: col }, line: { color: col } });
    s3.addImage({ data: await icon(ic, HEX.white), x: x + 0.22, y: y + 0.26, w: 0.26, h: 0.26 });
    s3.addText(name, { x: x + 0.68, y: y + 0.06, w: dw - 0.76, h: 0.28, fontSize: 12, bold: true, color: C.text2, valign: "middle", margin: 0, isTextBox: true });
    s3.addText(desc, { x: x + 0.68, y: y + 0.33, w: dw - 0.76, h: 0.42, fontSize: 10, color: C.text1, valign: "top", margin: 0, isTextBox: true });
  }
  s3.addNotes("Το χρονοδιάγραμμα είναι πρόταση και προέρχεται από το σχέδιο υλοποίησης των εργαλείων αυτοματοποίησης. Το αρχικό πλάνο δράσης τοποθετούσε τη διαχείριση κεφαλαιουχικών έργων στο 2028· η πιλοτική εφαρμογή μπορεί να γίνει νωρίτερα, επειδή το εργαλείο έχει ήδη αναπτυχθεί. Η Φάση 1 ξεκινά με την πιλοτική εφαρμογή. Η Φάση 2 ξεκινά σε κάθε Μονάδα όταν το βασικό μητρώο λειτουργεί κανονικά. Ανοιχτά σημεία: ποια Μονάδα είναι υπεύθυνη, ποια νοσοκομεία μπαίνουν στην πιλοτική εφαρμογή, το εύρος της εργασίας των συμβούλων SAP και ο ανάδοχος του ελέγχου ασφαλείας. Η επέκταση στις δώδεκα Μονάδες αποφασίζεται μετά την αξιολόγηση της πιλοτικής.");

  await pres.writeFile({ fileName: OUT });
  const { applyTheme } = require(APPLY);
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
})().catch((e) => { console.error(e); process.exit(1); });
