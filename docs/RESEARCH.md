# AINUS research and validation protocol

## Research position

Predictive maintenance is a mature research area, not an unsolved problem by itself. AINUS must therefore avoid claiming novelty from simply combining an Isolation Forest, a Random Forest and an LSTM. The research contribution to test is **reliable, asset-aware decision support under domain shift and sparse labels**, with recommendations tailored to an organization's operating constraints and the human role receiving them.

The MVP currently uses generated data only. No industrial accuracy, reduced downtime, remaining-useful-life estimate, or economic benefit has been demonstrated.

## Evidence reviewed

- A 2024 review of intelligent predictive-maintenance architecture documents the range of fault-diagnosis and prognostics datasets, including CWRU, Paderborn, PRONOSTIA, IMS, NASA C-MAPSS and PHM Society datasets: https://doi.org/10.1016/j.ssci.2024.106590
- The PHM Society's 2024 review summarizes methods and challenges across PHM data challenges and highlights the lack of unified evaluation guidance: https://doi.org/10.36001/ijphm.2024.v15i2.3993
- The UCI AI4I 2020 dataset contains 10,000 rows and is explicitly synthetic; it is useful for reproducible pipeline smoke tests, not proof of field performance: https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset
- NASA's PCoE repository provides run-to-failure datasets, including turbofan degradation simulation. The C-MAPSS records are simulated engine trajectories: https://www.nasa.gov/intelligent-systems-division/discovery-and-systems-health/pcoe/pcoe-data-set-repository/
- Paderborn University's bearing dataset includes synchronized vibration and motor-current signals and is licensed CC BY-NC 4.0; commercial use requires permission: https://mb.uni-paderborn.de/en/kat/research/bearing-datacenter
- OPC UA defines information, message, communication and conformance models for interoperable industrial information exchange. It is a future read-only ingestion option, not currently implemented: https://reference.opcfoundation.org/specs/OPC-10000-1/4/
- ISA/IEC 62443 describes cybersecurity requirements and lifecycle practices for industrial automation and control systems: https://www.isa.org/standards-and-publications/isa-standards/isa-iec-62443-series
- NIST AI RMF organizes AI risk management around Govern, Map, Measure and Manage, with ongoing measurement and lifecycle governance: https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-ai-rmf-10
- Recent methodological work emphasizes machine/run-level splits, fitting preprocessing only on training data, and reporting more than accuracy: https://www.mdpi.com/2075-1702/14/2/164
- Predictive-maintenance evaluation should include episode-level false alarms, missed events and lead time, not only pointwise classification scores: https://link.springer.com/article/10.1007/s10845-024-02352-z

## Dataset strategy

1. **AI4I 2020 (CC BY 4.0):** first reproducible tabular ingestion and classification benchmark. Explicitly label it synthetic and avoid treating its point-level labels as run-to-failure trajectories.
2. **NASA C-MAPSS:** separate prognostics experiment using engine identity and cycle order. Do not map its sensor columns into the current generic machine schema without a documented feature mapping.
3. **Paderborn bearing data (CC BY-NC 4.0):** optional academic-only vibration/current experiment. Do not use for commercial training or redistribution without checking the licence and obtaining permission where required.
4. **Prospective plant data:** required before any operational claim. Obtain written authorization, sensor metadata, maintenance-event definitions, time synchronization and data-retention terms from the data owner.

Dataset ingestion must record source, licence, version, checksum, feature schema, units, sampling frequency, missingness, label provenance and preprocessing revision.

## Additional dataset candidates for the four-domain platform

These are candidate validation datasets, not datasets already downloaded or integrated. Check the source page and terms again before each use; record exact version and checksum.

### Industrial asset condition monitoring
- **UCI Condition Monitoring of Hydraulic Systems (CC BY 4.0):** 2,205 experimental 60-second hydraulic test-rig cycles with 17 sensor channels and cycle-level cooler, valve, pump and accumulator condition labels. It is laboratory/testbed data, not field plant data. Raw sensor files are tab-delimited cycle matrices; `profile.txt` contains five target/status columns. The stable flag is `0` for stable conditions and `1` when static conditions may not yet have been reached. https://archive.ics.uci.edu/dataset/447/condition+monitoring+of+hydraulic+systems

