# Corpus sources

Every policy PDF used by Clause, with provenance. The PDFs themselves are **not** committed
(`data/pdfs/` is gitignored) — this file plus `download_corpus.py` lets a stranger rebuild the
corpus: `python data/download_corpus.py`.

## Rules
- Only publicly downloadable documents from insurer / IRDAI / policyholder.gov.in websites.
- We do not re-brand or re-host these documents as if they were ours.
- URLs and download date recorded below. All downloaded **2026-08-17**.

## Summary
**19 documents · 460 pages · 16 insurers · 1 scanned.** Eight insurers publish the identical
IRDAI standard **Arogya Sanjeevani** product — the basis for cross-policy comparison questions
(the same question asked across insurers). `type` below is the empirically-detected parse type
(text density per page); the ingester re-confirms and sets `is_scanned` per document.

| # | Insurer | Product | UIN | Pages | Type | Source |
|---|---------|---------|-----|-------|------|--------|
| 1 | New India Assurance | New India Mediclaim Policy | NIAHLIP23187V052223 | 36 | digital | newindia.co.in |
| 2 | HDFC Ergo | Optima Secure | _verify_ | 53 | digital | hdfcergo.com |
| 3 | Niva Bupa | ReAssure 2.0 | NBHHLIP23169V012223 | 24 | digital | nivabupa.com |
| 4 | Bajaj Allianz | Health Guard | _verify_ | 35 | digital | bajajgeneralinsurance.com |
| 5 | Oriental Insurance | Mediclaim Insurance Policy (Individual) | _verify_ | 14 | digital | old.irdai.gov.in |
| 6 | Oriental Insurance | PNB-Oriental Royal Mediclaim | _verify_ | 15 | digital | old.irdai.gov.in |
| 7 | United India | Individual Health Platinum Policy | _verify_ | 13 | digital | irdai.gov.in |
| 8 | National Insurance | Corona Kavach Policy | _verify_ | 11 | digital | nationalinsurance.nic.co.in |
| 9 | ICICI Lombard | Complete Health Insurance – Health Elite Plus | _verify_ | 18 | digital | ditto S3 |
| 10 | Max Bupa | Health Companion | _verify_ | 24 | digital | riskmanagers.in |
| 11 | Apollo Munich | Easy Health | _verify_ | 23 | digital | riskmanagers.in |
| 12 | SBI General | Arogya Sanjeevani Policy | SBIHMGP21599V012021 | 32 | digital | irdai.gov.in |
| 13 | Bharti AXA | Arogya Sanjeevani Policy | BHAHLIP2014V011920 | 37 | digital | irdai.gov.in |
| 14 | Niva Bupa | Arogya Sanjeevani Policy | NBHHLIP22151V012122 | 26 | digital | irdai.gov.in |
| 15 | Tata AIG | Arogya Sanjeevani Policy | TATHLIP20169V011920 | 18 | digital | irdai.gov.in |
| 16 | Acko | Arogya Sanjeevani Policy | ACKHLIP20183V011920 | 36 | digital | irdai.gov.in |
| 17 | Care Health (Religare) | Arogya Sanjeevani Policy | RELHLIP21001V012021 | 21 | digital | irdai.gov.in |
| 18 | Star Health | Arogya Sanjeevani Policy | SHAHLIP22027V032122 | 10 | digital | irdai.gov.in |
| 19 | Star Health | Star Health Policy Wordings (scanned copy) | _verify_ | 14 | **SCANNED** | riskmanagers.in |

Exact download URLs live in `data/corpus.json`. UINs marked _verify_ are read off the PDF cover
during ingestion (not printed in the filename).

## Known limitation: scanned documents

The build plan targets **≥3 scanned** documents (to exercise OCR and to report — honestly — that
scanned docs score worse). After probing 19+ candidates, only **1** genuine image-scan was found
(#19): modern insurers almost universally publish clean digital PDFs, and even older public-sector
wordings (e.g. United India 2013–14) are digital text. This is a real finding, not an oversight.

**Options to reach 3 (decision pending):**
1. Keep sourcing genuinely scanned copies (older stamped/regional PDFs) — low yield so far.
2. Rasterize 2 digital docs to image-only PDFs as a **labelled OCR test** — transparent, but
   synthetic; would be marked as such here and reported separately in results.

Until resolved, results will report scanned-vs-digital on the single genuine scan (#19).
