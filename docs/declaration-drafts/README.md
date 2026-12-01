# Declaration drafts (01/12/2026)

Drafts for Ιατρικό Αρχείο, who own the «Δήλωση για καταβολή των εξόδων νοσηλείας των επί
πληρωμή ασθενών». The live forms are in `seed/declarations/`. The corrected English is live. The Arabic is live too since 01/12/2026, **marked as a
draft** (red header on the form, «ΣΧΕΔΙΟ» on every button), as `seed/declarations/ar.pdf`.

| File | What it is |
|---|---|
| `en-corrected-01-12-2026.pdf` | **In use since 01/12/2026** as `seed/declarations/en.pdf` (approved as a valid correction). |
| (was `en-corrected-DRAFT.pdf`) | ΔΚΔ-ΕΝ-010.ΑΑ-04 with the line left in Greek («Όνομα συνοδού:») replaced by «Escort’s Name:». The Greek is covered, not removed, so it is still in the PDF's text layer: the permanent fix is in Ιατρικό Αρχείο's source Word file. |
| `ar-DRAFT.docx` | Arabic translation of the English form, same structure and header. Code and date left blank (`ΔΚΔ-ΕΝ-0__.ΑΑ-01`) for Ιατρικό Αρχείο to assign. Marked ΣΧΕΔΙΟ / DRAFT in the page header. |
| `ar-DRAFT-preview.pdf` | The same, rendered for viewing. |
| `build_ar.js` | Rebuilds the Arabic docx (`node build_ar.js out.docx logo.png`). |

Before either is used with a patient:
1. A qualified Arabic translator checks the Arabic text (it is a legal undertaking to pay).
2. Ιατρικό Αρχείο issues them under their document control (code, date, approval).
3. Then they go into `seed/declarations/` (`ar.pdf`, replacing `en.pdf`), Arabic is added to
   `DECLARATION_LANGUAGES` in `taep.py`, and its blanks are measured into
   `DECLARATION_FIELDS` so the filled-in version works. The tool's test checks the
   positions against the form.
