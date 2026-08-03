import streamlit as st
import pandas as pd
import numpy as np
import urllib.request
import json
import datetime

# 1. Executive Page Configuration
st.set_page_config(
    page_title="MLB Executive Trade Engine",
    page_icon="⚾",
    layout="wide"
)

st.title("⚾ MLB Front-Office Executive Trade Engine")
st.caption("Risk-Weighted Asset Valuation (RAV), CBT Luxury Tax Modeling, Years of Control (YOC), Monte Carlo Volatility & Auto-Balance Engine")

# 2. Benchmarks, Rules & Multipliers (2026 CBA Rules)
CBT_THRESHOLD_2026 = 244000000  # 2026 Competitive Balance Tax Threshold
WAR_MARKET_RATE = 8000000       # $8.0M per 1.0 WAR market rate
MLB_MINIMUM_SALARY = 770000     # 2026 MLB Minimum Salary

# Multi-Year Control Surplus Multipliers
YOC_MULTIPLIERS = {1: 1.00, 2: 1.40, 3: 1.85, 4: 2.30, 5: 2.75, 6: 3.20}

# Market-Size Revenue Multipliers (Franchise Financial Capacity)
MARKET_SIZE_MULTIPLIERS = {
    'New York Yankees': 1.25, 'Los Angeles Dodgers': 1.25, 'New York Mets': 1.20,
    'Boston Red Sox': 1.15, 'Chicago Cubs': 1.15, 'Philadelphia Phillies': 1.15,
    'Atlanta Braves': 1.10, 'Houston Astros': 1.10, 'Texas Rangers': 1.05,
    'Pittsburgh Pirates': 0.85, 'Tampa Bay Rays': 0.80, 'Oakland Athletics': 0.80,
    'Miami Marlins': 0.80, 'Cincinnati Reds': 0.85, 'Kansas City Royals': 0.85
}

# Positional Replacement Scarcity Multipliers
SCARCITY_INDEX = {
    'C': 1.30, 'SS': 1.25, 'CF': 1.20, 'SP': 1.15,
    '2B': 1.05, '3B': 1.05, 'RF': 0.90, 'LF': 0.85,
    '1B': 0.80, 'DH': 0.70, 'RP': 0.65
}

# High-Profile Contract Lookup (2026 AAV)
CONTRACT_LOOKUP = {
    "Shohei Ohtani": 70000000, "Juan Soto": 51000000, "Aaron Judge": 40000000,
    "Jacob deGrom": 40000000, "Gerrit Cole": 36000000, "Mike Trout": 35450000,
    "Anthony Rendon": 38000000, "Francisco Lindor": 34100000, "Carlos Correa": 33300000,
    "Corey Seager": 32500000, "Manny Machado": 31800000, "Rafael Devers": 31350000,
    "Trea Turner": 27270000, "Mookie Betts": 30000000, "Julio Rodríguez": 17500000,
    "Ronald Acuña Jr.": 17000000, "Bobby Witt Jr.": 11500000, "Corbin Carroll": 12300000,
    "Jackson Chourio": 10250000, "Gunnar Henderson": 8500000, "Adley Rutschman": 7250000,
    "Paul Skenes": 770000, "Jackson Holliday": 802200
}

def calculate_age(birth_date_str):
    if not birth_date_str: return 26
    try:
        b_date = datetime.datetime.strptime(birth_date_str, "%Y-%m-%d").date()
        today = datetime.date.today()
        return today.year - b_date.year - ((today.month, today.day) < (b_date.month, b_date.day))
    except Exception: return 26

