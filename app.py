# mlb-trade-evaluatorimport streamlit as st
import pandas as pd

# 1. Page Configuration
st.set_page_config(
    page_title="MLB/MiLB Trade Evaluator",
    page_icon="⚾",
    layout="wide"
)

# Custom Styling
st.markdown("""
    <style>
    .metric-card {
        background-color: #f8f9fa;
        border-radius: 10px;
        padding: 15px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.05);
    }
    </style>
""", unsafe_allow_html=True)

st.title("⚾ Front-Office Trade Evaluator")
st.caption("Standardized Surplus Asset Equity Engine across MLB & MiLB Systems")

# 2. Load Dataset
@st.cache_data
def load_data():
    df = pd.read_csv("Full_MLB_and_MiLB_System_Valuations.csv")
    return df

try:
    df = load_data()
except FileNotFoundError:
    st.error("Error: Could not find 'Full_MLB_and_MiLB_System_Valuations.csv'. Make sure the CSV file is in the same folder as app.py.")
    st.stop()

# Get unique list of parent MLB organizations
parent_orgs = sorted(df['Parent_MLB_Org'].dropna().unique().tolist())

# 3. Sidebar Selection Options
st.sidebar.header("Trade Setup")
team_a = st.sidebar.selectbox("Select Team A", parent_orgs, index=0)
default_team_b_idx = 1 if len(parent_orgs) > 1 else 0
team_b = st.sidebar.selectbox("Select Team B", parent_orgs, index=default_team_b_idx)

if team_a == team_b:
    st.warning("Please select two different teams to evaluate a trade.")
    st.stop()

# Filter rosters for selected teams
roster_a = df[df['Parent_MLB_Org'] == team_a].sort_values(by='Net_Trade_Asset_Value', ascending=False)
roster_b = df[df['Parent_MLB_Org'] == team_b].sort_values(by='Net_Trade_Asset_Value', ascending=False)

# Create selectable display labels
roster_a['Label'] = roster_a['Name'] + " (" + roster_a['Position'] + " - " + roster_a['Level'] + ") | Asset Val: $" + roster_a['Net_Trade_Asset_Value'].map('{:,.0f}'.format)
roster_b['Label'] = roster_b['Name'] + " (" + roster_b['Position'] + " - " + roster_b['Level'] + ") | Asset Val: $" + roster_b['Net_Trade_Asset_Value'].map('{:,.0f}'.format)

# 4. User Interface Layout: Two Trade Sides
col1, col2 = st.columns(2)

with col1:
    st.subheader(f"🏛️ {team_a} Assets Sent")
    selected_labels_a = st.multiselect(
        f"Select players/prospects from {team_a}:",
        options=roster_a['Label'].tolist(),
        key="team_a_select"
    )
    assets_a = roster_a[roster_a['Label'].isin(selected_labels_a)]
    total_val_a = assets_a['Net_Trade_Asset_Value'].sum()
    
    st.dataframe(
        assets_a[['Name', 'Position', 'Level', 'Net_Trade_Asset_Value']],
        hide_index=True,
        use_container_width=True
    )
    st.metric(label=f"Total {team_a} Value Out", value=f"${total_val_a:,.0f}")

with col2:
    st.subheader(f"🏛️ {team_b} Assets Sent")
    selected_labels_b = st.multiselect(
        f"Select players/prospects from {team_b}:",
        options=roster_b['Label'].tolist(),
        key="team_b_select"
    )
    assets_b = roster_b[roster_b['Label'].isin(selected_labels_b)]
    total_val_b = assets_b['Net_Trade_Asset_Value'].sum()
    
    st.dataframe(
        assets_b[['Name', 'Position', 'Level', 'Net_Trade_Asset_Value']],
        hide_index=True,
        use_container_width=True
    )
    st.metric(label=f"Total {team_b} Value Out", value=f"${total_val_b:,.0f}")

st.divider()

# 5. Trade Balance & Executive Verdict
st.header("📊 Trade Equity Analysis")

net_difference = total_val_a - total_val_b
abs_difference = abs(net_difference)

if len(selected_labels_a) == 0 or len(selected_labels_b) == 0:
    st.info("Select at least one asset from both teams to evaluate trade balance.")
else:
    col_v1, col_v2 = st.columns(2)
    
    with col_v1:
        st.metric(
            label="Net Value Difference", 
            value=f"${abs_difference:,.0f}",
            delta=f"{team_a if net_difference > 0 else team_b} Overpaying",
            delta_color="inverse"
        )
        
    with col_v2:
        if abs_difference <= 5000000:
            st.success("🟢 VERDICT: FAIR & BALANCED TRADE")
            st.write(f"The net value difference is under $5.0M (${abs_difference:,.0f}). This trade represents a balanced exchange of asset equity for both clubs.")
        elif net_difference > 5000000:
            st.error(f"🔴 VERDICT: UNBALANCED (FAVORS {team_b.upper()})")
            st.write(f"**{team_a}** is surrendering **${abs_difference:,.0f}** more net asset value than they are receiving. **{team_b}** should include additional prospects/cash compensation.")
        else:
            st.error(f"🔴 VERDICT: UNBALANCED (FAVORS {team_a.upper()})")
            st.write(f"**{team_b}** is surrendering **${abs_difference:,.0f}** more net asset value than they are receiving. **{team_a}** should include additional prospects/cash compensation.")
