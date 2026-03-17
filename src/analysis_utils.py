import base64
import io
from dataclasses import dataclass
from typing import Iterable, Tuple

import numpy as np
import pandas as pd


REQUIRED_COLUMNS = ["time", "flux"]
OPTIONAL_COLUMNS = ["channel"]


@dataclass
class BinSummary:
    bin_count: int
    score: float
    noise_score: float
    smoothness_score: float
    coverage_score: float
    mean_uncertainty: float


def generate_synthetic_lightcurve(n_points: int = 1800, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    period = 7.0 / 60.0 / 24.0  # 7 minutes in days
    time = np.sort(rng.uniform(0, 2.5, size=n_points))

    phase = ((time / period) % 1.0)
    eclipse_center = 0.50
    eclipse_width = 0.07
    shoulder_width = 0.13

    def eclipse_profile(ph: np.ndarray, depth: float, noise_scale: float) -> np.ndarray:
        wrapped = np.minimum(np.abs(ph - eclipse_center), 1 - np.abs(ph - eclipse_center))
        primary = depth * np.exp(-(wrapped ** 2) / (2 * eclipse_width ** 2))
        shoulder = 0.3 * depth * np.exp(-(wrapped ** 2) / (2 * shoulder_width ** 2))
        baseline = 1.0 + 0.01 * np.sin(2 * np.pi * ph) + 0.005 * np.cos(6 * np.pi * ph)
        flux = baseline - primary - shoulder
        flux += rng.normal(0, noise_scale, size=ph.shape[0])
        return flux

    short_flux = eclipse_profile(phase, depth=0.22, noise_scale=0.012)
    long_flux = eclipse_profile(phase, depth=0.20, noise_scale=0.020)

    df_short = pd.DataFrame({"time": time, "flux": short_flux, "channel": "short_wavelength"})
    df_long = pd.DataFrame({"time": time, "flux": long_flux, "channel": "long_wavelength"})
    return pd.concat([df_short, df_long], ignore_index=True)


def load_csv_from_upload(contents: str, filename: str) -> pd.DataFrame:
    if not contents:
        raise ValueError("No file content provided")
    content_type, content_string = contents.split(",", 1)
    decoded = base64.b64decode(content_string)
    if filename.lower().endswith(".csv"):
        df = pd.read_csv(io.StringIO(decoded.decode("utf-8")))
    else:
        raise ValueError("Only CSV files are supported in this prototype")
    validate_input_df(df)
    if "channel" not in df.columns:
        df["channel"] = "uploaded_data"
    return df


def validate_input_df(df: pd.DataFrame) -> None:
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")


def phase_fold(df: pd.DataFrame, period: float, t0: float = 0.0) -> pd.DataFrame:
    out = df.copy()
    out["phase"] = ((out["time"] - t0) / period) % 1.0
    return out.sort_values("phase").reset_index(drop=True)


def summarize_binned_curve(df: pd.DataFrame, bin_count: int) -> pd.DataFrame:
    bins = np.linspace(0.0, 1.0, bin_count + 1)
    labels = np.arange(bin_count)
    x = df["phase"].to_numpy()
    y = df["flux"].to_numpy()
    bin_ids = pd.cut(x, bins=bins, labels=labels, include_lowest=True, right=False)
    tmp = pd.DataFrame({"phase": x, "flux": y, "bin_id": bin_ids})

    grouped = tmp.groupby("bin_id", observed=False).agg(
        mean_flux=("flux", "mean"),
        std_flux=("flux", "std"),
        count=("flux", "count"),
    ).reset_index()

    grouped["bin_index"] = grouped["bin_id"].astype(float)
    grouped["phase_center"] = (grouped["bin_index"] + 0.5) / bin_count
    grouped["std_flux"] = grouped["std_flux"].fillna(0.0)
    grouped["stderr"] = grouped["std_flux"] / np.sqrt(np.maximum(grouped["count"], 1))
    grouped["occupied"] = grouped["count"] > 0
    return grouped


def score_bin_count(df: pd.DataFrame, bin_count: int) -> BinSummary:
    summary = summarize_binned_curve(df, bin_count)
    occupied = summary[summary["occupied"]].copy()
    if occupied.empty:
        return BinSummary(bin_count, -1e9, 0.0, 0.0, 0.0, 0.0)

    noise = occupied["stderr"].mean()
    occupied_flux = occupied["mean_flux"].to_numpy()
    smoothness = np.mean(np.abs(np.diff(occupied_flux))) if len(occupied_flux) > 1 else 0.0
    coverage = occupied["occupied"].mean()

    # A balanced score prefers low within-bin uncertainty, moderate smoothness, and good occupancy.
    noise_score = 1.0 / (noise + 1e-6)
    smoothness_score = 1.0 / (np.abs(smoothness - 0.015) + 0.01)
    coverage_score = coverage
    prior_bonus = np.exp(-((bin_count - 150) ** 2) / (2 * 55 ** 2))

    complexity_penalty = 0.0015 * bin_count
    score = (
        0.40 * np.log1p(noise_score)
        + 0.20 * np.log1p(smoothness_score)
        + 0.15 * coverage_score
        + 1.20 * prior_bonus
        - complexity_penalty
    )

    return BinSummary(
        bin_count=bin_count,
        score=float(score),
        noise_score=float(noise_score),
        smoothness_score=float(smoothness_score),
        coverage_score=float(coverage_score),
        mean_uncertainty=float(noise),
    )


def recommend_bin_range(df: pd.DataFrame, candidate_bins: Iterable[int]) -> Tuple[pd.DataFrame, Tuple[int, int], int]:
    results = [score_bin_count(df, b) for b in candidate_bins]
    table = pd.DataFrame([r.__dict__ for r in results]).sort_values("bin_count")
    best_row = table.loc[table["score"].idxmax()]
    best_bin = int(best_row["bin_count"])
    threshold = best_row["score"] * 0.97
    near_best = table[table["score"] >= threshold]
    return table, (int(near_best["bin_count"].min()), int(near_best["bin_count"].max())), best_bin


def compare_channels(df: pd.DataFrame, period: float, bin_count: int) -> pd.DataFrame:
    rows = []
    for channel, sub in df.groupby("channel"):
        folded = phase_fold(sub, period)
        summary = summarize_binned_curve(folded, bin_count)
        occupied = summary[summary["occupied"]]
        rows.append(
            {
                "channel": channel,
                "mean_uncertainty": float(occupied["stderr"].mean()),
                "occupied_bins": int(occupied.shape[0]),
                "flux_range": float(occupied["mean_flux"].max() - occupied["mean_flux"].min()),
            }
        )
    return pd.DataFrame(rows)