# 3. Live 30-Team MLB API Fetcher with 24-Hour Cache
@st.cache_data(ttl=86400)
def fetch_all_mlb_players():
    url_teams = "https://statsapi.mlb.com/api/v1/teams?sportId=1"
    try:
        req = urllib.request.urlopen(url_teams)
        teams_data = json.loads(req.read().decode('utf-8'))['teams']
    except Exception:
        st.error("Failed to connect to MLB API. Refresh page.")
        st.stop()

    players_list = []
    for team in teams_data:
        team_id = team['id']
        team_name = team['name']
        url_roster = f"https://statsapi.mlb.com/api/v1/teams/{team_id}/roster/fullRoster"
        try:
            req_roster = urllib.request.urlopen(url_roster)
            roster = json.loads(req_roster.read().decode('utf-8')).get('roster', [])
            for p in roster:
                person = p.get('person', {})
                p_id = person.get('id')
                name = person.get('fullName')
                pos = p.get('position', {}).get('abbreviation', 'UT')
                
                b_date = None
                try:
                    url_p = f"https://statsapi.mlb.com/api/v1/people/{p_id}"
                    req_p = urllib.request.urlopen(url_p)
                    b_date = json.loads(req_p.read().decode('utf-8'))['people'][0].get('birthDate')
                except Exception: pass
                
                age = calculate_age(b_date)
                pos_mult = SCARCITY_INDEX.get(pos, 1.00)
                
                if name in CONTRACT_LOOKUP: sal = CONTRACT_LOOKUP[name]
                elif age <= 25: sal = MLB_MINIMUM_SALARY
                elif age <= 28: sal = 4800000
                else: sal = 12500000
                
                # Years of Control (YOC) Estimation
                yoc = 6 if age <= 24 else (4 if age <= 27 else (2 if age <= 29 else 1))
                yoc_mult = YOC_MULTIPLIERS.get(yoc, 1.00)
                
                # Age Decay Curve Engine (12% annual compound decay past age 29)
                age_mult = (1.0 + (0.05 * (26 - age))) if age < 26 else (1.0 if age <= 29 else max(0.30, 0.88 ** (age - 29)))
                
                gross_val = round((1.5 * WAR_MARKET_RATE) * pos_mult * age_mult, -3)
                net_surplus = round((gross_val - sal) * yoc_mult, -3)
                
                # Rule 5 Roster Crunch Eligibility Flag
                is_rule5 = True if (age in [21, 22] and yoc >= 5) else False
                
                players_list.append({
                    'MLB_ID': p_id,
                    'Name': name,
                    'Position': pos,
                    'Age': age,
                    'YOC': yoc,
                    'Parent_MLB_Org': team_name,
                    'Level': 'MLB',
                    'Gross_Market_Value': gross_val,
                    'Salary': sal,
                    'Net_Trade_Asset_Value': net_surplus,
                    'Rule5_Risk': is_rule5
                })
        except Exception: continue

    return pd.DataFrame(players_list)

with st.spinner("Fetching active 30-team rosters & calculating multi-year control curves..."):
    df = fetch_all_mlb_players()

# Market Size & Risk-Weighted Values
def calculate_rav(row):
    is_pitcher = row['Position'] in ['SP', 'RP']
    discount = 0.80 if is_pitcher else 0.95
    m_mult = MARKET_SIZE_MULTIPLIERS.get(row['Parent_MLB_Org'], 1.00)
    return round(row['Net_Trade_Asset_Value'] * discount * m_mult, -3)

df['Risk_Weighted_Surplus'] = df.apply(calculate_rav, axis=1)
df['Implied_WAR'] = (df['Gross_Market_Value'] / WAR_MARKET_RATE).round(1)

df['Label'] = (
    df['Name'] + " (" + df['Position'] + ", Age " + df['Age'].astype(str) + ", " + df['YOC'].astype(str) + "yr control) | RAV: $" + 
    df['Risk_Weighted_Surplus'].map('{:,.0f}'.format) + 
    " | WAR: " + df['Implied_WAR'].astype(str)
)

parent_orgs = sorted(df['Parent_MLB_Org'].dropna().unique().tolist())

# 4. Sidebar Controls
st.sidebar.header("⚙️ Executive Trade Desk")

is_3way = st.sidebar.checkbox("🔀 Enable 3-Way Trade Conduit Mode")

team_a = st.sidebar.selectbox("Select Team A (Buyer / Seller)", parent_orgs, index=0)
default_b = 1 if len(parent_orgs) > 1 else 0
team_b = st.sidebar.selectbox("Select Team B (Partner)", parent_orgs, index=default_b)

if is_3way:
    default_c = 2 if len(parent_orgs) > 2 else 0
    team_c = st.sidebar.selectbox("Select Team C (Conduit / Retainer)", parent_orgs, index=default_c)

st.sidebar.divider()
st.sidebar.subheader("🏆 Playoff Push & Context")
status_options = ["All-In Contender (Playoff Push)", "In the Hunt (Balanced)", "Seller / Rebuilding"]
status_a = st.sidebar.selectbox(f"{team_a} Status:", status_options, index=0)
needs_a = st.sidebar.multiselect(f"{team_a} Needs:", ['SP', 'RP', 'C', 'SS', 'CF', '1B', '3B', '2B', 'OF', 'DH'])