### Personalized behaviour and anomaly detection
- **UCI HARTH (CC BY 4.0):** 22 participants, two body-worn accelerometers, 50 Hz, professionally annotated free-living activities. Suitable for subject-held-out activity-pattern modelling and per-subject baselines. It is activity recognition data, not health diagnosis or preference ground truth. https://archive.ics.uci.edu/dataset/779/harth
- **UCI Human Activity Recognition Using Smartphones (CC BY 4.0):** 30 volunteers, six activities, inertial sensor windows and subject IDs. Suitable as a smaller reproducible subject-disjoint baseline. https://archive.ics.uci.edu/dataset/240/human+activity+recognition+using+smartphones

### Adaptive learning and early educational risk
- **Open University Learning Analytics Dataset (OULAD, CC BY 4.0):** anonymized course, learner, assessment and VLE interaction tables covering more than 30,000 students and seven selected courses. Suitable for temporal early-warning and learning-analytics experiments. Split by learner and course presentation; never treat correlation as causal learning impact. https://archive.ics.uci.edu/dataset/349/open+university+learning+analytics+dataset
- **UCI Student Performance (CC BY 4.0):** small tabular academic dataset suitable for a simple baseline only; it does not contain detailed interaction sequences and must not be presented as adaptive knowledge tracing. https://archive.ics.uci.edu/dataset/320/student-performance
- **ASSISTments datasets:** useful for knowledge tracing, but follow the dataset-specific access agreement and privacy terms. FoundationalASSIST is gated and CC BY-NC 4.0 with responsible-use conditions; do not use it for commercial training or redistribute it without permission. https://www.etrialstestbed.org/data-sets/publicly-available-data-sets and https://huggingface.co/datasets/ASSISTments/FoundationalASSIST


### Implemented adapter baseline (not yet a validated model result)

- `ainus.dataset_validation.load_oulad_examples` reads the official `studentInfo.csv` and `studentVle.csv` tables, aggregates VLE clicks only through a configured course-day cutoff, maps Fail/Withdrawn versus Pass/Distinction, and excludes unknown outcomes. Demographic columns are intentionally not included in model features.
- `ainus.dataset_validation.load_hydraulic_examples` reads all 17 UCI hydraulic channel matrices and the five-column profile file, extracts mean/std/min/max/RMS/delta features per cycle, and by default retains only stable cycles (`stable_flag == 0`). Its evaluation uses a strictly later chronological holdout for valve-condition classification. This test-rig dataset is not field deployment evidence.
- `ainus.dataset_validation.iter_harth_rows` streams subject-labelled rows from the official per-subject HARTH CSV files and validates the timestamp, six accelerometer axes and activity label.
- `group_holdout_split` makes deterministic, group-disjoint partitions (learner ID for OULAD; subject ID for HARTH). This is a split utility, not evidence that a trained model generalizes.
- `binary_classification_metrics` reports confusion matrix, accuracy, balanced accuracy, precision, recall, F1 and Brier score. Brier score is a calibration metric only if the supplied scores are calibrated probabilities.
- `sha256_file` computes source-file checksums. Raw datasets are user-downloaded and must remain outside Git.

