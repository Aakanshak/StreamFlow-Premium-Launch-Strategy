# StreamFlow Premium Launch Strategy

> Portfolio capstone combining business analysis, product analytics, experimentation, and data storytelling to answer: **Should StreamFlow launch a premium tier, and how should it be priced and positioned?**
> ## Live Application


**Streamlit Dashboard:** https://streamflow-premium-launch-strategy.streamlit.app/  
**GitHub Repository:** https://github.com/Aakanshak/StreamFlow-Premium-Launch-Strategy
## Project status

**Phase 1 complete; dashboard preview available:** the reproducible data generator and a deployment-safe Streamlit experiment dashboard are implemented. Full SQL/ETL, experiment notebook, product strategy, and executive memo remain on the roadmap.

## Business problem

StreamFlow is a fictional subscription streaming product evaluating a premium tier. Leadership needs an evidence-backed decision on customer fit, price positioning, incremental revenue, retention risk, and launch strategy.

## My role

- Framed the leadership decision, hypotheses, constraints, and measurable success criteria.
- Designed a realistic synthetic product dataset with seasonality, behavioral heterogeneity, churn, and experimental noise.
- Will build the analytics layer, statistically rigorous A/B test readout, product strategy, dashboard, and VP-ready memo.
- Will translate model and experiment output into an explicit launch/no-launch recommendation and quantified impact range.

## Tools

`Python` · `pandas` · `NumPy` · `Faker` · `SQLite` · `SQL` · `SciPy` · `statsmodels` · `Jupyter` · `Streamlit` · `Plotly` · `Excel`

## Architecture

```mermaid
flowchart LR
    A[Business framing] --> B[Synthetic users, subscriptions, events]
    B --> C[SQLite / cached CSVs]
    C --> D[SQL + Python ETL]
    D --> E[EDA + segmentation]
    D --> F[A/B test analysis]
    E --> G[Product strategy]
    F --> G
    G --> H[Streamlit dashboard]
    G --> I[Executive memo]
```

## Repository map

| Folder | Deliverable |
|---|---|
| `01-business-case/` | Discovery document, assumptions, hypotheses, and ROI model |
| `02-data/` | Reproducible data generator, schema, loader, and generated CSVs |
| `03-etl-and-analysis/` | SQL analyses, ETL pipeline, and exploratory notebook |
| `04-experiment/` | Power analysis, A/B testing notebook, and results summary |
| `05-product-strategy/` | Metrics framework, RICE model, and retention analysis |
| `06-dashboard/` | Cloud-deployable Streamlit decision dashboard |
| `07-executive-memo/` | One unified VP-level recommendation |

## Run phase 1 locally

Requires Python 3.10+.

```bash
python -m pip install pandas numpy Faker
python 02-data/generate_data.py
```

The default command creates 25,000 users and writes four CSV files plus `generation_summary.json` to `02-data/generated/`. To run a faster smoke test:

```bash
python 02-data/generate_data.py --users 2000 --seed 42 --output-dir 02-data/generated-smoke
```

Run `python 02-data/generate_data.py --help` for pricing, experiment dates, user count, and seed options.

## Run the dashboard locally

From the repository root:

```bash
python -m pip install -r 06-dashboard/requirements.txt
python 06-dashboard/build_app_data.py
python -m streamlit run 06-dashboard/app.py
```

Open `http://localhost:8501`. The deployed app uses only compact files under `06-dashboard/app_data/`; it does not require SQLite, PostgreSQL, or the raw event CSV.

## Streamlit Community Cloud coordinates

- Repository: `Aakanshak/StreamFlow-Premium-Launch-Strategy`
- Branch: `main`
- Entrypoint: `06-dashboard/app.py`
- Python: `3.12`

## Key findings and business impact

This section is deliberately pending analysis. It will be populated from generated, versioned analysis artifacts—not hardcoded claims.

- **Premium ARPU lift:** Pending validated experiment output.
- **Churn and complaint guardrails:** Pending validated experiment output.
- **Best-fit customer segment:** Pending cohort and RFM analysis.
- **Projected annual impact:** Pending experiment confidence interval and addressable-population model.
- **Recommendation:** Pending statistical and business review.

## Analytical standards

- Reproducible generation with an explicit random seed and saved configuration.
- Intent-to-treat experiment analysis with effect sizes and 95% confidence intervals.
- Power analysis before hypothesis testing; bootstrap sensitivity checks after.
- Churn and complaints treated as guardrails, not hidden by revenue lift.
- Every analytical deliverable ends with a plain-English **So what?** interpretation.
- Dashboard uses SQLite or cached CSVs so Streamlit Community Cloud needs no external database.

## Delivery roadmap

- [x] Scaffold the complete project structure.
- [x] Implement the synthetic-data generator.
- [ ] Review and approve generated data characteristics.
- [ ] Build SQLite schema, loader, SQL, and ETL analyses.
- [ ] Complete power analysis and A/B test readout.
- [ ] Build product metrics, RICE prioritization, and retention curves.
- [x] Build and locally validate the Streamlit dashboard preview.
- [ ] Deploy the dashboard to Streamlit Community Cloud.
- [ ] Finalize the executive memo and recruiter-facing findings.

## Assumptions and limitations

The data is synthetic and supports demonstration of analytical judgment, not a real investment decision. Core commercial and behavioral assumptions are documented in [`01-business-case/business_case.md`](01-business-case/business_case.md) and will remain visible in the final memo.
