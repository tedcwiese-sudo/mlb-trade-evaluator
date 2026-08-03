import streamlit as st
import pandas as pd
import urllib.request
import json
import datetime

# 1. Executive Page Setup
st.set_page_config(
    page_title="MLB Executive Trade Engine",
    page_icon="⚾",
    layout="wide"
)

st.title("⚾ MLB Front-Office Quantitative & Situational Trade Engine")
st.caption("Risk-Weighted Asset Valuation (RAV), CBT Modeling, Playoff Push Leverage & Positional Need Matching")

# 2. Benchmarks & Multipliers
CBT_THRESHOLD_2026 = 244000000
WAR_MARKET_RATE = 8000000
MLB_MINIMUM_SALARY = 770000

RISK_DISCOUNT_MATRIX = {
    'MiLB_Pitcher': 0.55,
    'MiLB_Position': 0.70,
    'MLB_Pitcher': 0.80,
    'MLB_Position': 0.95
}

SCARCITY_INDEX = {
    'C': 1.30, 'SS': 1.25, 'CF': 1.20, 'SP': 1.15,
    '2B': 1.05, '3B': 1.05, 'RF': 0.90, 'LF': 0.85,
    '1B': 0.80, 'DH': 0.70, 'RP': 0.65
}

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

@st.cache_data(ttl=86400)
def fetch_all_mlb_players():
    url_teams = "https://statsapi.mlb.com/api/v1/teams?sportId=1"
    try:
        req = urllib.request.urlopen(url_teams)
        teams_data = json.loads(req.read().decode('utf-8'))['teams']
    except Exception:
        st.error("Failed to connect to MLB API.")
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
                    
                age_mult = (1.0 + (0.05 * (26 - age))) if age < 26 else (1.0 if age <= 29 else max(0.35, 1.0 - (0.06 * (age - 29))))
                gross_val = round((1.5 * WAR_MARKET_RATE) * pos_mult * age_mult, -3)
                net_surplus = round(gross_val - sal, -3)
                
                players_list.append({
                    'MLB_ID': p_id,
                    'Name': name,
                    'Position': pos,
                    'Age': age,
                    'Parent_MLB_Org': team_name,
                    'Level': 'MLB',
                    'Gross_Market_Value': gross_val,
                    'Salary': sal,
                    'Net_Trade_Asset_Value': net_surplus
                })
        except Exception: continue

    return pd.DataFrame(players_list)

with st.spinner("Fetching live active rosters..."):
    df = fetch_all_mlb_players()

def calculate_rav(row):
    is_pitcher = row['Position'] in ['SP', 'RP']
    discount = RISK_DISCOUNT_MATRIX['MLB_Pitcher'] if is_pitcher else RISK_DISCOUNT_MATRIX['MLB_Position']
    return round(row['Net_Trade_Asset_Value'] * discount, -3)

df['Risk_Weighted_Surplus'] = df.apply(calculate_rav, axis=1)
df['Implied_WAR'] = (df['Gross_Market_Value'] / WAR_MARKET_RATE).round(1)

df['Label'] = (
    df['Name'] + " (" + df['Position'] + ", Age " + df['Age'].astype(str) + ") | RAV: $" + 
    df['Risk_Weighted_Surplus'].map('{:,.0f}'.format) + 
    " | WAR: " + df['Implied_WAR'].astype(str)
)

parent_orgs = sorted(df['Parent_MLB_Org'].dropna().unique().tolist())

# 3. Sidebar Controls (Including Playoff Push Context)
st.sidebar.header("⚙️ Executive Trade Desk")
team_a = st.sidebar.selectbox("Select Team A", parent_orgs, index=0)
default_b = 1 if len(parent_orgs) > 1 else 0
team_b = st.sidebar.selectbox("Select Team B", parent_orgs, index=default_b)

if team_a == team_b:
    st.warning("Select two distinct organizations.")
    st.stop()

st.sidebar.divider()
st.sidebar.subheader("🏆 Playoff Push & Context")

