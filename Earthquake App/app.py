import streamlit as st
import pandas as pd
import requests
import time
from datetime import datetime, timedelta
import plotly.express as px
import plotly.graph_objects as go

# ── page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="QuakeWatch — Earthquake Monitoring",
    page_icon="🌍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── custom CSS ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: 700;
        letter-spacing: -0.03em;
        margin-bottom: 0.25rem;
    }
    .sub-header {
        font-size: 1.1rem;
        color: #888;
        margin-bottom: 1.5rem;
    }
    div[data-testid="stMetric"] {
        background: #0d1117;
        border: 1px solid #21262d;
        border-radius: 12px;
        padding: 14px 18px;
    }
    .stDataFrame { border-radius: 10px; overflow: hidden; }
</style>
""", unsafe_allow_html=True)

# ── refresh lock (prevents double-rerun) ───────────────────────────────────────
if "refresh_lock" not in st.session_state:
    st.session_state.refresh_lock = False


# ── data fetching & caching ────────────────────────────────────────────────────
@st.cache_data(ttl=30)
def fetch_earthquake_data(url: str) -> pd.DataFrame | None:
    try:
        response = requests.get(url, timeout=20)
        response.raise_for_status()
        data = response.json()

        features = data.get("features", [])
        if not features:
            return pd.DataFrame()

        records = []
        for f in features:
            props = f.get("properties", {})
            geom = f.get("geometry", {})
            coords = geom.get("coordinates", [None, None, None])

            records.append({
                "Event ID": f.get("id", "N/A"),
                "Place": props.get("place", "Unknown"),
                "Magnitude": props.get("mag", None),
                "Depth (km)": coords[2] if len(coords) > 2 else None,
                "Latitude": coords[1] if len(coords) > 1 else None,
                "Longitude": coords[0] if len(coords) > 0 else None,
                "Time": datetime.fromtimestamp(
                    props["time"] / 1000
                ).strftime("%Y-%m-%d %H:%M:%S") if props.get("time") else "N/A",
                "Timestamp (ms)": props.get("time", None),
                "URL": props.get("url", ""),
                "Felt": props.get("felt", None),
                "MMI": props.get("mmi", None),
                "Sig": props.get("sig", None),
                "Status": props.get("status", ""),
                "Type": props.get("type", ""),
            })

        df = pd.DataFrame(records)
        df["Magnitude"] = pd.to_numeric(df["Magnitude"], errors="coerce")
        df["Depth (km)"] = pd.to_numeric(df["Depth (km)"], errors="coerce")
        df["Latitude"] = pd.to_numeric(df["Latitude"], errors="coerce")
        df["Longitude"] = pd.to_numeric(df["Longitude"], errors="coerce")

        df = df.dropna(subset=["Magnitude", "Latitude", "Longitude"])
        return df

    except requests.exceptions.RequestException as e:
        st.error(f"❌ Network error fetching data: {e}")
        return None
    except Exception as e:
        st.error(f"❌ Error processing data: {e}")
        return None


# ── time-range URL mapping ─────────────────────────────────────────────────────
def get_feed_url(time_filter: str) -> str:
    mapping = {
        "Live (Past Hour)": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_hour.geojson",
        "Past Day": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson",
        "Past Week": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_week.geojson",
        "Past Month": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_month.geojson",
    }
    return mapping.get(time_filter, mapping["Past Day"])


# ── severity colour ────────────────────────────────────────────────────────────
def severity_color(mag: float) -> str:
    if mag >= 5.0:
        return "#ff3b30"
    if mag >= 3.0:
        return "#ffcc00"
    return "#34c759"


def severity_label(mag: float) -> str:
    if mag >= 5.0:
        return "🔴 High"
    if mag >= 3.0:
        return "🟡 Moderate"
    return "🟢 Low"


# ── auto-refresh ───────────────────────────────────────────────────────────────
AUTO_REFRESH_INTERVAL = 12  # seconds

# ── SIDEBAR FILTERS ───────────────────────────────────────────────────────────
st.sidebar.title("🔎 Filters")

time_filter = st.sidebar.selectbox(
    "⏱ Time Range",
    ["Past Day", "Past Week", "Past Month", "Live (Past Hour)"],
    index=0,
)

mag_min, mag_max = st.sidebar.slider(
    "📏 Magnitude Range",
    min_value=0.0,
    max_value=10.0,
    value=(0.0, 10.0),
    step=0.1,
)

depth_min, depth_max = st.sidebar.slider(
    "🕳 Depth Range (km)",
    min_value=0,
    max_value=700,
    value=(0, 700),
    step=10,
)

region_search = st.sidebar.text_input(
    "🌐 Region / Place Search",
    placeholder="e.g. Alaska, Japan, California…",
).strip().lower()

auto_refresh = st.sidebar.checkbox(
    "🔄 Auto Refresh",
    value=False,
    help=f"Refresh every {AUTO_REFRESH_INTERVAL} seconds",
)

st.sidebar.markdown("---")
st.sidebar.markdown(
    "<small>Data: <a href='https://earthquake.usgs.gov/' target='_blank'>USGS</a></small>",
    unsafe_allow_html=True,
)

# ── MAIN HEADER ───────────────────────────────────────────────────────────────
col_title_left, col_title_right = st.columns([3, 1])
with col_title_left:
    st.markdown('<p class="main-header">🌍 QuakeWatch</p>', unsafe_allow_html=True)
    st.markdown('<p class="sub-header">Real-time global earthquake monitoring dashboard</p>', unsafe_allow_html=True)
with col_title_right:
    last_updated = datetime.now().strftime("%H:%M:%S")
    st.markdown(f"<small style='color:#888'>Last updated<br>{last_updated}</small>", unsafe_allow_html=True)

# ── FETCH DATA ────────────────────────────────────────────────────────────────
url = get_feed_url(time_filter)
with st.spinner("Fetching earthquake data…"):
    df = fetch_earthquake_data(url)

if df is None or df.empty:
    st.warning("⚠️ No earthquake data available right now. Check your connection or try a different time range.")
    if st.button("🔄 Retry", use_container_width=True):
        st.rerun()
    st.stop()

# ── APPLY FILTERS ─────────────────────────────────────────────────────────────
df_filtered = df[
    (df["Magnitude"] >= mag_min)
    & (df["Magnitude"] <= mag_max)
    & (df["Depth (km)"] >= depth_min)
    & (df["Depth (km)"] <= depth_max)
].copy()

if region_search:
    df_filtered = df_filtered[
        df_filtered["Place"].str.lower().str.contains(region_search, na=False)
    ]

# ── KPI METRICS ───────────────────────────────────────────────────────────────
total_eq = len(df_filtered)
max_mag = df_filtered["Magnitude"].max() if not df_filtered.empty else 0.0
avg_mag = df_filtered["Magnitude"].mean() if not df_filtered.empty else 0.0
max_depth = df_filtered["Depth (km)"].max() if not df_filtered.empty else 0.0

kpi1, kpi2, kpi3, kpi4 = st.columns(4)
kpi1.metric("📊 Total Events", f"{total_eq:,}")
kpi2.metric("💥 Max Magnitude", f"{max_mag:.1f}", delta=severity_label(max_mag))
kpi3.metric("📈 Avg Magnitude", f"{avg_mag:.2f}")
kpi4.metric("🕳 Max Depth (km)", f"{max_depth:.0f}")

st.markdown("---")

# ── ALERT SYSTEM ──────────────────────────────────────────────────────────────
if not df_filtered.empty:
    strong = df_filtered[df_filtered["Magnitude"] >= 5.0]
    moderate = df_filtered[(df_filtered["Magnitude"] >= 3.0) & (df_filtered["Magnitude"] < 5.0)]

    if not strong.empty:
        top_eq = strong.loc[strong["Magnitude"].idxmax()]
        st.error(
            f"🔴 **STRONG EARTHQUAKE ALERT** — M{top_eq['Magnitude']:.1f} "
            f"near {top_eq['Place']} ({top_eq['Time']})"
        )
    elif not moderate.empty:
        st.warning(
            f"🟡 **Moderate seismic activity detected** — "
            f"{len(moderate)} earthquake(s) between M3.0–M4.9 in the selected region."
        )
    else:
        st.success("🟢 All detected earthquakes are below M3.0. No significant seismic activity reported.")

st.markdown("")

# ── MAP SECTION ───────────────────────────────────────────────────────────────
map_col1, map_col2 = st.columns([3, 1])

with map_col1:
    st.subheader("🗺 Earthquake Map")

    if df_filtered.empty:
        st.info("No earthquakes match current filters. Adjust filters to see events on the map.")
    else:
        df_map = df_filtered.copy()
        df_map["Color"] = df_map["Magnitude"].apply(lambda m: severity_color(m))
        df_map["Size"] = df_map["Magnitude"] * 4
        df_map["Severity"] = df_map["Magnitude"].apply(severity_label)

        fig = go.Figure()

        for sev in df_map["Severity"].unique():
            sub = df_map[df_map["Severity"] == sev]
            fig.add_trace(
                go.Scattergeo(
                    lon=sub["Longitude"],
                    lat=sub["Latitude"],
                    mode="markers",
                    marker=dict(
                        size=sub["Size"],
                        color=severity_color(
                            sub["Magnitude"].iloc[0]
                        ),
                        opacity=0.8,
                        line=dict(width=1, color="white"),
                    ),
                    name=sev,
                    hovertemplate=(
                        "<b>%{text}</b><br>"
                        "Mag: %{customdata[0]:.1f}<br>"
                        "Depth: %{customdata[1]:.0f} km<br>"
                        "Place: %{customdata[2]}<br>"
                        "Time: %{customdata[3]}<br>"
                        "<extra></extra>"
                    ),
                    text=sub["Place"],
                    customdata=sub[["Magnitude", "Depth (km)", "Place", "Time"]].values,
                )
            )

        fig.update_layout(
            geo=dict(
                projection_type="natural earth",
                showland=True,
                landcolor="#1a1a2e",
                countrycolor="#333",
                showocean=True,
                oceancolor="#0d1117",
                showframe=False,
                showcoastlines=True,
                coastlinecolor="#444",
            ),
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=0,
                xanchor="center",
                x=0.5,
                font=dict(size=11),
            ),
            margin=dict(l=0, r=0, t=0, b=0),
            height=520,
            paper_bgcolor="#0d1117",
            font=dict(color="#e0e0e0"),
        )

        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

        with map_col2:
            st.subheader("Legend")
            st.markdown(
                """
                <div style="line-height:2">
                🔴 M ≥ 5.0 — High<br>
                🟡 M 3.0–4.9 — Moderate<br>
                🟢 M < 3.0 — Low
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown("---")
            st.caption(
                f"Showing **{total_eq}** of **{len(df)}** total events\n\n"
                f"Circle size ∝ magnitude"
            )

