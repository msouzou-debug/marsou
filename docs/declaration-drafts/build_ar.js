// DRAFT Arabic version of «Δήλωση για καταβολή των εξόδων νοσηλείας των επί πληρωμή
// ασθενών», translated from the approved English ΔΚΔ-ΕΝ-010.ΑΑ-04 (10/06/2025).
// For Ιατρικό Αρχείο to review, have checked by a qualified translator, and issue.
const fs = require('fs');
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType,
  BorderStyle, AlignmentType, ImageRun, Header, VerticalAlign, ShadingType,
} = require('docx');

const FONT = 'Arial';
const W = 9638;
const ar = (text, o = {}) => new TextRun({ text, font: { name: FONT, cs: FONT }, size: o.size || 22,
  sizeComplexScript: o.size || 22, bold: o.bold, boldComplexScript: o.bold, rightToLeft: true,
  underline: o.underline ? {} : undefined, color: o.color });
const lat = (text, o = {}) => new TextRun({ text, font: FONT, size: o.size || 18, bold: o.bold });
const p = (runs, o = {}) => new Paragraph({
  bidirectional: o.ltr ? false : true,
  alignment: o.align || (o.ltr ? AlignmentType.LEFT : AlignmentType.BOTH),
  spacing: { before: o.before || 0, after: o.after === undefined ? 100 : o.after, line: o.line || 300 },
  children: Array.isArray(runs) ? runs : [runs],
});
const thin = { style: BorderStyle.SINGLE, size: 4, color: '000000' };
const all = { top: thin, bottom: thin, left: thin, right: thin };
const cell = (children, width, o = {}) => new TableCell({
  children, width: { size: width, type: WidthType.DXA }, borders: all,
  verticalAlign: VerticalAlign.CENTER, rowSpan: o.rowSpan, columnSpan: o.columnSpan,
  shading: o.fill ? { type: ShadingType.CLEAR, color: 'auto', fill: o.fill } : undefined,
  margins: { top: 40, bottom: 40, left: 80, right: 80 },
});
const c = (t, o = {}) => p([lat(t, o)], { ltr: true, align: AlignmentType.CENTER, after: 0, line: 240 });

const logo = fs.readFileSync(process.argv[3]);
// Header block as on every translated version: Greek labels, the form's own data.
const header = new Table({
  width: { size: W, type: WidthType.DXA }, columnWidths: [1900, 2580, 2580, 2578],
  rows: [
    new TableRow({ children: [
      cell([new Paragraph({ alignment: AlignmentType.CENTER, children: [
        new ImageRun({ type: 'png', data: logo, transformation: { width: 82, height: 69 } })] })],
        1900, { rowSpan: 3 }),
      cell([c('Κωδικός', { bold: true })], 2580, { fill: 'EEEEEE' }),
      cell([c('Ημερομηνία', { bold: true })], 2580, { fill: 'EEEEEE' }),
      cell([c('Έγκριση', { bold: true })], 2578, { fill: 'EEEEEE' })] }),
    new TableRow({ children: [
      cell([c('ΔΚΔ-ΕΝ-0__.ΑΑ-01')], 2580),
      cell([c('__/__/____')], 2580),
      cell([c('Γενικός Εκτελεστικός Διευθυντής')], 2578)] }),
    new TableRow({ children: [
      cell([p([ar('إقرار بتسديد نفقات الاستشفاء للمرضى الذين يدفعون على نفقتهم الخاصة', { size: 18 })],
              { align: AlignmentType.CENTER, after: 0, line: 240 })], 5160, { columnSpan: 2 }),
      cell([c('Ιδιοκτήτης Εγγράφου', { bold: true }), c('Ιατρικό Αρχείο')], 2578)] }),
  ],
});

const official = new Table({
  width: { size: 3600, type: WidthType.DXA }, columnWidths: [3600], alignment: AlignmentType.LEFT,
  rows: [new TableRow({ children: [cell([
    p([ar('للاستخدام الرسمي فقط', { bold: true, size: 20 })], { align: AlignmentType.CENTER, after: 40 }),
    p([ar('رقم الملف: ……………………', { size: 20 })], { after: 40 }),
    p([ar('رقم الحالة: ……………………', { size: 20 })], { after: 0 }),
  ], 3600)] })],
});

