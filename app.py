import streamlit as st
import pandas as pd

# 1. Page Configuration
st.set_page_config(
    page_title="MLB/MiLB Trade Evaluator",
    page_icon="⚾",
    layout="wide"
)

st.title("⚾ Front-Office Trade Evaluator")
st.caption("Standardized Surplus Asset Equity & Trade Engine")

# 2. Load Dataset safely
@st.cache_data
def load_data():
    df = pd.read_csv("Full_MLB_and_MiLB_System_Valuations.csv")
    return df

try:
    df = load_data()
except FileNotFoundError:
    st.error("Error: Could not find 'Full_MLB_and_MiLB_System_Valuations.csv'. Make sure the CSV file is uploaded to GitHub.")
    st.stop()

# 3. Detect available columns safely
has_salary = 'Salary' in df.columns
has_gross = 'Gross_Market_Value' in df.columns
has_age = 'Age' in df.columns

# Generate dropdown labels dynamically based on existing columns
if has_gross and has_salary:
    df['Label'] = (
        df['Name'] + " (" + df['Position'] + ") | Gross: $" + 
        df['Gross_Market_Value'].map('{:,.0f}'.format) + 
        " | Sal: $" + df['Salary'].map('{:,.0f}'.format) + 
        " | Net Surplus: $" + df['Net_Trade_Asset_Value'].map('{:,.0f}'.format)
    )
else:
    df['Label'] = (
        df['Name'] + " (" + df['Position'] + ") | Net Asset Val: $" + 
        df['Net_Trade_Asset_Value'].map('{:,.0f}'.format)
    )

# Get unique list of parent MLB organizations
parent_orgs = sorted(df['Parent_MLB_Org'].dropna().unique().tolist())

# 4. Sidebar Trade Setup
st.sidebar.header("Trade Setup")
team_a = st.sidebar.selectbox("Select Team A", parent_orgs, index=0)
default_team_b_idx = 1 if len(parent_orgs) > 1 else 0
team_b = st.sidebar.selectbox("Select Team B", parent_orgs, index=default_team_b_idx)

if team_a == team_b:
    st.warning("Please select two different teams to evaluate a trade.")
    st.stop()

# Filter rosters
roster_a = df[df['Parent_MLB_Org'] == team_a].sort_values(by='Net_Trade_Asset_Value', ascending=False)
roster_b = df[df['Parent_MLB_Org'] == team_b].sort_values(by='Net_Trade_Asset_Value', ascending=False)

# Build display_cols ONLY using columns that exist in the CSV
display_cols = ['Name', 'Position']
if has_age: display_cols.append('Age')
if has_gross: display_cols.append('Gross_Market_Value')
if has_salary: display_cols.append('Salary')
if 'Level' in df.columns: display_cols.append('Level')
display_cols.append('Net_Trade_Asset_Value')

# Ensure we only request columns that exist in the dataframe
display_cols = [col for col in display_cols if col in df.columns]

# 5. UI Layout: Two Trade Sides
col1, col2 = st.columns(2)

with col1:
    st.subheader(f"🏛️ {team_a} Assets Sent")
    selected_labels_a = st.multiselect(
        f"Select players from {team_a}:",
        options=roster_a['Label'].tolist(),
        key="team_a_select"
    )
    assets_a = roster_a[roster_a['Label'].isin(selected_labels_a)]
    total_val_a = assets_a['Net_Trade_Asset_Value'].sum()
    total_salary_a = assets_a['Salary'].sum() if has_salary else 0
    
    st.dataframe(
        assets_a[display_cols],
        hide_index=True,
        use_container_width=True
    )
    
    m_col1, m_col2 = st.columns(2)
    m_col1.metric(label="Total Net Asset Value Out", value=f"${total_val_a:,.0f}")
    if has_salary:
        m_col2.metric(label="Total Payroll Shed", value=f"${total_salary_a:,.0f}")

with col2:
    st.subheader(f"🏛️ {team_b} Assets Sent")
    selected_labels_b = st.multiselect(
        f"Select players from {team_b}:",
        options=roster_b['Label'].tolist(),
        key="team_b_select"
    )
    assets_b = roster_b[roster_b['Label'].isin(selected_labels_b)]
    total_val_b = assets_b['Net_Trade_Asset_Value'].sum()
    total_salary_b = assets_b['Salary'].sum() if has_salary else 0
    
    st.dataframe(
        assets_b[display_cols],
        hide_index=True,
        use_container_width=True
    )
    
    m_col3, m_col4 = st.columns(2)
    m_col3.metric(label="Total Net Asset Value Out", value=f"${total_val_b:,.0f}")
    if has_salary:
        m_col4.metric(label="Total Payroll Shed", value=f"${total_salary_b:,.0f}")

st.divider()

# 6. Financial & Trade Balance Verdict
st.header("📊 Trade Equity & Financial Analysis")

net_difference = total_val_a - total_val_b
abs_difference = abs(net_difference)
net_salary_swap = total_salary_a - total_salary_b

if len(selected_labels_a) == 0 or len(selected_labels_b) == 0:
    st.info("Select at least one player from both teams to evaluate trade balance.")
else:
    v_col1, v_col2 = st.columns(2)
    
    with v_col1:
        st.metric(
            label="Net Trade Value Difference", 
            value=f"${abs_difference:,.0f}",
            delta=f"{team_a if net_difference > 0 else team_b} Surrendering More Asset Value",
            delta_color="inverse"
        )
        
    with v_col2:
        if abs_difference <= 5000000:
            st.success("🟢 VERDICT: FAIR & BALANCED TRADE")
            st.write(f"The net value gap is under $5.0M (${abs_difference:,.0f}). Asset equity is balanced.")
        elif net_difference > 5000000:
            st.error(f"🔴 VERDICT: UNBALANCED (FAVORS {team_b.upper()})")
            st.write(f"**{team_a}** is giving up **${abs_difference:,.0f}** more net asset value than they receive.")
        else:
            st.error(f"🔴 VERDICT: UNBALANCED (FAVORS {team_a.upper()})")
            st.write(f"**{team_b}** is giving up **${abs_difference:,.0f}** more net asset value than they receive.")
            
    if has_salary and abs(net_salary_swap) > 0:
        st.caption(f"💵 **Payroll Impact:** {team_a if net_salary_swap > 0 else team_b} saves **${abs(net_salary_swap):,.0f}** in net contract payroll.")