st.markdown("---")

# ── ANALYTICS SECTION ─────────────────────────────────────────────────────────
st.subheader("📊 Analytics")

if df_filtered.empty or len(df_filtered) < 2:
    st.info("Not enough data for analytics. Relax your filters.")
else:
    chart_col1, chart_col2 = st.columns(2)

    with chart_col1:
        st.markdown("**Magnitude Distribution**")
        bins = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
        labels = ["0-1", "1-2", "2-3", "3-4", "4-5", "5-6", "6-7", "7-8", "8-9", "9-10"]
        df_bins = df_filtered.copy()
        df_bins["Mag Bin"] = pd.cut(
            df_bins["Magnitude"], bins=bins, labels=labels, include_lowest=True
        )
        hist_df = df_bins["Mag Bin"].value_counts().sort_index().reset_index()
        hist_df.columns = ["Magnitude Range", "Count"]

        bar_colors = []
        for label in hist_df["Magnitude Range"]:
            lo = float(label.split("-")[0])
            bar_colors.append(severity_color(lo))

        fig_hist = px.bar(
            hist_df,
            x="Magnitude Range",
            y="Count",
            color="Magnitude Range",
            color_discrete_sequence=bar_colors,
            text="Count",
        )
        fig_hist.update_traces(
            hovertemplate="Range: %{x}<br>Count: %{y}<extra></extra>",
            textposition="outside",
        )
        fig_hist.update_layout(
            xaxis_title="Magnitude",
            yaxis_title="Count",
            showlegend=False,
            height=320,
            paper_bgcolor="#0d1117",
            plot_bgcolor="#161b22",
            font=dict(color="#e0e0e0"),
            margin=dict(l=10, r=10, t=10, b=30),
        )
        st.plotly_chart(fig_hist, use_container_width=True, config={"displayModeBar": False})

    with chart_col2:
        st.markdown("**Depth vs magnitude**")
        scatter_colors = df_filtered["Magnitude"].apply(severity_color)
        fig_scatter = px.scatter(
            df_filtered,
            x="Depth (km)",
            y="Magnitude",
            color="Magnitude",
            color_continuous_scale=[
                [0.0, "#34c759"],
                [0.3, "#34c759"],
                [0.5, "#ffcc00"],
                [0.7, "#ffcc00"],
                [1.0, "#ff3b30"],
            ],
            range_color=[0, max(df_filtered["Magnitude"])],
            hover_data=["Place", "Time"],
            height=320,
        )
        fig_scatter.update_traces(
            marker=dict(size=8, opacity=0.8, line=dict(width=1, color="white")),
        )
        fig_scatter.add_hline(
            y=3.0,
            line_dash="dash",
            line_color="#ffcc00",
            annotation_text="M3.0",
            annotation_font=dict(color="#ffcc00", size=10),
        )
        fig_scatter.add_hline(
            y=5.0,
            line_dash="dash",
            line_color="#ff3b30",
            annotation_text="M5.0",
            annotation_font=dict(color="#ff3b30", size=10),
        )
        fig_scatter.update_layout(
            xaxis_title="Depth (km)",
            yaxis_title="Magnitude",
            paper_bgcolor="#0d1117",
            plot_bgcolor="#161b22",
            font=dict(color="#e0e0e0"),
            margin=dict(l=10, r=10, t=10, b=30),
            coloraxis_showscale=False,
        )
        st.plotly_chart(fig_scatter, use_container_width=True, config={"displayModeBar": False})

    # ── additional summary stats ──────────────────────────────────────────────
    stats_col1, stats_col2, stats_col3 = st.columns(3)
    with stats_col1:
        shallow = len(df_filtered[df_filtered["Depth (km)"] <= 70])
        st.metric("Shallow (< 70 km)", f"{shallow} ({shallow/max(total_eq,1)*100:.0f}%)")
    with stats_col2:
        deep = len(df_filtered[df_filtered["Depth (km)"] >= 300])
        st.metric("Deep (≥ 300 km)", f"{deep} ({deep/max(total_eq,1)*100:.0f}%)")
    with stats_col3:
        felt = len(df_filtered[df_filtered["Felt"].notna() & (df_filtered["Felt"] > 0)])
        st.metric("Felt Reports", f"{felt}")

