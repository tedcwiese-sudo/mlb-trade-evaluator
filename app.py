import streamlit as st
import pandas as pd
import numpy as np

# 1. Executive Page Setup
st.set_page_config(
    page_title="MLB Baseball Operations Trade Engine",
    page_icon="⚾",
    layout="wide"
)

st.title("⚾ MLB Front-Office Quantitative Trade Engine")
st.caption("Risk-Weighted Asset Valuation (RAV), CBT Luxury Tax Modeling, Positional Scarcity & Portfolio WAR Impact")

# 2. Financial & League Parameters (2026 Season Benchmarks)
CBT_THRESHOLD_2026 = 244000000  # 2026 Competitive Balance Tax Threshold
WAR_MARKET_RATE = 8000000        # $8.0M per 1.0 WAR on open market

# Risk Variance Discount Multipliers (Variance Penalties)
RISK_DISCOUNT_MATRIX = {
    'MiLB_Pitcher': 0.55,       # High attrition / UCL risk
    'MiLB_Position': 0.70,      # Prospect hit-rate variance
    'MLB_Pitcher': 0.80,       # Pitcher injury volatility
    'MLB_Position': 0.95       # Established veteran stability
}

# Positional Replacement Scarcity Multipliers
SCARCITY_INDEX = {
    'C': 1.30, 'SS': 1.25, 'CF': 1.20, 'SP': 1.15,
    '2B': 1.05, '3B': 1.05, 'RF': 0.90, 'LF': 0.85,
    '1B': 0.80, 'DH': 0.70, 'RP': 0.65
}

@st.cache_data
def load_data():
    try:
        # read_csv with error handling for malformed rows/HTML text
        df = pd.read_csv("Full_MLB_and_MiLB_System_Valuations.csv", on_bad_lines='skip')
        return df
    except Exception as e:
        st.error(f"Error loading CSV file: {e}")
        st.info("The CSV file on GitHub appears to contain invalid text or HTML formatting.")
        st.stop()

# Fallback Data Engineering
if 'Salary' not in df.columns: df['Salary'] = 770000
if 'Gross_Market_Value' not in df.columns: df['Gross_Market_Value'] = df['Net_Trade_Asset_Value']
if 'Age' not in df.columns: df['Age'] = 26
if 'Level' not in df.columns: df['Level'] = 'MLB'

# 3. Advanced Quantitative Calculations
def calculate_risk_weighted_value(row):
    """Calculates Risk-Adjusted Surplus Value (RAV) based on position and age risk curves."""
    is_milb = 'MiLB' in str(row['Level']) or row['Age'] <= 21
    is_pitcher = row['Position'] in ['SP', 'RP']
    
    if is_milb and is_pitcher:
        discount = RISK_DISCOUNT_MATRIX['MiLB_Pitcher']
    elif is_milb:
        discount = RISK_DISCOUNT_MATRIX['MiLB_Position']
    elif is_pitcher:
        discount = RISK_DISCOUNT_MATRIX['MLB_Pitcher']
    else:
        discount = RISK_DISCOUNT_MATRIX['MLB_Position']
        
    raw_surplus = row['Net_Trade_Asset_Value']
    return round(raw_surplus * discount, -3)

df['Risk_Weighted_Surplus'] = df.apply(calculate_risk_weighted_value, axis=1)
df['Scarcity_Weight'] = df['Position'].map(lambda x: SCARCITY_INDEX.get(x, 1.00))
df['Implied_WAR'] = (df['Gross_Market_Value'] / WAR_MARKET_RATE).round(1)

# Dropdown Formatting
df['Label'] = (
    df['Name'] + " (" + df['Position'] + ", Age " + df['Age'].astype(str) + ") | RAV: $" + 
    df['Risk_Weighted_Surplus'].map('{:,.0f}'.format) + 
    " | Implied WAR: " + df['Implied_WAR'].astype(str)
)

parent_orgs = sorted(df['Parent_MLB_Org'].dropna().unique().tolist())

# 4. Sidebar Controls
st.sidebar.header("⚙️ Executive Trade Desk")
team_a = st.sidebar.selectbox("Select Team A (Buyer / Seller)", parent_orgs, index=0)
default_team_b_idx = 1 if len(parent_orgs) > 1 else 0
team_b = st.sidebar.selectbox("Select Team B (Partner)", parent_orgs, index=default_team_b_idx)

if team_a == team_b:
    st.warning("Select two distinct franchises to compute trade analytics.")
    st.stop()

st.sidebar.divider()
st.sidebar.subheader("💵 Financial Adjustments & CBT")
cash_sender = st.sidebar.radio("Cash / Salary Retention:", ["None", f"{team_a} sends cash", f"{team_b} sends cash"])