status_b = st.sidebar.selectbox(f"{team_b} Status:", status_options, index=2)
needs_b = st.sidebar.multiselect(f"{team_b} Needs:", ['SP', 'RP', 'C', 'SS', 'CF', '1B', '3B', '2B', 'OF', 'DH'])

multiplier_map = {"All-In Contender (Playoff Push)": 1.25, "In the Hunt (Balanced)": 1.00, "Seller / Rebuilding": 0.85}
mult_a = multiplier_map[status_a]
mult_b = multiplier_map[status_b]

st.sidebar.divider()
st.sidebar.subheader("💵 Cash & CBT Retention Controls")
cash_sender = st.sidebar.radio("Cash Sender:", ["None", f"{team_a} sends cash", f"{team_b} sends cash"])
cash_amount = 0
if cash_sender != "None":
    cash_amount = st.sidebar.slider("Cash Amount ($)", 0, 30000000, 5000000, 500000, format="$%d")

team_a_cbt = st.sidebar.number_input(f"{team_a} Est. Payroll ($M)", value=210, step=5) * 1000000
team_b_cbt = st.sidebar.number_input(f"{team_b} Est. Payroll ($M)", value=180, step=5) * 1000000

# 5. Outgoing Roster Displays & Medical Flags
roster_a = df[df['Parent_MLB_Org'] == team_a].sort_values('Risk_Weighted_Surplus', ascending=False)
roster_b = df[df['Parent_MLB_Org'] == team_b].sort_values('Risk_Weighted_Surplus', ascending=False)
if is_3way:
    roster_c = df[df['Parent_MLB_Org'] == team_c].sort_values('Risk_Weighted_Surplus', ascending=False)

display_cols = ['Name', 'Position', 'Age', 'YOC', 'Salary', 'Implied_WAR', 'Risk_Weighted_Surplus']

if is_3way:
    col1, col2, col3 = st.columns(3)
else:
    col1, col2 = st.columns(2)

with col1:
    st.subheader(f"🏛️ {team_a} Outgoing")
    sel_a = st.multiselect(f"Assets from {team_a}:", roster_a['Label'].tolist(), key="s_a")
    assets_a = roster_a[roster_a['Label'].isin(sel_a)].copy()
    
    med_flag_a = st.checkbox(f"🏥 Medical / UCL Flag ({team_a})", key="m_a")
    if med_flag_a: assets_a['Risk_Weighted_Surplus'] *= 0.80
        
    base_rav_a = assets_a['Risk_Weighted_Surplus'].sum() + (cash_amount if cash_sender == f"{team_a} sends cash" else 0)
    salary_a = assets_a['Salary'].sum()
    war_a = assets_a['Implied_WAR'].sum()
    
    matched_needs_b = [p for p in assets_a['Position'].tolist() if p in needs_b]
    need_bonus_b = 1.15 if len(matched_needs_b) > 0 else 1.00
    context_val_a_to_b = base_rav_a * mult_b * need_bonus_b
    
    st.dataframe(assets_a[display_cols], hide_index=True, use_container_width=True)
    st.metric("Base RAV Out", f"${base_rav_a:,.0f}")

with col2:
    st.subheader(f"🏛️ {team_b} Outgoing")
    sel_b = st.multiselect(f"Assets from {team_b}:", roster_b['Label'].tolist(), key="s_b")
    assets_b = roster_b[roster_b['Label'].isin(sel_b)].copy()
    
    med_flag_b = st.checkbox(f"🏥 Medical / UCL Flag ({team_b})", key="m_b")
    if med_flag_b: assets_b['Risk_Weighted_Surplus'] *= 0.80
        
    base_rav_b = assets_b['Risk_Weighted_Surplus'].sum() + (cash_amount if cash_sender == f"{team_b} sends cash" else 0)
    salary_b = assets_b['Salary'].sum()
    war_b = assets_b['Implied_WAR'].sum()
    
    matched_needs_a = [p for p in assets_b['Position'].tolist() if p in needs_a]
    need_bonus_a = 1.15 if len(matched_needs_a) > 0 else 1.00
    context_val_b_to_a = base_rav_b * mult_a * need_bonus_a
    
    st.dataframe(assets_b[display_cols], hide_index=True, use_container_width=True)
    st.metric("Base RAV Out", f"${base_rav_b:,.0f}")

