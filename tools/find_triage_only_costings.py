# -*- coding: utf-8 -*-
"""
Lists costings priced as triage alone in the categories without extra charges.

From 05/11/2026, when the «Ενημέρωση υπηρεσιών» button was removed and the services
started arriving with Υπολογισμός, until the fix of 30/11/2026, the costing screen for
the categories WITHOUT extra charges (everything except 600, 602, 640) did not send the
services the clerk had picked. Every such costing was priced as triage alone
(Παναγιώτα Έλληνα, 24/11 and 30/11/2026: «μου βγάζει 10 ευρώ μόνο για διαλογή»).

This lists the calculated or finalised costings in those categories that have no
services recorded, so they can be reviewed and, where services were in fact given,
corrected through «Αναθεώρηση». A costing with no services is not necessarily wrong: a
patient seen at triage only is priced exactly this way. Read-only; changes nothing.

    sudo -u finance python3 /opt/finance/find_triage_only_costings.py /opt/finance/finance.db
"""
import os
import sqlite3
import sys

QUERY = """
    SELECT e.id, e.entity_code, e.status, e.costing_number, e.episode_number,
           e.examination_at, c.code_new AS category, r.total_cost
      FROM taep_episode e
      JOIN taep_financial_category c ON c.id = e.financial_category_id
      LEFT JOIN taep_costing_result r ON r.episode_id = e.id
     WHERE c.tariff_applies = 0
       AND e.status IN ('CALCULATED', 'FINALISED')
       AND COALESCE(e.updated_at, e.created_at) >= ?
       AND NOT EXISTS (SELECT 1 FROM taep_episode_service s WHERE s.episode_id = e.id)
     ORDER BY e.entity_code, e.examination_at
"""
SINCE = "2026-11-05"


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 1
    path = argv[0]
    if not os.path.exists(path):
        raise SystemExit("Δεν βρέθηκε: %s" % path)
    conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=30)
    conn.row_factory = lambda cursor, row: {
        col[0]: row[i] for i, col in enumerate(cursor.description)}
    rows = conn.execute(QUERY, (SINCE,)).fetchall()
    conn.close()
    if not rows:
        print("Καμία κοστολόγηση χωρίς υπηρεσίες από %s." % SINCE)
        return 0
    print("%-6s %-11s %-16s %-14s %-17s %-5s %8s"
          % ("Νοσ.", "Κατάσταση", "Αρ. κοστολόγησης", "Επεισόδιο", "Εξέταση", "Κατ.",
             "Σύνολο"))
    for r in rows:
        print("%-6s %-11s %-16s %-14s %-17s %-5s %8s"
              % (r["entity_code"], r["status"], r["costing_number"] or "—",
                 (r["episode_number"] or "—")[:14], str(r["examination_at"] or "")[:16],
                 r["category"], r["total_cost"] if r["total_cost"] is not None else "—"))
    finalised = sum(1 for r in rows if r["status"] == "FINALISED")
    print("\nΣύνολο: %d κοστολογήσεις χωρίς υπηρεσίες (%d οριστικοποιημένες)."
          % (len(rows), finalised))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
