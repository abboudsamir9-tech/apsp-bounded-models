"""Render the bounded reference figures after running python -m experiments.analyze."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

from .analyze import CATEGORIES, MODELS, OUTPUT, ROOT, SETS, read

INK = "#132D44"
SLATE = "#465F72"
TEAL = "#006E70"
COLORS = (TEAL, "#E8B44A", "#B43F58", "#6661AB", "#5A7084")
LABELS = ("Optimal", "Time limit", "Constraint violation", "Deviating objective", "Solver error")
DEST = ROOT / "figures"


def canvas(number, title, subtitle, height=4.6):
    fig = plt.figure(figsize=(10, height))
    fig.text(.06, .935, f"FIGURE {number}    /    APSP 1.0.2    •    BOUNDED MODELS    /    REFERENCE DATA",
             size=9, color=TEAL, weight="bold")
    fig.text(.06, .84, title, weight="bold", size=19, color=INK)
    fig.text(.06, .77, subtitle, size=11, color=SLATE)
    return fig, read(OUTPUT / f"figure{number}.csv")


def finish(fig, number):
    DEST.mkdir(exist_ok=True)
    fig.savefig(DEST / f"figure{number}.png", dpi=170, facecolor="white")
    plt.close(fig)


def counts():
    fig, rows = canvas(7, "Verified optimal solutions by model",
                       "120 graphs per model. The pale segment shows all other outcomes.")
    ax = fig.add_axes([.335, .09, .59, .61])
    ax.set_xlim(0, 120)
    ax.set_yticks(range(4), [MODELS[r["model"]] for r in rows])
    ax.set_xticks([])
    ax.tick_params(length=0, pad=12, labelsize=11, colors=INK)
    for i, r in enumerate(rows):
        n = int(r["optimal"])
        ax.barh(i, 120, color="#DFE9EF", height=.66)
        ax.barh(i, n, color=TEAL, height=.66)
        ax.text(n - 2, i, str(n), color="white", ha="right", va="center", weight="bold", size=12)
        ax.text(123, i, f"{n / 120:.1%}", color=INK, va="center", size=11)
    ax.invert_yaxis()
    finish(fig, 7)


def groups():
    fig, rows = canvas(8, "Solver outcomes across six benchmark sets",
                       "Each bar represents 20 graphs. Set labels give the task and resource counts.", 5.9)
    axes = fig.subplots(2, 3, sharey=True, sharex=True).flat
    fig.subplots_adjust(left=.065, right=.97, bottom=.135, top=.675, wspace=.15, hspace=.5)
    for ax, group in zip(axes, SETS):
        subset = [r for r in rows if r["group"] == group]
        base = [0] * 4
        for cat, label, color in zip(CATEGORIES, LABELS, COLORS):
            values = [int(r[cat]) for r in subset]
            ax.bar(range(4), values, bottom=base, width=.74, color=color, label=label)
            for x, n in enumerate(values):
                if n >= 3:
                    ax.text(x, base[x] + n / 2, str(n), ha="center", va="center",
                            color=INK if cat == "timeout" else "white", size=9, weight="bold")
                base[x] += n
        ax.set_title(group, fontsize=11, weight="bold", color=INK)
        ax.set_xticks(range(4), [r["model"] for r in subset])
        ax.set_yticks([0, 10, 20])
        ax.tick_params(length=0, colors=SLATE, labelbottom=True, labelsize=9)
        ax.grid(axis="y", color="#DEE7EB")
    fig.legend(*fig.axes[0].get_legend_handles_labels(), loc="lower center", ncol=5,
               frameon=False, fontsize=9, handlelength=1.2, borderaxespad=1.2)
    finish(fig, 8)


def timing():
    fig, rows = canvas(9, "Solve times on shared optimal graphs",
                       "Seconds on a log scale. All six archived models agreed on a verified optimum for 24 graphs.", 5.2)
    times = read(OUTPUT / "times.csv")
    ax = fig.add_axes([.10, .18, .83, .53])
    for x, row in enumerate(rows):
        model = row["model"]
        lo, q1, median, q3, hi = [float(row[k]) for k in ("whisker_low", "p20", "median", "p80", "whisker_high")]
        values = [float(t[model]) for t in times]
        stats = dict(whislo=lo, q1=q1, med=median, q3=q3, whishi=hi,
                     fliers=[v for v in values if v < lo or v > hi])
        ax.bxp([stats], positions=[x], widths=.4, patch_artist=True, manage_ticks=False,
               boxprops=dict(facecolor="#BFE4DE", edgecolor=TEAL),
               medianprops=dict(color=INK, linewidth=2),
               whiskerprops=dict(color=TEAL), capprops=dict(color=TEAL),
               flierprops=dict(marker="o", markersize=3, markeredgecolor=TEAL, markerfacecolor="white"))
        ax.text(x + .24, median, f"{median:.3f}" if median < 1 else f"{median:.2f}",
                va="center", color=INK, weight="bold", fontsize=10)
    ax.set_yscale("log")
    ax.set_yticks([.1, 1, 10, 100, 1000])
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_xticks(range(4), [r["model"] for r in rows])
    ax.set_xlim(-.5, 3.68)
    ax.tick_params(which="both", length=0, pad=7, colors=INK)
    ax.grid(axis="y", color="#DEE7EB")
    fig.text(.06, .045, "Boxes span the 20th–80th percentiles. Whisker cutoffs are the 10th and 90th. Labels show medians.",
             color=SLATE, size=10)
    finish(fig, 9)


if __name__ == "__main__":
    with plt.rc_context({"axes.axisbelow": True, **{f"axes.spines.{s}": False for s in ("left", "right", "top", "bottom")}}):
        counts()
        groups()
        timing()