if is_3way:
    with col3:
        st.subheader(f"🏛️ {team_c} Outgoing (Conduit)")
        sel_c = st.multiselect(f"Assets from {team_c}:", roster_c['Label'].tolist(), key="s_c")
        assets_c = roster_c[roster_c['Label'].isin(sel_c)].copy()
        
        base_rav_c = assets_c['Risk_Weighted_Surplus'].sum()
        salary_c = assets_c['Salary'].sum()
        war_c = assets_c['Implied_WAR'].sum()
        
        st.dataframe(assets_c[display_cols], hide_index=True, use_container_width=True)
        st.metric("Base RAV Out", f"${base_rav_c:,.0f}")

st.divider()

# 6. Monte Carlo Prospect Volatility Simulator
if sel_a or sel_b:
    st.header("🎲 Monte Carlo Prospect Volatility Engine (1,000 Runs)")
    st.caption("Simulates 1,000 career outcomes (10th percentile floor/bust, 50th median expected, 90th percentile All-Star ceiling)")
    
    def run_monte_carlo(assets_df):
        if len(assets_df) == 0: return 0, 0, 0
        base_surplus = assets_df['Risk_Weighted_Surplus'].values
        is_prospect = (assets_df['Age'] <= 23).values
        
        sim_results = []
        for _ in range(1000):
            sim_val = 0
            for val, prop in zip(base_surplus, is_prospect):
                multiplier = np.random.choice([0.20, 0.60, 1.00, 1.50, 2.20], p=[0.25, 0.30, 0.25, 0.15, 0.05]) if prop else np.random.normal(1.0, 0.15)
                sim_val += val * multiplier
            sim_results.append(sim_val)
            
        return np.percentile(sim_results, 10), np.percentile(sim_results, 50), np.percentile(sim_results, 90)

    p10_a, p50_a, p90_a = run_monte_carlo(assets_a)
    p10_b, p50_b, p90_b = run_monte_carlo(assets_b)
    
    mc1, mc2 = st.columns(2)
    with mc1:
        st.subheader(f"📊 {team_a} Package Outcome Distribution")
        st.write(f"• **10th Percentile (Bust Floor):** ${p10_a:,.0f}")
        st.write(f"• **50th Percentile (Expected Median):** ${p50_a:,.0f}")
        st.write(f"• **90th Percentile (All-Star Ceiling):** ${p90_a:,.0f}")
    with mc2:
        st.subheader(f"📊 {team_b} Package Outcome Distribution")
        st.write(f"• **10th Percentile (Bust Floor):** ${p10_b:,.0f}")
        st.write(f"• **50th Percentile (Expected Median):** ${p50_b:,.0f}")
        st.write(f"• **90th Percentile (All-Star Ceiling):** ${p90_b:,.0f}")

    st.divider()

    # 7. CBT Luxury Tax Surcharge Calculator (2026 CBA Escalators)
    st.header("💰 Competitive Balance Tax (CBT) Surcharge Impact")
    net_salary = salary_a - salary_b
    new_payroll_a = team_a_cbt - net_salary
    new_payroll_b = team_b_cbt + net_salary
    
    def calculate_cbt_penalty(payroll):
        if payroll <= CBT_THRESHOLD_2026: return 0, 0.0
        overage = payroll - CBT_THRESHOLD_2026
        
        # Base 20% first-time offender tax + Escalators
        surcharge = 0.0
        if overage > 60000000: surcharge = 0.60      # Tier 3 (>$304M)
        elif overage > 40000000: surcharge = 0.425  # Tier 2 (>$284M)
        elif overage > 20000000: surcharge = 0.12   # Tier 1 (>$264M)
        
        effective_rate = 0.20 + surcharge
        tax_owed = overage * effective_rate
        return round(tax_owed, -3), effective_rate

    tax_a, rate_a = calculate_cbt_penalty(new_payroll_a)
    tax_b, rate_b = calculate_cbt_penalty(new_payroll_b)

    cbt1, cbt2 = st.columns(2)
    with cbt1:
        if tax_a > 0:
            st.error(f"🚨 **{team_a}** over CBT threshold ($244M)! Est. Payroll: **${new_payroll_a/1e6:.2f}M** | Tax Owed: **${tax_a:,.0f}** ({rate_a*100:.1f}% rate)")
        else:
            st.success(f"✅ **{team_a}** post-trade payroll: **${new_payroll_a/1e6:.2f}M** (Remaining Room: ${(CBT_THRESHOLD_2026 - new_payroll_a)/1e6:.2f}M)")
    with cbt2:
        if tax_b > 0:
            st.error(f"🚨 **{team_b}** over CBT threshold ($244M)! Est. Payroll: **${new_payroll_b/1e6:.2f}M** | Tax Owed: **${tax_b:,.0f}** ({rate_b*100:.1f}% rate)")
        else:
            st.success(f"✅ **{team_b}** post-trade payroll: **${new_payroll_b/1e6:.2f}M** (Remaining Room: ${(CBT_THRESHOLD_2026 - new_payroll_b)/1e6:.2f}M)")

    # 8. Front-Office Auto-Balancer Engine
    st.divider()
    st.subheader("⚡ Auto-Balancer Engine (Counter-Offer Generator)")
    context_gap = context_val_a_to_b - context_val_b_to_a
    abs_context_gap = abs(context_gap)
    favored = team_b if context_gap > 0 else team_a
    
    st.write(f"The equity gap currently favors **{favored}** by **${abs_context_gap:,.0f}**. Here are suggested roster additions from **{favored}** to close the gap:")
    
    favored_roster = roster_b if favored == team_b else roster_a
    unselected_favored = favored_roster[~favored_roster['Label'].isin(sel_b if favored == team_b else sel_a)]
    
    matches = unselected_favored[
        (unselected_favored['Risk_Weighted_Surplus'] >= (abs_context_gap - 4000000)) & 
        (unselected_favored['Risk_Weighted_Surplus'] <= (abs_context_gap + 4000000))
    ]
    
    if len(matches) > 0:
        st.dataframe(matches[['Name', 'Position', 'Age', 'YOC', 'Salary', 'Risk_Weighted_Surplus']], hide_index=True, use_container_width=True)
    else:
        st.info(f"💡 Suggest adding **${abs_context_gap:,.0f}** in cash considerations or secondary prospect equity from {favored}.")

    # 9. Executive GM Briefing Memo & Pitch Deck Exporter
    st.divider()
    st.subheader("📋 Executive GM Briefing Memo")
    
    status_text = "ACCEPTED — BALANCED TRADE EQUITY" if abs_context_gap <= 6000000 else f"REJECTED — FAVORS {favored.upper()} BY ${abs_context_gap:,.0f}"
    
    memo = f"""
======================================================================
BASEBALL OPERATIONS EXECUTIVE BRIEFING
======================================================================
TEAMS: {team_a} [{status_a}] <---> {team_b} [{status_b}] {"<---> " + team_c if is_3way else ""}
RECOMMENDATION: {status_text}

1. SITUATIONAL ASSESSMENT & NEEDS:
   - {team_a} Targeted Needs: {', '.join(needs_a) if needs_a else 'None'}
   - {team_b} Targeted Needs: {', '.join(needs_b) if needs_b else 'None'}
   - Medical Flags: {team_a} Package ({med_flag_a}) | {team_b} Package ({med_flag_b})

2. MONTE CARLO PROSPECT VARIANCE (MEDIAN VALUE):
   - {team_a} Expected Valuation: ${p50_a:,.0f} (Floor: ${p10_a:,.0f} | Ceiling: ${p90_a:,.0f})
   - {team_b} Expected Valuation: ${p50_b:,.0f} (Floor: ${p10_b:,.0f} | Ceiling: ${p90_b:,.0f})

3. FINANCIAL & CBT LUXURY TAX IMPACT:
   - Cash Component: {cash_sender} (${cash_amount:,.0f})
   - Net Contract Salary Transferred: ${abs(net_salary):,.0f}
   - {team_a} Est. CBT Payroll: ${new_payroll_a/1e6:.2f}M | Est. Tax Owed: ${tax_a:,.0f}
   - {team_b} Est. CBT Payroll: ${new_payroll_b/1e6:.2f}M | Est. Tax Owed: ${tax_b:,.0f}
======================================================================
"""
    st.code(memo, language="text")
    
    st.download_button(
        label="📥 Download Executive GM Pitch Deck (.txt)",
        data=memo,
        file_name=f"Executive_Trade_Pitch_Deck_{team_a}_vs_{team_b}.txt",
        mime="text/plain"
    )