const doc = new Document({
  styles: { default: { document: { run: { font: FONT, size: 22 } } } },
  sections: [{
    properties: { page: { margin: { top: 850, bottom: 850, left: 1134, right: 1134 } } },
    headers: { default: new Header({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [new TextRun({ text: 'ΣΧΕΔΙΟ / DRAFT — προς έλεγχο από πιστοποιημένο μεταφραστή και έγκριση από το Ιατρικό Αρχείο',
        font: FONT, size: 16, color: 'B00020', bold: true })] })] }) },
    children: [
      header,
      p([ar('إقرار بتسديد نفقات الاستشفاء للمرضى الذين يدفعون على نفقتهم الخاصة', { bold: true, underline: true, size: 24 })],
        { align: AlignmentType.CENTER, before: 200, after: 160 }),
      official,
      p([ar('أنا الموقّع أدناه ………………………………………………، حامل بطاقة الهوية / بطاقة تسجيل الأجانب (ARC) رقم: ………………………، أتعهّد بتحمّل مسؤولية دفع جميع الرسوم المستحقة الناتجة عن الرعاية الطبية المقدَّمة لي أو للسيد / السيدة / الآنسة ………………………………………… حامل بطاقة الهوية / بطاقة تسجيل الأجانب (ARC) رقم: ……………………… في مستشفى / مديرية ………………………………، وذلك عند تقديم الفاتورة ذات الصلة الصادرة عن قسم حسابات المرضى في مستشفى / مديرية ……………………………….')],
        { before: 200, after: 160, line: 360 }),
      p([ar('تُستوفى دفعة مقدَّمة عن خدمات الرعاية الصحية على النحو التالي:')], { after: 60 }),
      p([ar('أ) '), ar('500.00 يورو', { bold: true }), ar(' للرعاية الداخلية (الاستشفاء)، و')], { after: 40 }),
      p([ar('ب) '), ar('100.00 يورو', { bold: true }), ar(' للرعاية في قسم الحوادث والطوارئ.')], { after: 160 }),
      p([ar('وفقاً لقائمة أسعار خدمات منظمة خدمات الصحة الحكومية (OKYpY)، تستند فوترة خدمات الرعاية الصحية المقدَّمة أثناء الاستشفاء إلى نظام المجموعات المرتبطة بالتشخيص (DRG).')], { after: 160 }),
      p([ar('رسوم إضافية بناءً على طلب المريض:')], { after: 60 }),
      p([ar('أ) '), ar('160.00 يورو', { bold: true }), ar(' يومياً للإقامة من الدرجة الأولى (غرفة مفردة)')], { after: 40 }),
      p([ar('ب) '), ar('140.00 يورو', { bold: true }), ar(' يومياً للإقامة من الدرجة الثانية (غرفة مزدوجة)')], { after: 160 }),
      p([ar('يجب تسديد المبلغ الإجمالي للاستشفاء، بعد خصم الدفعة المقدَّمة، إمّا عند الخروج من المستشفى أو في غضون خمسة عشر (15) يوم عمل من تاريخ الخروج. وفي حال عدم السداد ستُتَّخذ الإجراءات القانونية.')], { after: 240 }),
      p([ar('اسم المريض: ……………………………………………………………………………………')], { after: 120 }),
      p([ar('العنوان: …………………………………………………………………………………………')], { after: 120 }),
      p([ar('الهاتف / الجوّال: ………………………   البريد الإلكتروني: …………………………………')], { after: 120 }),
      p([ar('اسم المرافق: …………………………………………………………………………………')], { after: 120 }),
      p([ar('العنوان: …………………………………………………………………………………………')], { after: 120 }),
      p([ar('الهاتف / الجوّال: ………………………   البريد الإلكتروني: …………………………………')], { after: 120 }),
      p([ar('التاريخ: …………/………../……….                         التوقيع: …………………………………')], { after: 240 }),
      p([ar('تلتزم منظمة خدمات الصحة الحكومية (OKYpY) باللائحة العامة لحماية البيانات (لائحة الاتحاد الأوروبي رقم 679 لسنة 2016) وبقانون حماية الأشخاص الطبيعيين فيما يتعلق بمعالجة البيانات الشخصية وحرية تداول هذه البيانات (القانون رقم 125(I) لسنة 2018). وعليه، ستُستخدم البيانات التي تقدّمونها حصراً للغرض الذي قُدِّمت من أجله. يحقّ لكم الاطلاع على بياناتكم وتصحيحها وحذفها، أو طلب تقييد معالجة معيّنة. لن ننقل بياناتكم الشخصية إلى أطراف ثالثة ولن نستخدمها لأي غرض آخر. لمزيد من المعلومات حول الممارسات التي تتّبعها منظمة OKYpY في معالجة البيانات الشخصية، يُرجى الاطلاع على سياسات الخصوصية الخاصة بها على الرابط التالي: www.shso.org.cy', { size: 16 })],
        { line: 260 }),
    ],
  }],
});
Packer.toBuffer(doc).then(b => { fs.writeFileSync(process.argv[2], b); console.log('written'); });
