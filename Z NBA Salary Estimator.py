import streamlit as st
import pandas as pd
import altair as alt

# === Load data ===
st.title("\U0001F3C0 NBA 2026 Salary Estimator")
st.caption("Interactively explore estimated player value based on EPM, BPM, and LEBRON metrics.")

@st.cache_data
def load_data():
    df = pd.read_csv("predicted_2026_rf_with_info_v2.csv")
    if "actual_salary" in df.columns:
        df["actual_salary"] = (
            df["actual_salary"]
            .astype(str)
            .str.replace("[$,]", "", regex=True)
            .astype(float)
        )
    return df

df = load_data()

# === Sidebar controls ===
st.sidebar.header("Weight Settings")
epm_weight = st.sidebar.slider("EPM Weight", 0.0, 1.0, 0.33, 0.01)
bpm_weight = st.sidebar.slider("BPM Weight", 0.0, 1.0, 0.33, 0.01)
lebron_weight = st.sidebar.slider("LEBRON Weight", 0.0, 1.0, 0.34, 0.01)

# Normalize weights to sum to 1
total_weight = epm_weight + bpm_weight + lebron_weight
if total_weight == 0:
    st.sidebar.error("Total weight cannot be 0.")
    st.stop()

epm_weight /= total_weight
bpm_weight /= total_weight
lebron_weight /= total_weight

# === Compute estimated salary ===
salary_cap_total = 154_600_000 * 30
value_per_win = salary_cap_total / 1230

if {"epm_wins_2026", "bpm_wins_2026", "lebron_wins_2026"}.issubset(df.columns):
    df["estimated_wins"] = (
        df["epm_wins_2026"] * epm_weight +
        df["bpm_wins_2026"] * bpm_weight +
        df["lebron_wins_2026"] * lebron_weight
    )
    df["estimated_salary"] = (df["estimated_wins"] * value_per_win).round(2)

# === Add salary difference column ===
if "actual_salary" in df.columns and "estimated_salary" in df.columns:
    df["salary_diff"] = (df["estimated_salary"] - df["actual_salary"]).round(2)

# === Sorting and filtering ===
with st.sidebar:
    sort_col = st.selectbox("Sort by", [
        "estimated_salary", "estimated_wins", "player_name", "age",
        "team_alias", "pos_text", "salary_diff"
    ])
    sort_asc = st.checkbox("Sort ascending", False)
    team_filter = st.multiselect("Filter by team", sorted(df["team_alias"].dropna().unique()))
    min_age, max_age = int(df["age"].min()), int(df["age"].max())
    age_range = st.slider("Age range", min_age, max_age, (min_age, max_age))
    position_filter = st.multiselect("Filter by position", sorted(df["pos_text"].dropna().unique()))
    top_n_diff = st.slider("Show top N over/underpaid", 5, 30, 10)

# === Apply filters ===
filtered_df = df.copy()
if team_filter:
    filtered_df = filtered_df[filtered_df["team_alias"].isin(team_filter)]
if position_filter:
    filtered_df = filtered_df[filtered_df["pos_text"].isin(position_filter)]
filtered_df = filtered_df[filtered_df["age"].between(*age_range)]
filtered_df = filtered_df.sort_values(by=sort_col, ascending=sort_asc)

# === Show table ===
st.subheader("\U0001F50D Estimated Player Salaries")
styled_table = filtered_df.reset_index(drop=True).style.format({
    "estimated_salary": "${:,.2f}",
    "actual_salary": "${:,.2f}",
    "salary_diff": "${:,.2f}"
}).applymap(
    lambda x: "color: green" if isinstance(x, (int, float)) and x > 0 else ("color: red" if isinstance(x, (int, float)) and x < 0 else ""),
    subset=["salary_diff"]
)
st.dataframe(styled_table)

# === Player search ===
st.subheader("\U0001F4CC Look up a player")
player_input = st.text_input("Enter player name (case-insensitive)")
if player_input:
    match = df[df["player_name"].str.lower().str.contains(player_input.lower())]
    if match.empty:
        st.warning("No matching player found.")
    else:
        st.dataframe(match.reset_index(drop=True))

# === Export ===
st.download_button("Download CSV", data=filtered_df.to_csv(index=False), file_name="nba_2026_salary_projection.csv")

# === Chart 1: Top 10 Salaries ===
st.subheader("\U0001F4B0 Top 10 Players by Estimated Salary")
top_salary_df = filtered_df.sort_values("estimated_salary", ascending=False).head(10)
bar_chart = alt.Chart(top_salary_df).mark_bar().encode(
    x=alt.X('player_name:N', sort='-y', title='Player'),
    y=alt.Y('estimated_salary:Q', title='Estimated Salary ($)'),
    tooltip=['player_name', 'estimated_salary']
).properties(width=700, height=450)

st.altair_chart(bar_chart)

