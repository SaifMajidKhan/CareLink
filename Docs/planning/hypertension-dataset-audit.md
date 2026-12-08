# Hypertension questionnaire dataset audit

Reviewed: 2026-10-08
Status: source reconciliation completed; not approved for CareLink daily forecasting. No model trained.

## Sources

- Local originals: C:/CareLink-FYP/Datasets/Dataset_S1.xlsx and Questionnaire_S1.docx.
- Original workbook SHA256: 65f7c2e6647adea0f251a96317a83a80a15ff505acafccf99641aeb5cb023dd2.
- Study: https://doi.org/10.7717/peerj.8286
- Published RF data: https://dfzljdn9uc3pi.cloudfront.net/2020/8286/1/allVariableRFdata.csv
- Published RF code (read, not executed): https://dfzljdn9uc3pi.cloudfront.net/2020/8286/1/Code_S1_Program_codes_RF_All_Variables.txt
- Questionnaire: https://doi.org/10.7717/peerj.8286/supp-14

The analysis used pandas to read the workbook and publisher CSV. No source files were altered or copied into this repository. Distribution and questionnaire reuse rights still need a separate check before including data or reproducing the instrument in the app.

## Verified findings

The raw workbook contains 160 records and 44 data columns (A:AR). Extra columns contain a codebook, not patient predictors. The publisher RF CSV contains 159 records, 17 predictors and target AL. The original Excel copy peerj-08-8286-s007.xlsx has the same SHA256 as Dataset_S1.xlsx.

The questionnaire separates background information (A), beliefs about medicines (B), and adherence responses (C). The raw target equals C1 through C8 summed in 159 of 160 records. Excel row 6 has stored score 7 and response sum 8. This is an observed arithmetic relationship, not verification of the questionnaire's authoritative scoring rules.

The stored belief totals do not consistently equal the sums of their listed items:

| Total | Items | Raw totals matching sum / 160 |
| --- | --- | --- |
| Specific Necessity | B20, B21, B22, B23, B29 | 0 |
| Specific Concern | B24, B25, B26, B27, B28 | 12 |
| General Overused | B10, B13, B14, B17 | 8 |
| General Harm | B3, B4, B6, B8 | 31 |

## Exact reconciliation with the published training CSV

A comparison in memory reproduced the CSV as an exact multiset of rows after:

1. Selecting the first 13 background columns.
2. Replacing the four belief totals with the item sums listed above.
3. Using the original Adherence Level as AL, except changing Excel row 6 from 7 to 8.
4. Omitting Excel row 43 (data-record index 41, zero-based).

All 159 resulting rows matched the publisher CSV, including multiplicities. This establishes what differs between the sources, not why the author omitted row 43. Do not infer that the omitted participant was invalid or silently delete them from the raw data.

The published code uses random-forest regression to estimate AL. It does not use C1-C8 as input predictors. The study describes high adherence as scores 6-8 and low as 0-5. In the published CSV this produces 34 high and 125 low records. An always-low classifier would achieve 78.62% accuracy; this is a class-frequency calculation, not a trained result. Accuracy alone is therefore insufficient.

## Decision for CareLink

Retain as a candidate for a small, explicitly labelled reproduction of the study's stored questionnaire score. It contains neither daily dose dates nor future outcomes. It cannot validate tomorrow's missed-dose prediction, diabetes performance or real-world clinical performance.

For any score-prediction experiment, exclude C1-C8 and any derived target from predictors. Do not combine raw and publisher versions as extra patients. Keep category codes categorical. The original score's clinical interpretation and coding require clarification before using its output as a patient-facing risk label.

The source has only 159 training records and medicine-belief inputs require a questionnaire. This is different from the accepted minimal Taken/Skipped app workflow; do not add questionnaire screens without discussing that product change.

## Proposed experiment after scope agreement

- Target: reproduce published AL as a numeric score, with a clear statement that this is cross-sectional association, not forecasting.
- Compare a training-fold mean baseline, regularized linear regression and a constrained random-forest regressor.
- Fit all transformations inside training folds. Select settings only inside nested validation if tuning is used. Do not reuse the paper's selected five features as if selected independently from these same participants.
- Report MAE/RMSE and fold variability. If reporting thresholded scores, also report class counts, confusion matrix, per-class recall and balanced accuracy against the majority baseline.
- Freeze source hashes, fold assignments, feature mapping and package versions. Keep study replication separate from CareLink integration.
- Resolve reasons for source transformations and scoring direction through documentation or an author clarification before clinical interpretation. No author contact has been sent.

Next milestone: agree whether this limited study-reproduction exercise is useful alongside the continued search for a suitable daily-event dataset. Training and app integration remain incomplete.