st.markdown("---")

# ── DATA TABLE ────────────────────────────────────────────────────────────────
with st.expander("📋 Full Earthquake Data Table", expanded=False):
    table_cols = [
        "Time",
        "Place",
        "Magnitude",
        "Depth (km)",
        "Latitude",
        "Longitude",
        "Felt",
        "URL",
    ]
    table_df = df_filtered[table_cols].sort_values("Magnitude", ascending=False).reset_index(drop=True)
    table_df.index = table_df.index + 1

    st.dataframe(
        table_df,
        use_container_width=True,
        height=450,
        column_config={
            "Magnitude": st.column_config.NumberColumn("Magnitude", format="%.1f"),
            "Depth (km)": st.column_config.NumberColumn("Depth (km)", format="%.1f"),
            "Latitude": st.column_config.NumberColumn("Latitude", format="%.3f"),
            "Longitude": st.column_config.NumberColumn("Longitude", format="%.3f"),
            "URL": st.column_config.LinkColumn("USGS Link"),
        },
    )

# ── EXPORT ────────────────────────────────────────────────────────────────────
st.markdown("---")
export_col1, export_col2 = st.columns([3, 1])
with export_col1:
    csv = df_filtered.to_csv(index=False).encode("utf-8")
    filename = f"quake_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    st.download_button(
        label="📥 Download Filtered Data as CSV",
        data=csv,
        file_name=filename,
        mime="text/csv",
        use_container_width=True,
    )
with export_col2:
    st.caption(f" CSV contains **{len(df_filtered)}** rows")

# ── AUTO REFRESH ──────────────────────────────────────────────────────────────
if auto_refresh:
    if not st.session_state.refresh_lock:
        st.session_state.refresh_lock = True
        time.sleep(AUTO_REFRESH_INTERVAL)
        st.rerun()
    st.session_state.refresh_lock = False
else:
    st.session_state.refresh_lock = False
