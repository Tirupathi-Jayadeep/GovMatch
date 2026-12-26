"""Post-specific receipts recovered from the full SSC board, 22 December 2026."""

BASE = "https://ssc.gov.in/api/attachment/uploads/masterData/NoticeBoards/"
EAST = {
    "ER11126": "HH", "ER11326": "HH", "ER11526": "D, HH. OH revised to OL, BL, AAV, CP, LC, Dw",
    "ER12726": "D, HH. OH includes OL, LC, Dw, AAV. Others include MD, MI, ASD-M, SLD",
    "ER13026": "D, HH", "ER13126": "D, HH", "ER13626": "D, HH", "ER13926": "D, HH",
    "ER14026": "D, HH", "ER14326": "D, HH", "ER14426": "HH", "ER14526": "HH",
}


def apply_reviewed_updates(index):
    """Called only after authenticating the original cycle snapshot against its pin."""
    def update(code, kind, board_id, filename, digest, page, note):
        row = index[code]
        if row["cycle"] != "Phase-XIV/2026" or row["code"] != code or "revision" in row:
            raise ValueError("Unexpected revision target")
        row["revision"] = {"kind": kind, "note": note, "board_id": board_id}
        key = "cancellation" if kind == "cancelled" else "corrigendum"
        row["evidence"][key] = {
            "path": BASE + filename, "sha256": digest, "page": page, "checked_on": "2026-12-22",
        }
        if kind == "cancelled":
            row["status"] = "cancelled"
            if row["directory_listed"]:
                row["conflicts"].append("portal_active_despite_cancellation")

    update("MP10826", "cancelled", "v34crph8j7zsjlnft4wcz",
           "MP10826%20Cancellation%20Notice_14072026.pdf",
           "936a129518aa45efbf860b6dcb202ef330a1e1f94fdeae45371ee1ec3f1bc3d5", 1,
           "CGHS Ayurvedic Pharmacist recruitment cancelled for administrative reasons.")
    update("MP11626", "pay", "15d28i7odqc2qpx2uj4pw",
           "RHQ_2026_MP11626%20Corringendum_14072026.pdf",
           "421cf08612966c2eafb39192713c3c7a4f5a9038f40bba97b691a196a9e89e0c", 1,
           "ECG Technician (Junior) pay level corrected from 5 to 4.")
    for number in range(115, 145):
        update(f"NE{number}26", "scoring", "0feehyaw4pazjvbuah6a5",
               "corrigendum_20072026.pdf",
               "9de03a6b98ea75f13a877e9100c615913d827b31418a59a0420d241d1e7825ca", 2,
               "NCIC or CITS may earn 20 of 200 marks subject to department verification. "
               "This amendment establishes no new minimum qualification.")
    for code, revision in EAST.items():
        update(code, "disability_suitability", "zv088rjn05yc2exsjnngn",
               "corrigendum_27042026.pdf",
               "f6110b9d09e0d1f8f1574a632b5e640e85e5ab975534c089cea0cf760e2ee191",
               2 if code in {"ER14426", "ER14526"} else 1,
               "Revised hearing suitability includes " + revision + ". Verify the complete table.")
    update("NE10526", "disability_suitability", "wgsyhv4b0rg6ytoksq2yi",
           "corrigendum_23042026.pdf",
           "e35b2c9670eef6a6a18510499a70ff56e0b9f5ce42029392051756ca214eed07", 1,
           "Laboratory Attendant suitability revised in all four columns. "
           "Use the corrected table and confirm applicable disability codes.")
