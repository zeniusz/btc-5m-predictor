"""BTC 5m Predictor: live dashboard.  Run with:  streamlit run app.py"""

from datetime import UTC, datetime

import plotly.graph_objects as go
import streamlit as st

from predictor import INTERVAL_MINUTES, fetch_snapshot

st.set_page_config(page_title="BTC 5m Predictor", page_icon=":material/candlestick_chart:", layout="wide")

st.markdown(
    """
<style>
.stApp { background: #0b0b16; font-variant-numeric: tabular-nums; }
#MainMenu, footer, header { visibility: hidden; }
.block-container { padding-top: 1rem; }
.topbar { display:flex; flex-wrap:wrap; align-items:center; gap:.4rem 1.5rem; padding:.55rem 0;
  border-bottom:1px solid #2b2b4a; color:#9aa0b8; font-size:.85rem; }
.topbar h1 { font-size:1.05rem; font-weight:700; color:#f4f4fa; margin:0; padding:0; }
.topbar .status { margin-left:auto; }
.topbar + div, .topbar { margin-bottom:.4rem; }
.card { background:#16162e; border:1px solid #2b2b4a; border-radius:8px; padding:1rem 1.2rem; min-height:9.5rem; }
.label { color:#8a8fb0; font-size:.85rem; }
.big { font-size:clamp(1.6rem,2.4vw,2.4rem); white-space:nowrap; font-weight:700; color:#fff; line-height:1.2; }
.up { color:#22e39b; }
.down { color:#ff5470; }
.sub { color:#9aa0b8; font-size:.85rem; }
.live { display:inline-block; width:8px; height:8px; border-radius:50%; background:#22e39b; margin-right:.4rem; }
.bar { position:relative; height:6px; background:#26264a; border-radius:3px; margin-top:.8rem; }
.bar i { position:absolute; top:0; bottom:0; border-radius:3px; }
.bar b { position:absolute; left:50%; top:-3px; width:1px; height:12px; background:#8a8fb0; }
.scale { display:flex; justify-content:space-between; color:#8a8fb0; font-size:.72rem; margin-top:.25rem; }
.disc { color:#8a8fb0; font-size:.78rem; text-align:center; padding:1.5rem 0 1rem; }
</style>
""",
    unsafe_allow_html=True,
)

if "history" not in st.session_state:
    st.session_state.history = []  # resolved predictions
    st.session_state.pending = None  # prediction for the running window


def update_scoreboard(snap):
    """Lock one call per window, then grade it after the window closes."""
    pending = st.session_state.pending
    if pending and snap.interval_start > pending["start"]:
        went_up = snap.open_price >= pending["open"]
        pending["actual"] = "UP" if went_up else "DOWN"
        pending["hit"] = pending["actual"] == pending["direction"]
        st.session_state.history.insert(0, pending)
        st.session_state.history = st.session_state.history[:50]
        pending = None
    if pending is None or snap.interval_start > pending["start"]:
        pending = {
            "start": snap.interval_start,
            "open": snap.open_price,
            "direction": snap.direction,
            "confidence": snap.confidence,
        }
    st.session_state.pending = pending


def score_bar(score):
    """Diverging bar from -100 (bearish) to +100 (bullish)."""
    width = min(abs(score), 1) * 50
    left = 50 if score >= 0 else 50 - width
    color = "#22e39b" if score >= 0 else "#ff5470"
    return (
        f'<div class="bar" role="img" aria-label="Signal score {score * 100:+.0f} of 100">'
        f'<i style="left:{left:.1f}%;width:{width:.1f}%;background:{color}"></i><b></b></div>'
        '<div class="scale"><span>-100</span><span>0</span><span>+100</span></div>'
    )


