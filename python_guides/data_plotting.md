<!-- keywords: matplotlib, seaborn, plot, chart, graph, visualization, histogram, bar chart, line chart, scatter, pie, boxplot, heatmap, subplots, savefig, plt, axes, labels, title, legend, figure, dashboard, colors, dpi -->
# Charts: matplotlib and seaborn

Install: python -m pip install matplotlib seaborn
```python
import matplotlib
matplotlib.use("Agg")            # no window (for scripts that only save images); remove to pop up a window
import matplotlib.pyplot as plt
import seaborn as sns
import pandas as pd

df = pd.read_csv("sales.csv")

fig, ax = plt.subplots(figsize=(8, 5))                  # always create fig/ax explicitly
by_city = df.groupby("city")["total"].sum().sort_values()
ax.barh(by_city.index, by_city.values, color="#4C78A8")  # horizontal bars read long labels well
ax.set_title("Revenue by city")
ax.set_xlabel("Revenue (INR)")
ax.bar_label(ax.containers[0], fmt="%.0f", padding=3)    # numbers on the bars
ax.spines[["top", "right"]].set_visible(False)
fig.tight_layout()
fig.savefig("revenue_by_city.png", dpi=150)              # save BEFORE plt.show()
plt.close(fig)
```

## Which chart
- Compare categories: bar (sorted). Trend over time: line. Distribution: histogram / boxplot. Relationship of two numbers: scatter. Share of a total (few parts): bar or pie (max 5 slices). Two categories + number: heatmap of a pivot table.

## Recipes
```python
ax.plot(df["date"], df["total"], marker="o"); fig.autofmt_xdate()                       # line over time
ax.hist(df["total"], bins=20, edgecolor="white")                                       # histogram
ax.scatter(df["price"], df["qty"], alpha=0.6)                                          # scatter
sns.boxplot(data=df, x="city", y="total", ax=ax)                                       # distribution per group
sns.heatmap(df.pivot_table(index="city", columns="month", values="total"), annot=True, fmt=".0f", cmap="Blues", ax=ax)
sns.barplot(data=df, x="city", y="total", estimator="sum", errorbar=None, ax=ax)
fig, axes = plt.subplots(1, 2, figsize=(12, 4)); axes[0].plot(x, y); axes[1].bar(k, v)  # side by side
ax.legend(); ax.grid(alpha=0.3); ax.set_ylim(0); ax.tick_params(axis="x", rotation=45)
df.plot(kind="bar", x="city", y="total")                                                # quick pandas plot
```
## Good chart habits
Clear title, labelled axes with units, sorted bars, readable fonts (>= 10pt), start bar charts at zero, few colours, no 3D, do not truncate axes to exaggerate. Save PNG at dpi=150 and LOOK at the image to check overlap and cut-off labels.
- Blank plot in a script: plt.show() missing or Agg backend; saved blank image: savefig was after show().
- Inside Tkinter: use FigureCanvasTkAgg from matplotlib.backends.backend_tkagg.
- Power BI / Tableau are the class tools; Python charts are for quick checks and reports.