status_options = ["All-In Contender (Playoff Push)", "In the Hunt (Balanced)", "Seller / Rebuilding"]
status_a = st.sidebar.selectbox(f"{team_a} Status:", status_options, index=0)
needs_a = st.sidebar.multiselect(f"{team_a} Primary Needs:", ['SP', 'RP', 'C', 'SS', 'CF', '1B', '3B', '2B', 'OF', 'DH'])

status_b = st.sidebar.selectbox(f"{team_b} Status:", status_options, index=2)
needs_b = st.sidebar.multiselect(f"{team_b} Primary Needs:", ['SP', 'RP', 'C', 'SS', 'CF', '1B', '3B', '2B', 'OF', 'DH'])

# Multipliers based on Playoff Push Context
multiplier_map = {"All-In Contender (Playoff Push)": 1.25, "In the Hunt (Balanced)": 1.00, "Seller / Rebuilding": 0.85}
mult_a = multiplier_map[status_a]
mult_b = multiplier_map[status_b]

st.sidebar.divider()
st.sidebar.subheader("💵 Cash & CBT Controls")
cash_sender = st.sidebar.radio("Cash Sender:", ["None", f"{team_a} sends cash", f"{team_b} sends cash"])
cash_amount = 0
if cash_sender != "None":
    cash_amount = st.sidebar.slider("Cash Amount ($)", 0, 30000000, 5000000, 500000, format="$%d")

# 4. Outgoing Roster Calculations
roster_a = df[df['Parent_MLB_Org'] == team_a].sort_values('Risk_Weighted_Surplus', ascending=False)
roster_b = df[df['Parent_MLB_Org'] == team_b].sort_values('Risk_Weighted_Surplus', ascending=False)
display_cols = ['Name', 'Position', 'Age', 'Salary', 'Implied_WAR', 'Risk_Weighted_Surplus']

col1, col2 = st.columns(2)

with col1:
    st.subheader(f"🏛️ {team_a} Outgoing Assets")
    sel_a = st.multiselect(f"Select assets from {team_a}:", roster_a['Label'].tolist(), key="s_a")
    assets_a = roster_a[roster_a['Label'].isin(sel_a)]
    
    base_rav_a = assets_a['Risk_Weighted_Surplus'].sum() + (cash_amount if cash_sender == f"{team_a} sends cash" else 0)
    salary_a = assets_a['Salary'].sum()
    war_a = assets_a['Implied_WAR'].sum()
    
    # Check if Team A assets fulfill Team B needs (+15% Need Bonus)
    matched_needs_b = [p for p in assets_a['Position'].tolist() if p in needs_b]
    need_bonus_b = 1.15 if len(matched_needs_b) > 0 else 1.00
    
    # Context-Adjusted Value for Team B receiving Team A's assets
    context_val_a_to_b = base_rav_a * mult_b * need_bonus_b
    
    st.dataframe(assets_a[display_cols], hide_index=True, use_container_width=True)
    m1, m2, m3 = st.columns(3)
    m1.metric("Base RAV Out", f"${base_rav_a:,.0f}")
    m2.metric("WAR Out", f"{war_a:.1f} WAR")
    m3.metric("Payroll Shed", f"${salary_a:,.0f}")

with col2:
    st.subheader(f"🏛️ {team_b} Outgoing Assets")
    sel_b = st.multiselect(f"Select assets from {team_b}:", roster_b['Label'].tolist(), key="s_b")
    assets_b = roster_b[roster_b['Label'].isin(sel_b)]
    
    base_rav_b = assets_b['Risk_Weighted_Surplus'].sum() + (cash_amount if cash_sender == f"{team_b} sends cash" else 0)
    salary_b = assets_b['Salary'].sum()
    war_b = assets_b['Implied_WAR'].sum()
    
    # Check if Team B assets fulfill Team A needs (+15% Need Bonus)
    matched_needs_a = [p for p in assets_b['Position'].tolist() if p in needs_a]
    need_bonus_a = 1.15 if len(matched_needs_a) > 0 else 1.00
    
    # Context-Adjusted Value for Team A receiving Team B's assets
    context_val_b_to_a = base_rav_b * mult_a * need_bonus_a
    
    st.dataframe(assets_b[display_cols], hide_index=True, use_container_width=True)
    m4, m5, m6 = st.columns(3)
    m4.metric("Base RAV Out", f"${base_rav_b:,.0f}")
    m5.metric("WAR Out", f"{war_b:.1f} WAR")
    m6.metric("Payroll Shed", f"${salary_b:,.0f}")