def sparkline(snap):
    up = snap.closes[-1] >= snap.open_price
    color = "#22e39b" if up else "#ff5470"
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=snap.times,
            y=snap.closes,
            mode="lines",
            line=dict(color=color, width=1.5),
            fill="tozeroy",
            fillcolor="rgba(34,227,155,.07)" if up else "rgba(255,84,112,.07)",
        )
    )
    fig.add_hline(
        y=snap.open_price,
        line_dash="dot",
        line_color="#8a8fb0",
        annotation_text="window open",
        annotation_position="top left",
        annotation_font_color="#8a8fb0",
    )
    fig.add_annotation(
        x=1,
        xref="paper",
        xanchor="left",
        y=snap.price,
        text=f"{snap.price:,.0f}",
        showarrow=False,
        bgcolor=color,
        font=dict(color="#0b0b16", size=12),
    )
    lo, hi = min(snap.closes), max(snap.closes)
    pad = (hi - lo) * 0.15 or 1
    axis = dict(color="#8a8fb0", tickfont=dict(size=12))
    fig.update_layout(
        height=320,
        margin=dict(l=0, r=60, t=10, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        xaxis=dict(showgrid=False, **axis),
        yaxis=dict(range=[lo - pad, hi + pad], side="right", gridcolor="#26264a", griddash="dot", tickformat=",.0f", **axis),
    )
    return fig


@st.fragment(run_every=2)
def live_panel():
    try:
        snap = fetch_snapshot()
    except Exception as e:  # network hiccup / rate limit: keep the page alive
        st.warning(f"Waiting for Binance… ({type(e).__name__})")
        return
    update_scoreboard(snap)

    secs = max(0, int((snap.interval_end - datetime.now(UTC)).total_seconds()))
    cls = "up" if snap.direction == "UP" else "down"
    arrow = "↑" if snap.direction == "UP" else "↓"

    clock = f"{secs // 60}:{secs % 60:02d}"
    st.markdown(
        f"""<div class="topbar"><h1>BTC 5-Minute Predictor</h1><span>BTC / USDT · Binance</span>
        <span>Window closes in {clock}</span><span class="status"><span class="live"></span>Connected</span></div>""",
        unsafe_allow_html=True,
    )

    c1, c2, c3 = st.columns([1, 1.2, 1])
    with c1:
        st.markdown(
            f"""<div class="card"><div class="label">Price</div>
        <div class="big">${snap.price:,.2f}</div>
        <div class="sub">{snap.momentum_pct:+.3f}% since window open · ${snap.open_price:,.2f}</div></div>""",
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            f"""<div class="card"><div class="label">Prediction · next {INTERVAL_MINUTES} min</div>
        <div class="big {cls}">{arrow} {snap.direction}</div>
        <div class="sub">Signal strength {snap.confidence}/99 (not a win probability)</div>
        {score_bar(snap.score)}</div>""",
            unsafe_allow_html=True,
        )
    with c3:
        h = st.session_state.history
        if h:
            hits = sum(x["hit"] for x in h)
            dots = "".join(f'<span class="{"up" if x["hit"] else "down"}">●</span>' for x in h[:12])
            body = (
                f'<div class="big">{hits / len(h) * 100:.0f}%</div>'
                f'<div class="sub">{hits} of {len(h)} windows called correctly this session</div><div>{dots}</div>'
            )
        else:
            body = f'<div class="big">No results yet</div><div class="sub">First window settles in {clock}</div>'
        st.markdown(f'<div class="card"><div class="label">Session track record</div>{body}</div>', unsafe_allow_html=True)

    st.plotly_chart(
        sparkline(snap),
        width="stretch",
        config={"displayModeBar": False},
        alt="Recent one-minute BTC price and the current five-minute window open",
    )

    m = st.columns(5)
    m[0].metric("Order book imbalance", f"{snap.imbalance:+.2f}")
    m[1].metric("Trade pressure", f"{snap.pressure:+.2f}")
    m[2].metric("VWAP deviation", f"{snap.vwap_dev:+.3f}%")
    m[3].metric("Volume spike", f"{snap.volume_spike:.1f}×")
    m[4].metric("Volatility (1m σ)", f"{snap.volatility:.3f}%")


live_panel()

st.markdown(
    '<div class="disc">Experimental, for research and education only. 5-minute price moves are extremely noisy '
    "and often close to random. Not financial advice.</div>",
    unsafe_allow_html=True,
)
