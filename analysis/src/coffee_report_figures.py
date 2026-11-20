"""Render the 2025 coffee analysis report from the verified server CSV outputs."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import pandas as pd


def main():
    root = Path(__file__).resolve().parents[2]
    folder = root / "workspace/coffee-sales-factors"
    panel = pd.read_csv(folder / "panel.csv")
    summary = pd.read_csv(folder / "summary.csv")
    fonts = {font.name for font in font_manager.fontManager.ttflist}
    for name in ("AppleGothic", "Malgun Gothic", "Noto Sans CJK KR", "NanumGothic"):
        if name in fonts:
            plt.rcParams["font.family"] = name
            break
    else:
        raise RuntimeError("한글 글꼴이 필요합니다 (Noto Sans CJK KR 등).")
    plt.rcParams.update({"axes.unicode_minus": False, "font.size": 12})
    images = []
    fig, ax = plt.subplots(figsize=(9, 4.8))
    coverage = panel.groupby("quarter").sales_won.agg(["count", "size"])
    labels = [f"{q % 10}분기" for q in coverage.index]
    ax.bar(labels, coverage["count"], color="#236962", label="매출 관측")
    missing = coverage["size"] - coverage["count"]
    ax.bar(labels, missing, bottom=coverage["count"], color="#dce5e4", label="매출 행 누락")
    for i, (valid, absent) in enumerate(zip(coverage["count"], missing)):
        ax.text(i, valid / 2, str(valid), ha="center", color="white")
        ax.text(i, valid + absent / 2, str(absent), ha="center")
    ax.set(ylabel="상권 수 (곳)", title="2025년 서울 커피·음료 골목상권의 분기별 매출 관측 범위")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.09), ncol=2, frameon=False)
    images.append((fig, "coverage.png"))
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.6), sharey=True)
    groups = ["at_or_below_median", "above_median", "all"]
    for ax, (factor, title) in zip(axes, [
        ("stores_per_1", "전체 점포 수 변화"), ("franchise_share_per_10pp", "프랜차이즈 비중 변화")
    ]):
        for quarter, offset, color in [(20253, 0.14, "#236962"), (20254, -0.14, "#a44e27")]:
            data = summary.query("factor == @factor and quarter == @quarter").set_index("baseline_group").loc[groups]
            y = [i + offset for i in range(len(groups))]
            ax.scatter(data.factor_correlation, y, color=color, label=f"{quarter % 10}분기")
            for x, pos in zip(data.factor_correlation, y):
                ax.annotate(f"{x:.3f}", (x, pos), xytext=(6, 0), textcoords="offset points", va="center", fontsize=10)
        ax.axvline(0, color="#697675", linewidth=0.8, zorder=0)
        ax.set(xlim=(-0.2, 0.23), ylim=(-0.55, 2.55), title=title, xlabel="피어슨 상관계수")
        ax.set_yticks(range(3), ["직전 매출 중앙값 이하", "직전 매출 중앙값 초과", "전체"])
    axes[1].legend(loc="lower right", frameon=False, fontsize=10)
    fig.suptitle("앞 분기 점포 구성 변화와 다음 분기 추정매출 변화")
    images.append((fig, "correlations.png"))
    captions = {
        "coverage.png": "서울시 추정매출·점포 2025년 자료   |   분기별 기준 1,030곳",
        "correlations.png": "서울시 추정매출·점포 2025년 자료   |   3분기 683곳 · 4분기 678곳   |   탐색적 관련성",
    }
    for fig, filename in images:
        fig.tight_layout(rect=(0, 0.07, 1, 1))
        fig.text(0.5, 0.025, captions[filename], ha="center", fontsize=10, color="#465451")
        fig.savefig(folder / filename, dpi=200, facecolor="white")
        plt.close(fig)


if __name__ == "__main__":
    main()
