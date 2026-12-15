# Competitor gap analysis (2026) → what we added

## Top competitors reviewed
1. Pearl Second Opinion — radiograph AI (FDA)
2. Overjet — radiograph AI + RCM / payer
3. VideaHealth — radiograph AI, DSO
4. Diagnocat — CBCT / 3D AI
5. DentalMonitoring — remote photo monitoring (ortho)
6. MouthWatch TeleDent — messaging, video, case threads
7. Smyl AI (Aster/WhatsApp) — consumer photo triage
8. Denti.AI — scribe + imaging + receptionist
9. OraQ AI — structured clinical assessment CDS
10. Dentulu / KELLS — teledentistry screening

## Gaps closed in this release
| Gap | Source inspiration | Implemented |
|-----|-------------------|-------------|
| Guided symptom questionnaire | OraQ, Smyl, TeleDent templates | GuidedIntake 3-step wizard |
| Photo upload for visual triage | Smyl, DentalMonitoring, MouthWatch | Client upload + preview (MVP) |
| Case history list | TeleDent, MouthWatch | GET /dental/cases + History tab |
| Structured intake fields | Industry standard intake | severity, region, duration, signs, triggers |
| Printable assessment report | Pearl patient presentation | Print / PDF button |
| Urgency CTAs (emergency / find clinic) | Teledentistry triage flows | Emergency call + maps link |
| Premium multi-page auth funnel | Consumer health apps | / → /auth → /app |

## Still out of scope (needs data / regulation)
- FDA-cleared radiograph / CBCT AI (Pearl, Overjet, Videa, Diagnocat)
- Live video consult + PMS write-back (TeleDent)
- AI receptionist / scheduling (Denti.AI, TensorLinks)
- Ortho aligner tracking device (DentalMonitoring ScanBox)
- Insurance verification / RCM (Overjet)