cash_amount = 0
if cash_sender != "None":
    cash_amount = st.sidebar.slider(
        "Cash Amount ($)",
        min_value=0,
        max_value=30000000,
        value=5000000,
        step=500000,
        format="$%d"
    )

team_a_cbt = st.sidebar.number_input(f"{team_a} Est. 2026 Payroll ($M)", value=210, step=5) * 1000000
team_b_cbt = st.sidebar.number_input(f"{team_b} Est. 2026 Payroll ($M)", value=180, step=5) * 1000000

# Roster Filtering
roster_a = df[df['Parent_MLB_Org'] == team_a].sort_values(by='Risk_Weighted_Surplus', ascending=False)
roster_b = df[df['Parent_MLB_Org'] == team_b].sort_values(by='Risk_Weighted_Surplus', ascending=False)

display_cols = ['Name', 'Position', 'Age', 'Level', 'Salary', 'Implied_WAR', 'Risk_Weighted_Surplus']

# 5. Parallel Roster Selection & Analytics
col1, col2 = st.columns(2)

with col1:
    st.subheader(f"🏛️ {team_a} Outgoing Package")
    selected_a = st.multiselect(f"Select assets from {team_a}:", options=roster_a['Label'].tolist(), key="select_a")
    assets_a = roster_a[roster_a['Label'].isin(selected_a)]
    
    raw_surplus_a = assets_a['Net_Trade_Asset_Value'].sum()
    rav_a = assets_a['Risk_Weighted_Surplus'].sum()
    salary_a = assets_a['Salary'].sum()
    war_a = assets_a['Implied_WAR'].sum()
    scarcity_score_a = (assets_a['Scarcity_Weight'] * assets_a['Implied_WAR']).sum()
    
    total_rav_out_a = rav_a + (cash_amount if cash_sender == f"{team_a} sends cash" else 0)
    
    st.dataframe(assets_a[display_cols], hide_index=True, use_container_width=True)
    
    m1, m2, m3 = st.columns(3)
    m1.metric("Risk-Adjusted Surplus (RAV)", f"${total_rav_out_a:,.0f}")
    m2.metric("Gross WAR Out", f"{war_a:.1f} WAR")
    m3.metric("Contract Payroll Shed", f"${salary_a:,.0f}")

with col2:
    st.subheader(f"🏛️ {team_b} Outgoing Package")
    selected_b = st.multiselect(f"Select assets from {team_b}:", options=roster_b['Label'].tolist(), key="select_b")
    assets_b = roster_b[roster_b['Label'].isin(selected_b)]
    
    raw_surplus_b = assets_b['Net_Trade_Asset_Value'].sum()
    rav_b = assets_b['Risk_Weighted_Surplus'].sum()
    salary_b = assets_b['Salary'].sum()
    war_b = assets_b['Implied_WAR'].sum()
    scarcity_score_b = (assets_b['Scarcity_Weight'] * assets_b['Implied_WAR']).sum()
    
    total_rav_out_b = rav_b + (cash_amount if cash_sender == f"{team_b} sends cash" else 0)
    
    st.dataframe(assets_b[display_cols], hide_index=True, use_container_width=True)
    
    m4, m5, m6 = st.columns(3)
    m4.metric("Risk-Adjusted Surplus (RAV)", f"${total_rav_out_b:,.0f}")
    m5.metric("Gross WAR Out", f"{war_b:.1f} WAR")
    m6.metric("Contract Payroll Shed", f"${salary_b:,.0f}")

st.divider()

# 6. Trade Balance & Executive Verdict
st.header("📈 Quantitative Trade Balance & Risk Verdict")

if len(selected_a) == 0 and len(selected_b) == 0:
    st.info("💡 Select player packages to generate quantitative trade models.")
