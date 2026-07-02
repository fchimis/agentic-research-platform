"""Generate a sample NPS trend chart (PNG) used as the multimodal visual input."""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = os.path.join(os.path.dirname(__file__), "..", "data", "samples", "nps_chart.png")


def main():
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    quarters = ["Q1-24", "Q2-24", "Q3-24", "Q4-24", "Q1-25"]
    nps = [34, 31, 28, 22, 19]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(quarters, nps, marker="o", linewidth=2, color="#e60000")
    for x, y in zip(quarters, nps):
        ax.annotate(str(y), (x, y), textcoords="offset points", xytext=(0, 8))
    ax.set_title("Net Promoter Score (NPS) Trend — Mobile Postpaid")
    ax.set_ylabel("NPS")
    ax.set_ylim(0, 40)
    ax.axhline(30, ls="--", color="grey", alpha=0.6)
    ax.text(0, 30.5, "industry benchmark +30", color="grey", fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(OUT, dpi=130)
    print("Wrote", os.path.abspath(OUT))


if __name__ == "__main__":
    main()
