# AINUS research protocol

## Primary hypothesis
Asset-specific adaptation plus organization context can improve operational anomaly triage compared with a single global baseline, without unacceptable increases in false alarms.

## Research questions
1. Does per-asset normalization improve detection under asset-to-asset variation?
2. How quickly can a model adapt to a new asset with limited normal observations?
3. Does combining sensor evidence with maintenance context improve action prioritization?
4. How does performance change under operating-regime shift and missing sensor values?
5. Can calibrated uncertainty reduce inappropriate maintenance escalation?

## Experimental controls
- Split by asset identity and time; never randomly mix adjacent windows across train and test.
- Fit scalers and baselines only on training/allowed adaptation windows.
- Report unseen-asset performance separately from adapted-asset performance.
- Compare rules-only, global ML, asset-adapted ML and context-enriched variants.
- Keep a frozen holdout set; log dataset hashes, code revision and random seeds.
- Treat feedback as noisy until verified by a qualified reviewer.

## Metrics
Precision, recall, F1, PR-AUC, false alerts per asset-hour, detection lead time, calibration error, Brier score, RUL MAE/RMSE where labels support it, and maintenance decision utility.

## Limitations
Generated data is illustrative only. Synthetic labels are not a substitute for real fault labels. A benchmark result does not establish safety, economic benefit or generalization to a factory. Publish measured results with dataset provenance and limitations.