st.divider()

# 5. Executive Trade Analytics & Need Breakdown
if sel_a or sel_b:
    st.header("📊 Situational Trade Analytics & Executive Verdict")
    
    raw_gap = base_rav_a - base_rav_b
    context_gap = context_val_a_to_b - context_val_b_to_a
    abs_context_gap = abs(context_gap)
    favored = team_b if context_gap > 0 else team_a
    net_salary = salary_a - salary_b
    net_war = war_a - war_b

    v1, v2, v3 = st.columns(3)
    v1.metric("Context-Adjusted Equity Gap", f"${abs_context_gap:,.0f}", delta=f"Favors {favored}")
    v2.metric("Net WAR Exchange", f"{abs(net_war):.1f} WAR", delta=f"{team_a if net_war < 0 else team_b} gains +{abs(net_war):.1f} WAR")
    v3.metric("Payroll Shift", f"${abs(net_salary):,.0f}", delta=f"{team_a if net_salary > 0 else team_b} sheds payroll")

    # Positional Need Assessment
    st.subheader("🎯 Positional Need Fulfillment Diagnostics")
    c1, c2 = st.columns(2)
    with c1:
        if matched_needs_a:
            st.success(f"✅ **{team_a} Need Met:** Acquiring {', '.join(set(matched_needs_a))} (+15% Target Need Premium Applied)")
        else:
            st.info(f"ℹ️ **{team_a}:** No targeted position needs fulfilled in this package.")
    with c2:
        if matched_needs_b:
            st.success(f"✅ **{team_b} Need Met:** Acquiring {', '.join(set(matched_needs_b))} (+15% Target Need Premium Applied)")
        else:
            st.info(f"ℹ️ **{team_b}:** No targeted position needs fulfilled in this package.")

    # Executive Briefing Memo Output
    st.divider()
    st.subheader("📋 Executive GM Briefing Memo")
    
    if abs_context_gap <= 6000000:
        status_text = "ACCEPTED — SITUATIONALLY BALANCED DEAL FOR BOTH CLUBS"
    else:
        status_text = f"REJECTED — UNBALANCED LEVERAGE (FAVORS {favored.upper()} BY ${abs_context_gap:,.0f})"
        
    memo = f"""
======================================================================
BASEBALL OPERATIONS EXECUTIVE BRIEFING (PLAYOFF PUSH CONTEXT)
======================================================================
TEAMS: {team_a} [{status_a}] <---> {team_b} [{status_b}]
RECOMMENDATION: {status_text}

1. SITUATIONAL & NEED ASSESSMENT:
   - {team_a} Primary Needs Targeted: {', '.join(needs_a) if needs_a else 'None Specified'}
   - {team_b} Primary Needs Targeted: {', '.join(needs_b) if needs_b else 'None Specified'}
   - Need Fulfillment: {team_a} acquiring {set(matched_needs_a) if matched_needs_a else 'None'} | {team_b} acquiring {set(matched_needs_b) if matched_needs_b else 'None'}

2. ASSET EXCHANGE & CONTEXTUAL VALUATION:
   - {team_a} Outgoing: ${base_rav_a:,.0f} Base RAV | {war_a:.1f} WAR
   - {team_b} Outgoing: ${base_rav_b:,.0f} Base RAV | {war_b:.1f} WAR
   - Context-Adjusted Value Delta: ${abs_context_gap:,.0f} (Favors {favored})

3. FINANCIAL & LEVERAGE SUMMARY:
   - Cash Component: {cash_sender} (${cash_amount:,.0f})
   - Net Contract Salary Transferred: ${abs(net_salary):,.0f}
   - Strategic Fit: {"Contender acquiring immediate win equity." if mult_a > 1.0 or mult_b > 1.0 else "Standard market value exchange."}
======================================================================
"""
    st.code(memo, language="text")
