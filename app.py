import streamlit as st
import pandas as pd
import urllib.request
import json
import datetime

# 1. Page Setup
st.set_page_config(
    page_title="MLB Executive Trade Engine",
    page_icon="⚾",
    layout="wide"
)

st.title("⚾ MLB Front-Office Quantitative Trade Engine")
st.caption("Live MLB System Valuations, Risk-Weighted Equity (RAV), CBT Modeling & Executive GM Memos")

# 2. Financial Benchmarks & Risk Curves (2026 Season)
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

# 3. Live 30-Team MLB API Fetcher with 24-Hour Cache
@st.cache_data(ttl=86400)
def fetch_all_mlb_players():
    url_teams = "https://statsapi.mlb.com/api/v1/teams?sportId=1"
    try:
        req = urllib.request.urlopen(url_teams)
        teams_data = json.loads(req.read().decode('utf-8'))['teams']
    except Exception:
        st.error("Failed to connect to MLB API. Refreshing...")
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
                
                # Fetch age/birthdate
                b_date = None
                try:
                    url_p = f"https://statsapi.mlb.com/api/v1/people/{p_id}"
                    req_p = urllib.request.urlopen(url_p)
                    b_date = json.loads(req_p.read().decode('utf-8'))['people'][0].get('birthDate')
                except Exception: pass
                
                age = calculate_age(b_date)
                
                # Financial Calculations
                pos_mult = SCARCITY_INDEX.get(pos, 1.00)
                if name in CONTRACT_LOOKUP:
                    sal = CONTRACT_LOOKUP[name]
                elif age <= 25:
                    sal = MLB_MINIMUM_SALARY
                elif age <= 28:
                    sal = 4800000
                else:
                    sal = 12500000
                    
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
        except Exception:
            continue

    return pd.DataFrame(players_list)

# Load full 30-team dataset live
with st.spinner("Fetching live 30-team active rosters from MLB API..."):
    df = fetch_all_mlb_players()

# Risk-Weighted Values
def calculate_rav(row):
    is_pitcher = row['Position'] in ['SP', 'RP']
    discount = RISK_DISCOUNT_MATRIX['MLB_Pitcher'] if is_pitcher else RISK_DISCOUNT_MATRIX['MLB_Position']
    return round(row['Net_Trade_Asset_Value'] * discount, -3)

df['Risk_Weighted_Surplus'] = df.apply(calculate_rav, axis=1)
df['Scarcity_Weight'] = df['Position'].map(lambda x: SCARCITY_INDEX.get(x, 1.00))
df['Implied_WAR'] = (df['Gross_Market_Value'] / WAR_MARKET_RATE).round(1)

df['Label'] = (
    df['Name'] + " (" + df['Position'] + ", Age " + df['Age'].astype(str) + ") | RAV: $" + 
    df['Risk_Weighted_Surplus'].map('{:,.0f}'.format) + 
    " | WAR: " + df['Implied_WAR'].astype(str)
)

parent_orgs = sorted(df['Parent_MLB_Org'].dropna().unique().tolist())

# 4. Sidebar Desk Controls
st.sidebar.header("⚙️ Executive Trade Desk")
team_a = st.sidebar.selectbox("Select Team A (Buyer / Seller)", parent_orgs, index=0)
default_b = 1 if len(parent_orgs) > 1 else 0
team_b = st.sidebar.selectbox("Select Team B (Partner)", parent_orgs, index=default_b)

if team_a == team_b:
    st.warning("Select two distinct organizations.")
    st.stop()

st.sidebar.divider()
st.sidebar.subheader("💵 Financial & CBT Controls")
cash_sender = st.sidebar.radio("Cash Sender:", ["None", f"{team_a} sends cash", f"{team_b} sends cash"])
cash_amount = 0
if cash_sender != "None":
    cash_amount = st.sidebar.slider("Cash Amount ($)", 0, 30000000, 5000000, 500000, format="$%d")

team_a_cbt = st.sidebar.number_input(f"{team_a} Payroll ($M)", value=210, step=5) * 1000000
team_b_cbt = st.sidebar.number_input(f"{team_b} Payroll ($M)", value=180, step=5) * 1000000

