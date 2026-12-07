# Northstar synthetic application demo — observed results (2026-10-29)

This is an invented company/site packet created for a local software demo. The fictional organization is Northstar Process Systems; the fictional site is Cedar Ridge Pilot Plant. Nothing here is an actual company's information, a real equipment record, an approved engineering drawing, or operational guidance.

## Demo inputs

- `northstar_synthetic_equipment_dossier.docx` — fictional company overview, equipment table, conceptual process illustration, and inspection notes.
- `ns_p101_synthetic_nameplate.png` — synthetic image uploaded as an OCR fixture.
- `northstar_logo.png` and `cedar_ridge_conceptual_flow.png` — included company branding and a conceptual diagram (not a P&ID).

Known facts encoded in the sources: asset NS-P101 maximum discharge pressure 145.2 PSI; nominal pressure 132.0 PSI; rated flow 320 GPM; bearing vibration 2.4 mm/s on 2026-10-15; HX-02 outlet temperature 62.4 C.

## Browser application run

Used the running application at `http://127.0.0.1:3000/` as the synthetic admin user. The browser Knowledge Hub showed:

- DOCX uploaded and indexed: 17 chunks, Indexed; the chunk metadata identified `parser: docling`.
- PNG uploaded and indexed: 1 chunk, Indexed; the OCR chunk contained `NS-P101`, `145.2 PSI`, `320 GPM`, and `DEMO-7X4Q-2026` correctly.
- Hybrid query: `What maximum discharge pressure is listed for asset NS-P101?` returned the fictional dossier paragraph/table as the top results. It also retrieved the previous synthetic acceptance PDF and the new nameplate image as lower results; collection filtering can make this demo cleaner.
- Agent query that passed: `Search the internal knowledge base for synthetic asset NS-P101. What is its maximum operating pressure? Include the source filename.` The browser displayed **145.2 PSI**, a verified-source link to `northstar_synthetic_equipment_dossier.docx`, and the matching table passage. The Citation Inspector displayed the exact passage and deterministic source/numeric/lexical checks. “View in Knowledge Hub” navigated to the same file and table chunk (UUID `99352482-da1d-410a-b00a-f297fa402c7d`). These checks validate file/source matching and rule-based evidence checks; they do not prove semantic entailment.
- A more verbose first agent prompt abstained even though `rag_search` retrieved the nameplate. A direct follow-up succeeded. Treat agent behavior as variable and check the actual answer and citation during a demo.

This run did not test report-generation tools. Prior separate browser/API checks are described in `eval/reports/open_source_integrations_report.md`.

## Repeating the demo

1. Open the workbench and sign in using a local demo account created by the normal setup process; do not put the password in this folder.
2. In Knowledge Hub, upload the DOCX, then upload the PNG.
3. In Hybrid Retrieval, ask `What maximum discharge pressure is listed for asset NS-P101?` and choose the `default` collection if multiple unrelated demo collections are present.
4. In Agent Workbench, ask the concise passing question above; inspect the source badge and click through to the cited table.

The app used only the synthetic files in this folder for this test. Existing acceptance fixtures in the isolated local test database remained untouched. The documents are in the default demo collection, alongside older synthetic acceptance files.