Official source metadata: HARTH is 22 participants with two 50 Hz accelerometers and CC BY 4.0 (https://archive.ics.uci.edu/dataset/779/harth). OULAD contains linked course, learner, assessment and VLE tables, with more than 30,000 learners and CC BY 4.0 (https://archive.ics.uci.edu/dataset/349/open+university+learning+analytics+dataset). The Open University documents the relational table structure (https://doi.org/10.1038/sdata.2017.171). Dataset metadata and licensing do not substitute for checksum-recorded downloads and empirical evaluation.


Run the baseline evaluator after downloading the original CSV files from the official dataset pages:

```bash
python scripts/validate_public_datasets.py --oulad-dir /path/to/oulad
python scripts/validate_public_datasets.py --harth-dir /path/to/harth --harth-sample-every 100
python scripts/validate_public_datasets.py --hydraulic-dir /path/to/hydraulic
```

The CLI emits source-file SHA-256 hashes and a deterministic group-held-out Random Forest report. OULAD features are limited to VLE activity through the configured cutoff day; learner IDs remain disjoint across partitions. HARTH is sampled at a fixed stride and split by subject. These are reproducible baseline experiments, not a multi-seed benchmark, calibration study or external validation. Run multiple seeds and preserve an untouched final holdout before drawing performance conclusions.

### Validation rules
- Keep subjects, learners, assets and full operating runs disjoint across train/validation/test where relevant. Avoid random row splits that leak identity or temporal context.
- Use chronological prediction cutoffs for early-risk tasks and report lead time, calibration, false-alert burden and abstention.
- For learner models, separate student-level data and course presentations; report subgroup performance and never automate high-stakes placement or discipline.
- For personal behaviour, model only consented, purpose-limited signals. Do not infer medical conditions, mental health, identity or sensitive traits from activity traces.
- Commercial use is limited to datasets whose licenses permit it; CC BY-NC datasets are research-only unless separate permission is obtained.
- No dataset is considered approved until license, privacy, source provenance, checksum, feature mapping and data-processing terms are recorded.
## Hypotheses and research questions

Primary hypothesis: asset-specific adaptation and organization context can improve maintenance triage over a global model without creating an unacceptable false-alert burden.

- Does asset-specific normalization help on held-out machines?
- How many healthy observations are needed before personalization is allowed to influence risk?
- Does organization context improve action prioritization without leaking data between tenants?
- How robust is performance to missing channels, sensor drift, operating-regime changes and unseen machines?
- Do explanations and uncertainty indicators help qualified maintainers make better decisions?

## Experimental design and leakage controls

- Split by physical asset or complete run, never by randomly shuffling overlapping windows from the same asset across train and test.
- Preserve chronological order. Keep a final frozen holdout and do not use it for threshold tuning.
- Fit scalers, feature selection, imputation and learned baselines on training data only.
- Report both unseen-asset results and adaptation results; disclose the permitted adaptation window.
- Compare a transparent rule baseline, global classical ML, asset-adapted ML, sequence DL and context-enriched variants.
- Tune thresholds on validation data only. Record code revision, data checksum, seeds, model parameters and preprocessing configuration.
- Evaluate under class imbalance and realistic event prevalence. Do not optimize accuracy alone.
- Do not use operator feedback as ground truth until it is independently reviewed and label provenance is recorded.

## Required metrics

- Classification: precision, recall, macro-F1, PR-AUC, ROC-AUC (secondary), confusion matrix and per-fault performance.
- Operational burden: false alerts per asset-hour, alert duration, duplicate-alert rate and missed-failure episodes.
- Prognostics: lead-time distribution and RUL MAE/RMSE only where valid run-to-failure labels exist.
- Reliability: Brier score, calibration curve, expected calibration error and abstention/uncertainty coverage.
- Robustness: performance by machine, operating regime, time period, missing-data pattern and sensor-drift condition.
- Utility: maintenance decision utility and technician review outcomes, measured prospectively rather than inferred from model scores.

## Architecture direction

- Keep ingestion separate from inference. Normalize source-specific events into a versioned canonical observation schema.
- Add replayable event storage and idempotent ingestion before introducing live protocols.
- Prefer read-only OPC UA or broker-based adapters behind a network boundary; never bridge AINUS recommendations to PLC/SCADA write paths.
- Enforce organization isolation in the persistence layer, not merely in frontend filters or caller-supplied IDs.
- Version datasets, feature schemas, models and recommendation policies. Keep an audit trail for every prediction and human disposition.
- Add drift, missingness, latency and model-performance monitoring before any shadow deployment.

## Deployment gates

1. Reproducible benchmark pipeline and tests.
2. Independent dataset validation with leakage-resistant splits.
3. Security review, tenant isolation, access control, retention and audit.
4. Shadow mode on authorized plant data with no operational influence.
5. Human-reviewed advisory pilot with documented acceptance criteria.
6. Independent safety, cybersecurity and operational approval before any wider rollout.

AINUS remains advisory. It must not actuate equipment or replace site safety procedures.

## Limitations

Public benchmarks are useful for reproducibility but do not establish transfer to a real factory. Simulated datasets do not represent every sensor, machine, operating regime or maintenance process. Model confidence and risk scores must not be described as calibrated failure probabilities until calibration has been measured on representative, independently held-out data.
