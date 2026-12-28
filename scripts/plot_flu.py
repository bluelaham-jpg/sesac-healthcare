"""목적: 2017~2026년 독감 신호 전체를 한 장에 그려 유행의 시기·크기·원인·부담을 본다."""
import matplotlib.pyplot as plt
import pandas as pd

# 목적: 한글과 음수 부호가 깨지지 않게 한다(Windows)
plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False

# 목적: 484주를 시간순 그대로 읽고, 절기 시작 위치를 x축 눈금으로 쓴다
df = pd.read_csv("data/processed/day17_flu_weekly.csv")
x = df.index
starts = df.groupby("절기", sort=False).head(1).index
seasons = df["절기"].unique()

fig, ax = plt.subplots(4, 1, figsize=(16, 20), constrained_layout=True)

# 목적 ①: ILI가 유행기준을 넘은 기간을 찾는다 → 언제, 얼마나 크게 유행했나
ax[0].plot(x, df["ILI"], color="tab:blue", label="ILI")
ax[0].step(x, df["유행기준"], where="mid", color="gray", ls="--", label="유행기준")
ax[0].fill_between(x, df["유행기준"], df["ILI"], where=df["ILI"] > df["유행기준"],
                   color="tab:red", alpha=0.3, label="기준 초과")
ax[0].set(title="① ILI와 유행기준", ylabel="외래 1,000명당")

# 목적 ②: 바이러스 검출률을 본다 → ILI 상승이 정말 독감 때문인가
ax[1].plot(x, df["검출률_의원"], color="tab:orange", label="검출률(의원 K-RISS)")
ax[1].axhline(5, color="gray", ls="--", label="5%(2026-2027절기 도입, 이전은 소급)")
ax[1].set(title="② 인플루엔자 바이러스 검출률", ylabel="%")

# 목적 ③: 입원과 응급실을 본다 → 의료 부담도 함께 커졌나
ax[2].plot(x, df["입원_ARI_인플"], color="tab:green", label="ARI 입원(왼쪽 축)")
ax[2].set(title="③ 인플루엔자 입원·응급실 환자", ylabel="입원(명)")
er = ax[2].twinx()
er.plot(x, df["응급실_인플"], color="tab:purple", alpha=0.6, label="응급실(오른쪽 축)")
er.set_ylabel("응급실(명)")
er.legend(loc="upper center")

for a in ax[:3]:
    a.set_xticks(starts, seasons)
    a.grid(axis="x", alpha=0.4)
    a.legend(loc="upper left")

# 목적 ④: 절기를 같은 주끼리 줄 세운다 → 유행 시작이 빨라졌나
weeks = [*range(36, 54), *range(1, 36)]
heat = df.pivot(index="절기", columns="주", values="ILI").reindex(columns=weeks)
im = ax[3].imshow(heat, aspect="auto", cmap="YlOrRd")
ax[3].set_xticks(range(0, 53, 4), [f"{w}주" for w in weeks[::4]])
ax[3].set_yticks(range(len(heat)), heat.index)
ax[3].set_title("④ 절기 × 주 ILI (흰 칸 = 값 없음)")
fig.colorbar(im, ax=ax[3], label="ILI")

fig.savefig("reports/figures/day17_flu_all.png", dpi=150)

# 목적: 아래 인사이트의 숫자를 눈대중이 아니라 계산으로 확인한다
over = df[df["ILI"] > df["유행기준"]].groupby("절기", sort=False)["주"].first()
peak = df.loc[df.groupby("절기", sort=False)["ILI"].idxmax(), ["절기", "주", "ILI"]].set_index("절기")
print(peak.assign(첫_초과주=over).to_string())

plt.show()