# 5. Roster Displays
roster_a = df[df['Parent_MLB_Org'] == team_a].sort_values('Risk_Weighted_Surplus', ascending=False)
roster_b = df[df['Parent_MLB_Org'] == team_b].sort_values('Risk_Weighted_Surplus', ascending=False)
display_cols = ['Name', 'Position', 'Age', 'Salary', 'Implied_WAR', 'Risk_Weighted_Surplus']

col1, col2 = st.columns(2)

with col1:
    st.subheader(f"🏛️ {team_a} Outgoing Assets")
    sel_a = st.multiselect(f"Select assets from {team_a}:", roster_a['Label'].tolist(), key="s_a")
    assets_a = roster_a[roster_a['Label'].isin(sel_a)]
    rav_a = assets_a['Risk_Weighted_Surplus'].sum() + (cash_amount if cash_sender == f"{team_a} sends cash" else 0)
    salary_a = assets_a['Salary'].sum()
    war_a = assets_a['Implied_WAR'].sum()
    st.dataframe(assets_a[display_cols], hide_index=True, use_container_width=True)
    m1, m2, m3 = st.columns(3)
    m1.metric("RAV Equity Out", f"${rav_a:,.0f}")
    m2.metric("WAR Out", f"{war_a:.1f} WAR")
    m3.metric("Payroll Shed", f"${salary_a:,.0f}")

with col2:
    st.subheader(f"🏛️ {team_b} Outgoing Assets")
    sel_b = st.multiselect(f"Select assets from {team_b}:", roster_b['Label'].tolist(), key="s_b")
    assets_b = roster_b[roster_b['Label'].isin(sel_b)]
    rav_b = assets_b['Risk_Weighted_Surplus'].sum() + (cash_amount if cash_sender == f"{team_b} sends cash" else 0)
    salary_b = assets_b['Salary'].sum()
    war_b = assets_b['Implied_WAR'].sum()
    st.dataframe(assets_b[display_cols], hide_index=True, use_container_width=True)
    m4, m5, m6 = st.columns(3)
    m4.metric("RAV Equity Out", f"${rav_b:,.0f}")
    m5.metric("WAR Out", f"{war_b:.1f} WAR")
    m6.metric("Payroll Shed", f"${salary_b:,.0f}")

st.divider()

# 6. Executive Verdict & Memo
if sel_a or sel_b:
    st.header("📊 Trade Balance & Executive Verdict")
    rav_gap = rav_a - rav_b
    abs_gap = abs(rav_gap)
    favored = team_b if rav_gap > 0 else team_a
    net_salary = salary_a - salary_b
    net_war = war_a - war_b

    v1, v2, v3 = st.columns(3)
    v1.metric("RAV Gap", f"${abs_gap:,.0f}", delta=f"Favors {favored}")
    v2.metric("WAR Shift", f"{abs(net_war):.1f} WAR", delta=f"{team_b if net_war > 0 else team_a} gains WAR")
    v3.metric("Payroll Shift", f"${abs(net_salary):,.0f}", delta=f"{team_a if net_salary > 0 else team_b} sheds payroll")

    # GM Briefing Memo
    st.divider()
    st.subheader("📋 Executive GM Briefing Memo")
    status = "ACCEPTED — BALANCED TRADE EQUITY" if abs_gap <= 4000000 else f"REJECTED — FAVORS {favored.upper()} BY ${abs_gap:,.0f}"
    
    memo = f"""
======================================================================
BASEBALL OPERATIONS EXECUTIVE BRIEFING
======================================================================
TEAMS: {team_a} <---> {team_b}
RECOMMENDATION: {status}

1. ASSET VALUE EXCHANGE:
   - {team_a} Outgoing: ${rav_a:,.0f} RAV | {war_a:.1f} WAR
   - {team_b} Outgoing: ${rav_b:,.0f} RAV | {war_b:.1f} WAR

2. FINANCIAL & CBT IMPACT:
   - Cash Consideration: {cash_sender} (${cash_amount:,.0f})
   - Net Contract Salary Shift: ${abs(net_salary):,.0f}
======================================================================
"""
    st.code(memo, language="text")
