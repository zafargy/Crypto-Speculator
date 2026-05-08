import os
import concurrent.futures
import logging
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from property_finder.models import Property, RoadPriceAnalysis
from property_finder.filters import SearchCriteria, apply_filters, deduplicate
from property_finder.scrapers import rightmove, zoopla
from property_finder.enrichment import epc, schools, floorplan_analyser, land_registry

logging.basicConfig(level=logging.INFO)

st.set_page_config(
    page_title="Property Finder",
    page_icon="🏠",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Styles ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
.metric-card {
    background: #1E2530;
    border-radius: 8px;
    padding: 14px 18px;
    margin-bottom: 8px;
}
.tag-good { background:#1a5c38; color:#6ee7a0; padding:2px 8px; border-radius:4px; font-size:0.8em; }
.tag-outstanding { background:#1a3a5c; color:#7ab8f5; padding:2px 8px; border-radius:4px; font-size:0.8em; }
.tag-unknown { background:#3a3a3a; color:#aaaaaa; padding:2px 8px; border-radius:4px; font-size:0.8em; }
.prop-price { font-size:1.4em; font-weight:700; color:#4A90D9; }
</style>
""", unsafe_allow_html=True)


# ── Sidebar: Search Controls ────────────────────────────────────────────────
with st.sidebar:
    st.title("🏠 Property Finder")
    st.caption("UK real estate search with bespoke filters")

    st.subheader("Location & Budget")
    location = st.text_input("Area / postcode", placeholder="e.g. Wimbledon, SW19")
    col1, col2 = st.columns(2)
    with col1:
        min_price = st.number_input("Min price (£)", value=200_000, step=10_000, format="%d")
    with col2:
        max_price = st.number_input("Max price (£)", value=800_000, step=10_000, format="%d")

    col3, col4 = st.columns(2)
    with col3:
        min_beds = st.number_input("Min beds", value=2, min_value=0, max_value=10)
    with col4:
        max_beds = st.number_input("Max beds", value=5, min_value=0, max_value=10)

    prop_type = st.selectbox(
        "Property type",
        ["any", "detached", "semi-detached", "terraced", "flat"],
    )

    st.subheader("Bespoke Filters")
    use_sqm = st.checkbox("Filter by floor area (sqm)")
    min_sqm = st.slider("Minimum floor area (sqm)", 50, 400, 100, disabled=not use_sqm)

    use_school = st.checkbox("Filter by school proximity")
    max_school_km = st.slider(
        "Max walk to Good/Outstanding school (km)",
        0.2, 5.0, 1.0, 0.1,
        disabled=not use_school,
    )

    use_width = st.checkbox("Filter by ground floor width (requires floorplan)")
    min_width = st.slider(
        "Minimum ground floor width (m)",
        5.0, 16.0, 9.0, 0.5,
        disabled=not use_width,
    )

    st.subheader("Data Sources")
    use_rightmove = st.checkbox("Rightmove", value=True)
    use_zoopla = st.checkbox("Zoopla", value=True)
    fetch_floorplans = st.checkbox("Fetch & analyse floorplans (slower)", value=False)

    search_btn = st.button("Search Properties", type="primary", use_container_width=True)

# ── Session State ────────────────────────────────────────────────────────────
if "properties" not in st.session_state:
    st.session_state.properties = []
if "selected_prop" not in st.session_state:
    st.session_state.selected_prop = None
if "road_analysis" not in st.session_state:
    st.session_state.road_analysis = None


# ── Helper: run search ───────────────────────────────────────────────────────
def run_search(
    location: str,
    criteria: SearchCriteria,
    use_rm: bool,
    use_zp: bool,
    fetch_fp: bool,
) -> list[Property]:
    all_props: list[Property] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        futures = {}
        if use_rm:
            futures["rightmove"] = executor.submit(
                rightmove.search,
                location,
                criteria.min_price,
                criteria.max_price,
                criteria.min_beds,
                criteria.max_beds,
                criteria.property_type,
                fetch_floorplans=fetch_fp,
            )
        if use_zp:
            futures["zoopla"] = executor.submit(
                zoopla.search,
                location,
                criteria.min_price,
                criteria.max_price,
                criteria.min_beds,
                criteria.max_beds,
                criteria.property_type,
            )
        for source, fut in futures.items():
            try:
                all_props.extend(fut.result())
            except Exception as e:
                st.warning(f"{source.capitalize()} search failed: {e}")

    all_props = deduplicate(all_props)

    epc_key = os.getenv("EPC_API_KEY")
    if epc_key:
        all_props = epc.enrich_batch(all_props, epc_key)

    all_props = schools.enrich_batch(all_props)

    if fetch_fp and os.getenv("OPENAI_API_KEY"):
        all_props = floorplan_analyser.enrich_batch(all_props)

    return apply_filters(all_props, criteria)


# ── Trigger Search ────────────────────────────────────────────────────────────
if search_btn and location:
    criteria = SearchCriteria(
        min_price=int(min_price),
        max_price=int(max_price),
        min_beds=int(min_beds),
        max_beds=int(max_beds),
        property_type=prop_type,
        min_sqm=float(min_sqm) if use_sqm else None,
        max_school_distance_km=float(max_school_km) if use_school else None,
        min_ground_floor_width_m=float(min_width) if use_width else None,
    )
    with st.spinner(f"Searching {location}..."):
        st.session_state.properties = run_search(
            location, criteria, use_rightmove, use_zoopla, fetch_floorplans
        )
    st.session_state.selected_prop = None
    st.session_state.road_analysis = None
elif search_btn and not location:
    st.sidebar.error("Please enter a location.")


# ── Main Content Area ─────────────────────────────────────────────────────────
properties: list[Property] = st.session_state.properties

if not properties and not search_btn:
    st.markdown("## Welcome to Property Finder")
    st.markdown("""
    Search UK properties with filters that the big portals don't offer:

    - **Floor area (sqm)** — from official EPC data, not agent estimates
    - **Ground floor width** — AI analysis of floorplan images to flag narrow corridor layouts
    - **School proximity** — walking distance to nearest Ofsted Good or Outstanding school
    - **Price per sqm** — Land Registry comparables to judge if the asking price is fair
    """)
    st.info("Enter a location in the sidebar and click **Search Properties** to begin.")

elif not properties and search_btn:
    st.warning("No properties found matching your criteria. Try widening the filters.")

else:
    tab_results, tab_detail, tab_analysis = st.tabs(
        ["Results", "Property Detail", "Road Price Analysis"]
    )

    # ── Tab 1: Results Table ─────────────────────────────────────────────────
    with tab_results:
        st.markdown(f"### {len(properties)} properties found")

        rows = []
        for i, p in enumerate(properties):
            school_str = "—"
            if p.nearest_school_name:
                dist_str = f"{p.nearest_school_distance_km:.1f} km"
                school_str = f"{p.nearest_school_name} ({dist_str})"

            rows.append({
                "#": i + 1,
                "Address": p.display_address,
                "Price": f"£{p.price:,}",
                "Beds": p.bedrooms,
                "Type": p.property_type.replace("-", "‑"),
                "Floor Area": f"{p.epc_floor_area_sqm:.0f} sqm" if p.epc_floor_area_sqm else "—",
                "£/sqm": f"£{p.price_per_sqm:,.0f}" if p.price_per_sqm else "—",
                "Width": f"{p.ground_floor_width_m:.1f} m" if p.ground_floor_width_m else "—",
                "Nearest School": school_str,
                "Source": p.source.capitalize(),
            })

        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True, hide_index=True)

        st.markdown("---")
        selected_idx = st.selectbox(
            "Select a property to view details",
            options=range(len(properties)),
            format_func=lambda i: f"{i+1}. {properties[i].display_address} — £{properties[i].price:,}",
        )
        col_a, col_b = st.columns(2)
        with col_a:
            if st.button("View Property Detail", use_container_width=True):
                st.session_state.selected_prop = properties[selected_idx]
                st.session_state.road_analysis = None
        with col_b:
            if st.button("Analyse Road Prices", use_container_width=True):
                prop = properties[selected_idx]
                with st.spinner(f"Fetching Land Registry data for {prop.postcode}…"):
                    st.session_state.road_analysis = land_registry.analyse_road(
                        prop, os.getenv("EPC_API_KEY")
                    )
                st.session_state.selected_prop = prop

    # ── Tab 2: Property Detail ────────────────────────────────────────────────
    with tab_detail:
        prop = st.session_state.selected_prop
        if not prop:
            st.info("Select a property in the Results tab to see details here.")
        else:
            st.markdown(f"## {prop.display_address}")
            st.markdown(f'<span class="prop-price">£{prop.price:,}</span>', unsafe_allow_html=True)

            col1, col2, col3, col4 = st.columns(4)
            col1.metric("Bedrooms", prop.bedrooms)
            col2.metric("Type", prop.property_type.replace("-", " ").title())
            col3.metric("Floor Area", f"{prop.epc_floor_area_sqm:.0f} sqm" if prop.epc_floor_area_sqm else "—")
            col4.metric("£/sqm", f"£{prop.price_per_sqm:,.0f}" if prop.price_per_sqm else "—")

            col5, col6, col7 = st.columns(3)
            col5.metric("EPC Rating", prop.epc_energy_rating or "—")
            col6.metric("Ground Floor Width", f"{prop.ground_floor_width_m:.1f} m" if prop.ground_floor_width_m else "—")
            if prop.ground_floor_width_m:
                if prop.ground_floor_width_m >= 10:
                    col7.success("Wide layout (≥ 10 m)")
                elif prop.ground_floor_width_m >= 8:
                    col7.warning(f"Moderate width ({prop.ground_floor_width_m:.1f} m)")
                else:
                    col7.error(f"Narrow layout ({prop.ground_floor_width_m:.1f} m)")

            if prop.nearest_school_name:
                rating = prop.nearest_school_rating or ""
                badge = "🌟" if "outstanding" in rating.lower() else "✅"
                st.markdown(
                    f"**Nearest Good/Outstanding school:** {badge} {prop.nearest_school_name} "
                    f"— {prop.nearest_school_distance_km:.1f} km ({rating})"
                )

            st.markdown(f"[View on {prop.source.capitalize()} ↗]({prop.url})")

            if prop.floorplan_urls:
                st.subheader("Floorplans")
                fp_cols = st.columns(min(len(prop.floorplan_urls), 2))
                for i, fp_url in enumerate(prop.floorplan_urls):
                    with fp_cols[i % 2]:
                        st.image(fp_url, use_container_width=True)
            elif prop.thumbnail_url:
                st.image(prop.thumbnail_url, width=400)

    # ── Tab 3: Road Price Analysis ────────────────────────────────────────────
    with tab_analysis:
        analysis: RoadPriceAnalysis | None = st.session_state.road_analysis
        prop = st.session_state.selected_prop

        if not analysis:
            st.info("Select a property and click **Analyse Road Prices** in the Results tab.")
        else:
            st.markdown(f"## Price Analysis: {analysis.postcode_prefix}")

            if prop and prop.price_per_sqm and analysis.median_price_per_sqm:
                asking_ppsqm = prop.price_per_sqm
                median_ppsqm = analysis.median_price_per_sqm
                diff_pct = (asking_ppsqm - median_ppsqm) / median_ppsqm * 100
                verdict = "above" if diff_pct > 0 else "below"
                st.markdown(
                    f"Asking price: **£{asking_ppsqm:,.0f}/sqm** — "
                    f"**{abs(diff_pct):.1f}% {verdict}** the road median (£{median_ppsqm:,.0f}/sqm)"
                )

            if analysis.sales_with_sqm > 0:
                col1, col2, col3, col4 = st.columns(4)
                col1.metric("Median £/sqm", f"£{analysis.median_price_per_sqm:,.0f}" if analysis.median_price_per_sqm else "—")
                col2.metric("Mean £/sqm", f"£{analysis.mean_price_per_sqm:,.0f}" if analysis.mean_price_per_sqm else "—")
                col3.metric("Min £/sqm", f"£{analysis.min_price_per_sqm:,.0f}" if analysis.min_price_per_sqm else "—")
                col4.metric("Max £/sqm", f"£{analysis.max_price_per_sqm:,.0f}" if analysis.max_price_per_sqm else "—")

                sales_with_data = [s for s in analysis.sales if s.price_per_sqm]
                if sales_with_data:
                    chart_df = pd.DataFrame({
                        "Date": [s.date for s in sales_with_data],
                        "£/sqm": [s.price_per_sqm for s in sales_with_data],
                        "Price": [f"£{s.price:,}" for s in sales_with_data],
                        "Address": [s.address for s in sales_with_data],
                        "Floor Area": [f"{s.floor_area_sqm:.0f} sqm" if s.floor_area_sqm else "—" for s in sales_with_data],
                    })
                    fig = px.scatter(
                        chart_df,
                        x="Date",
                        y="£/sqm",
                        hover_data=["Address", "Price", "Floor Area"],
                        title=f"Price per sqm — {analysis.postcode_prefix}",
                        color_discrete_sequence=["#4A90D9"],
                    )
                    if analysis.median_price_per_sqm:
                        fig.add_hline(
                            y=analysis.median_price_per_sqm,
                            line_dash="dash",
                            line_color="#C0392B",
                            annotation_text=f"Median £{analysis.median_price_per_sqm:,.0f}",
                        )
                    if prop and prop.price_per_sqm:
                        fig.add_hline(
                            y=prop.price_per_sqm,
                            line_dash="dot",
                            line_color="#F39C12",
                            annotation_text="Asking price",
                        )
                    fig.update_layout(
                        plot_bgcolor="#0E1117",
                        paper_bgcolor="#0E1117",
                        font_color="#FAFAFA",
                    )
                    st.plotly_chart(fig, use_container_width=True)
            else:
                st.warning(
                    f"Found {len(analysis.sales)} Land Registry sales but could not match floor area data from EPC. "
                    "Price/sqm calculations require an EPC_API_KEY."
                )

            if analysis.sales:
                st.subheader(f"All sales found ({len(analysis.sales)})")
                sales_rows = [
                    {
                        "Date": s.date,
                        "Address": s.address,
                        "Price": f"£{s.price:,}",
                        "Floor Area": f"{s.floor_area_sqm:.0f} sqm" if s.floor_area_sqm else "—",
                        "£/sqm": f"£{s.price_per_sqm:,.0f}" if s.price_per_sqm else "—",
                        "Type": s.property_type,
                    }
                    for s in analysis.sales
                ]
                st.dataframe(pd.DataFrame(sales_rows), use_container_width=True, hide_index=True)
            else:
                st.info("No recent Land Registry sales found for this postcode.")
