# AstroPhase Studio

AstroPhase Studio is a web-based prototype for astronomical time-series exploration. It focuses on phase folding, uncertainty-aware binning, and automatic support for choosing a practical phase-bin range.

## Project Goal

Selecting the number of phase bins is often a trial-and-error process:

- too few bins can oversmooth key structures
- too many bins can fragment the signal and amplify noise

This project provides an interactive workflow to reduce that manual tuning effort.

## Challenge

Astronomical light curves are noisy and often multi-channel. Researchers typically need to balance:

- interpretability of the folded curve
- stability of bin-wise statistics
- enough bin coverage across the phase domain
- avoidance of over-complex bin counts

AstroPhase Studio addresses this by combining interactive visualization with an automatic recommendation layer.

## Core Functioning

1. Load data from an uploaded CSV or the bundled sample dataset.
2. Phase-fold the time-series using the selected orbital period.
3. Aggregate the folded signal into phase bins.
4. Compute uncertainty-aware statistics per bin.
5. Score multiple candidate bin counts and suggest a useful range.
6. Compare channels side by side in a summary table.

## Main Features

- interactive folded light-curve visualization
- uncertainty band around the binned mean curve
- real-time phase-bin slider
- automatic best-bin suggestion and recommended range
- channel-wise comparison metrics
- CSV upload support for custom datasets

## Visualization Results (Screenshots)

### 1. Folded Light Curve with Uncertainty-aware Binning

![Folded light curve with uncertainty-aware binning](results/Folded%20light%20curve%20with%20uncertainty-aware%20binning.png)

### 2. Automatic Phase-bin Recommendation

![Automatic phase-bin recommendation](results/Automatic%20phase-bin%20recommendation.png)

### 3. Channel Comparison

![Channel comparison](results/Channel%20comparison.png)

## Findings / Results

- Interactive tuning makes bin-selection behavior easier to understand than static plots.
- The quality-score view provides a practical way to narrow to a recommended bin range.
- Uncertainty bands help identify where binned estimates are stable versus noisy.
- Channel comparison highlights cross-channel consistency and variability.

Overall, the prototype supports more evidence-based selection of phase-bin counts during exploratory analysis.

## Expected CSV Format

Your CSV should include at least:

| Column | Description |
| :--- | :--- |
| `time` | observation timestamp |
| `flux` | observed brightness or normalized flux |
| `channel` | optional wavelength/channel label |

If `channel` is missing, the app treats the dataset as single-channel.

## Project Structure

```text
astrophase_studio/
├── app.py
├── requirements.txt
├── README.md
├── assets/
│   └── style.css
├── data/
│   └── sample_lightcurve.csv
├── results/
│   ├── Folded light curve with uncertainty-aware binning.png
│   ├── Automatic phase-bin recommendation.png
│   └── Channel comparison.png
└── src/
    └── analysis_utils.py
```

## How to Run

1. Create a virtual environment:

```bash
python -m venv .venv
```

2. Activate it:

Windows:

```bash
.venv\Scripts\activate
```

Mac/Linux:

```bash
source .venv/bin/activate
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

4. Start the app:

```bash
python app.py
```

5. Open:

```text
http://127.0.0.1:8050/
```

## Recommendation Method (Summary)

For each candidate bin count, the app computes a composite score using:

- within-bin uncertainty
- smoothness of the binned curve
- bin occupancy/coverage
- a mild complexity penalty for very high bin counts

The interface then reports:

- best-scoring phase-bin count
- recommended phase-bin range around the best score

## License

This prototype is intended for academic and research demonstration.