# === Chart 2: Overpaid vs Underpaid ===
st.subheader("\U0001F4B8 Overpaid vs Underpaid Players")
salary_diff_plot = filtered_df.dropna(subset=["salary_diff"]).sort_values("salary_diff")
top_diff_df = pd.concat([
    salary_diff_plot.head(top_n_diff),
    salary_diff_plot.tail(top_n_diff)
])

overpaid_chart = alt.Chart(top_diff_df).mark_bar().encode(
    x=alt.X("salary_diff:Q", title="Salary Difference ($)", scale=alt.Scale(zero=False)),
    y=alt.Y("player_name:N", sort="-x", title="Player"),
    color=alt.condition(
        alt.datum.salary_diff > 0,
        alt.value("green"),
        alt.value("red")
    ),
    tooltip=[
        alt.Tooltip("player_name", title="Player"),
        alt.Tooltip("salary_diff", title="Diff", format="$,.2f"),
        alt.Tooltip("estimated_salary", title="Predicted", format="$,.2f"),
        alt.Tooltip("actual_salary", title="Actual", format="$,.2f")
    ]
).properties(
    width=700,
    height=500,
    title=f"Top {top_n_diff} Most Overpaid and Underpaid Players"
)

st.altair_chart(overpaid_chart)

# === Chart 3: Team Salary Differences ===
st.subheader("\U0001F465 Team Salary Differences")
team_diff = df.groupby("team_alias")[["salary_diff", "estimated_salary", "actual_salary"]].sum().reset_index()
team_diff_sorted = team_diff.sort_values("salary_diff")
team_top_diff = pd.concat([
    team_diff_sorted.head(5),
    team_diff_sorted.tail(5)
])

team_chart = alt.Chart(team_top_diff).mark_bar().encode(
    x=alt.X("salary_diff:Q", title="Total Salary Difference ($)"),
    y=alt.Y("team_alias:N", sort="-x", title="Team"),
    color=alt.condition(
        alt.datum.salary_diff > 0,
        alt.value("green"),
        alt.value("red")
    ),
    tooltip=[
        alt.Tooltip("team_alias", title="Team"),
        alt.Tooltip("salary_diff", title="Diff", format="$,.2f"),
        alt.Tooltip("estimated_salary", title="Predicted", format="$,.2f"),
        alt.Tooltip("actual_salary", title="Actual", format="$,.2f")
    ]
).properties(width=700, height=500)

st.altair_chart(team_chart)

# === Chart 4: Salary Difference by Age ===
age_diff = df.groupby("age").agg(
    total_diff=("salary_diff", "sum"),
    count=("player_name", "count"),
    avg_diff=("salary_diff", "mean"),
    avg_estimated=("estimated_salary", "mean"),
    avg_actual=("actual_salary", "mean")
).reset_index()

age_chart = alt.Chart(age_diff).mark_bar().encode(
    x=alt.X("age:O", title="Age"),
    y=alt.Y("total_diff:Q", title="Total Salary Difference ($)"),
    color=alt.condition(
        alt.datum.total_diff > 0,
        alt.value("green"),
        alt.value("red")
    ),
    tooltip=[
        "age",
        alt.Tooltip("count", title="Player Count"),
        alt.Tooltip("total_diff", title="Total Diff ($)", format=",.2f"),
        alt.Tooltip("avg_diff", title="Avg Diff ($)", format=",.2f"),
        alt.Tooltip("avg_estimated", title="Avg Estimated ($)", format=",.2f"),
        alt.Tooltip("avg_actual", title="Avg Actual ($)", format=",.2f")
    ]
).properties(width=700, height=500)
st.altair_chart(age_chart)

# === Chart 5: Salary Difference by Position ===
pos_diff = df.groupby("pos_text").agg(
    total_diff=("salary_diff", "sum"),
    count=("player_name", "count"),
    avg_diff=("salary_diff", "mean"),
    avg_estimated=("estimated_salary", "mean"),
    avg_actual=("actual_salary", "mean")
).reset_index()

pos_chart = alt.Chart(pos_diff).mark_bar().encode(
    x=alt.X("pos_text:N", title="Position"),
    y=alt.Y("total_diff:Q", title="Total Salary Difference ($)"),
    color=alt.condition(
        alt.datum.total_diff > 0,
        alt.value("green"),
        alt.value("red")
    ),
    tooltip=[
        "pos_text",
        alt.Tooltip("count", title="Player Count"),
        alt.Tooltip("total_diff", title="Total Diff ($)", format=",.2f"),
        alt.Tooltip("avg_diff", title="Avg Diff ($)", format=",.2f"),
        alt.Tooltip("avg_estimated", title="Avg Estimated ($)", format=",.2f"),
        alt.Tooltip("avg_actual", title="Avg Actual ($)", format=",.2f")
    ]
).properties(width=700, height=500)
st.altair_chart(pos_chart)