else:
    rav_gap = total_rav_out_a - total_rav_out_b
    abs_rav_gap = abs(rav_gap)
    favored_team = team_b if rav_gap > 0 else team_a
    
    net_salary_shift = salary_a - salary_b  # Positive means Team A sheds salary, Team B absorbs
    net_war_shift = war_a - war_b
    
    v1, v2, v3 = st.columns(3)
    
    with v1:
        st.metric(
            label="Net RAV Equity Delta",
            value=f"${abs_rav_gap:,.0f}",
            delta=f"Favors {favored_team}",
            delta_color="normal" if abs_rav_gap <= 4000000 else "inverse"
        )
    with v2:
        st.metric(
            label="Net On-Field WAR Shift",
            value=f"{abs(net_war_shift):.1f} WAR",
            delta=f"{team_b} gains +{net_war_shift:.1f} WAR" if net_war_shift > 0 else f"{team_a} gains +{abs(net_war_shift):.1f} WAR"
        )
    with v3:
        st.metric(
            label="Net Contract Payroll Shift",
            value=f"${abs(net_salary_shift):,.0f}",
            delta=f"{team_a} sheds payroll" if net_salary_shift > 0 else f"{team_b} sheds payroll"
        )

    # 7. Positional Replacement Scarcity & CBT Modeling
    st.subheader("🔬 Advanced Front-Office Diagnostics")
    d1, d2, d3 = st.columns(3)
    
    with d1:
        st.markdown("**🎯 Positional Scarcity Balance**")
        scarcity_gap = scarcity_score_a - scarcity_score_b
        if abs(scarcity_gap) < 1.0:
            st.write("• **Neutral:** High-scarcity positional value is evenly exchanged.")
        elif scarcity_gap > 0:
            st.write(f"• **{team_b}** acquires **+{abs(scarcity_gap):.1f} points** in premium positional surplus (C/SS/CF/SP).")
        else:
            st.write(f"• **{team_a}** acquires **+{abs(scarcity_gap):.1f} points** in premium positional surplus (C/SS/CF/SP).")
            
    with d2:
        st.markdown("**💰 CBT Luxury Tax Threshold Impact**")
        new_payroll_a = team_a_cbt - net_salary_shift
        new_payroll_b = team_b_cbt + net_salary_shift
        
        if new_payroll_a > CBT_THRESHOLD_2026:
            st.write(f"• ⚠️ **{team_a}** exceeds CBT Threshold by **${(new_payroll_a - CBT_THRESHOLD_2026)/1e6:.2f}M** (Subject to 20%+ tax).")
        else:
            st.write(f"• ✅ **{team_a}** remains **${(CBT_THRESHOLD_2026 - new_payroll_a)/1e6:.2f}M** under CBT threshold.")
            
        if new_payroll_b > CBT_THRESHOLD_2026:
            st.write(f"• ⚠️ **{team_b}** exceeds CBT Threshold by **${(new_payroll_b - CBT_THRESHOLD_2026)/1e6:.2f}M** (Subject to 20%+ tax).")
        else:
            st.write(f"• ✅ **{team_b}** remains **${(CBT_THRESHOLD_2026 - new_payroll_b)/1e6:.2f}M** under CBT threshold.")

    with d3:
        st.markdown("**📊 Risk Variance Profile**")
        p_count_a = len(assets_a[assets_a['Position'].isin(['SP', 'RP'])])
        p_count_b = len(assets_b[assets_b['Position'].isin(['SP', 'RP'])])
        st.write(f"• **{team_a}** risk profile: Absorbing **{p_count_b}** pitchers.")
        st.write(f"• **{team_b}** risk profile: Absorbing **{p_count_a}** pitchers.")

    # 8. Executive GM Memo Output
    st.divider()
    st.subheader("📋 Executive GM Briefing Memo")
    
    if abs_rav_gap <= 4000000:
        recommendation = "APPROVED — TRANSACTION WITHIN FAIR MARKET VALUE TOLERANCE ($4.0M RAV GAP)"
    else:
        recommendation = f"REJECTED / COUNTER-OFFER REQUIRED — FAVORS {favored_team.upper()} BY ${abs_rav_gap:,.0f} RAV EQUITY"
        
    memo = f"""
======================================================================
BASEBALL OPERATIONS EXECUTIVE TRADE EVALUATION
======================================================================
FRANCHISES: {team_a} <---> {team_b}
EXECUTIVE RECOMMENDATION: {recommendation}

1. ASSET PACKAGES (RISK-ADJUSTED):
   - {team_a} Outgoing RAV: ${total_rav_out_a:,.0f} | Outgoing WAR: {war_a:.1f}
   - {team_b} Outgoing RAV: ${total_rav_out_b:,.0f} | Outgoing WAR: {war_b:.1f}

2. FINANCIAL & CBT METRICS:
   - Cash Component: {cash_sender} (${cash_amount:,.0f})
   - Net Contract Salary Shift: ${abs(net_salary_shift):,.0f}
   - {team_a} Post-Trade Est. Payroll: ${new_payroll_a/1e6:.2f}M (CBT Limit: $244.0M)
   - {team_b} Post-Trade Est. Payroll: ${new_payroll_b/1e6:.2f}M (CBT Limit: $244.0M)

3. QUANTITATIVE VERDICT:
   - Net RAV Equity Delta: ${abs_rav_gap:,.0f}
   - Net On-Field WAR Delta: {abs(net_war_shift):.1f} WAR
======================================================================
"""
    st.code(memo, language="text")
