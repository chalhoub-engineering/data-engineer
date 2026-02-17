import streamlit as st
import duckdb
import pandas as pd

# Connect to database
con = duckdb.connect("../openmeteo_pipeline/data/weather.duckdb", read_only=True)

st.title("🌍 Environmental Dashboard")
st.markdown("Weather and air quality data from Open-Meteo")

# Info section
with st.expander("ℹ️ About the data"):
    st.markdown("""
    **PM2.5**: Fine particles ≤2.5µm. WHO guideline: <15 µg/m³. Can penetrate lungs and bloodstream.  
    **PM10**: Coarse particles ≤10µm. Can irritate airways.  
    **Ozone**: Ground-level O₃. Can cause respiratory problems.  
    **UV Index**: 0-2 (Low), 3-5 (Moderate), 6-7 (High), 8-10 (Very High), 11+ (Extreme)
    
    **Hot & Hazy**: Hours when temp >35°C AND PM2.5 >25 µg/m³ (health risk)  
    **24h Avg**: Rolling average over past 24 hours  
    **Air Quality**: Good (<15), Moderate (15-25), Poor (>25 µg/m³)
    
    Data from [Open-Meteo API](https://open-meteo.com/)
    """)

# Get cities and date range
cities = con.execute("SELECT DISTINCT city FROM v_env_hourly ORDER BY city").fetchdf()['city'].tolist()
date_range = con.execute("SELECT MIN(ts_utc), MAX(ts_utc) FROM v_env_hourly").fetchone()

if not date_range[0]:
    st.warning("No data available")
    st.stop()

min_date = pd.to_datetime(date_range[0]).date()
max_date = pd.to_datetime(date_range[1]).date()

# Filters
st.sidebar.header("Filters")
selected_cities = st.sidebar.multiselect("Cities", cities, default=cities)
date_from = st.sidebar.date_input("From", min_date, min_value=min_date, max_value=max_date)
date_to = st.sidebar.date_input("To", max_date, min_value=min_date, max_value=max_date)

if not selected_cities:
    st.info("Select at least one city")
    st.stop()

# Query data
cities_str = "', '".join(selected_cities)
df = con.execute(f"""
    SELECT * FROM v_env_hourly 
    WHERE city IN ('{cities_str}')
    AND DATE(ts_utc) BETWEEN '{date_from}' AND '{date_to}'
    ORDER BY ts_utc
""").fetchdf()

con.close()

if df.empty:
    st.warning("No data for selected filters")
    st.stop()

# KPIs
st.header("📊 Key Metrics")
col1, col2, col3, col4 = st.columns(4)

median_temp = df['temp_2m'].median()
col1.metric("Median Temp", f"{median_temp:.1f}°C")

pm25_p95 = df['pm2_5'].quantile(0.95)
col2.metric("PM2.5 (P95)", f"{pm25_p95:.1f} µg/m³")

hot_hazy = len(df[(df['temp_2m'] > 35) & (df['pm2_5'] > 25)])
col3.metric("Hot & Hazy Hours", hot_hazy)

max_uv = df['uv_index'].max()
col4.metric("Max UV Index", f"{max_uv:.1f}")

# Charts
st.header("📈 Hourly Trends")

tab1, tab2, tab3, tab4 = st.tabs(["Temperature", "Air Quality", "Wind & Humidity", "UV Index"])

with tab1:
    st.line_chart(df.pivot(index='ts_utc', columns='city', values='temp_2m'))

with tab2:
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("PM2.5")
        st.line_chart(df.pivot(index='ts_utc', columns='city', values='pm2_5'))
    with col2:
        st.subheader("Ozone")
        st.line_chart(df.pivot(index='ts_utc', columns='city', values='ozone'))

with tab3:
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Wind Speed")
        st.line_chart(df.pivot(index='ts_utc', columns='city', values='wind_10m'))
    with col2:
        st.subheader("Humidity")
        st.line_chart(df.pivot(index='ts_utc', columns='city', values='rh_2m'))

with tab4:
    st.line_chart(df.pivot(index='ts_utc', columns='city', values='uv_index'))

# City comparison
st.header("🌡️ City Comparison")
col1, col2 = st.columns(2)

with col1:
    st.subheader("Avg Temperature")
    avg_temp = df.groupby('city')['temp_2m'].mean().sort_values(ascending=False)
    st.bar_chart(avg_temp)

with col2:
    st.subheader("Avg PM2.5")
    avg_pm25 = df.groupby('city')['pm2_5'].mean().sort_values(ascending=False)
    st.bar_chart(avg_pm25)

# Air quality distribution
st.header("🌫️ Air Quality by City")
aq_by_city = df.groupby(['city', 'air_quality_category']).size().unstack(fill_value=0)
aq_by_city = aq_by_city[['Good', 'Moderate', 'Poor']] if 'Poor' in aq_by_city.columns else aq_by_city
st.bar_chart(aq_by_city)

# Recent data
st.header("📋 Recent Data")
recent = df.tail(20)[['ts_utc', 'city', 'temp_2m', 'rh_2m', 'wind_10m', 'pm2_5', 'pm10', 'ozone', 'uv_index', 'temp_24h_avg', 'pm2_5_24h_avg', 'air_quality_category']].copy()
recent.columns = ['Time (UTC)', 'City', 'Temp (°C)', 'Humidity (%)', 'Wind (m/s)', 'PM2.5', 'PM10', 'Ozone', 'UV', 'Temp 24h Avg', 'PM2.5 24h Avg', 'Air Quality']
st.dataframe(recent, use_container_width=True)

# Insights
st.header("💡 Key Insights")

col1, col2 = st.columns(2)

with col1:
    # Temperature insight from city comparison chart
    avg_temp = df.groupby('city')['temp_2m'].mean().sort_values(ascending=False)
    warmest = avg_temp.idxmax()
    coldest = avg_temp.idxmin()
    temp_diff = avg_temp.max() - avg_temp.min()
    st.info(f"**Temperature**: {warmest} is warmest at {avg_temp.max():.1f}°C, while {coldest} is coolest at {avg_temp.min():.1f}°C (difference: {temp_diff:.1f}°C)")

with col2:
    # Air quality insight from city comparison chart
    avg_pm25 = df.groupby('city')['pm2_5'].mean().sort_values(ascending=False)
    worst = avg_pm25.idxmax()
    best = avg_pm25.idxmin()
    st.info(f"**Air Quality**: {worst} has highest PM2.5 at {avg_pm25.max():.1f} µg/m³, {best} has lowest at {avg_pm25.min():.1f} µg/m³")

# Air quality distribution insight
aq_counts = df['air_quality_category'].value_counts()
total_hours = len(df)
good_pct = (aq_counts.get('Good', 0) / total_hours * 100)
poor_pct = (aq_counts.get('Poor', 0) / total_hours * 100)

if good_pct > 70:
    st.success(f"✅ Air quality is mostly good: {good_pct:.0f}% of hours have PM2.5 <15 µg/m³")
elif poor_pct > 30:
    st.warning(f"⚠️ Air quality concern: {poor_pct:.0f}% of hours have PM2.5 >25 µg/m³")
else:
    st.info(f"Air quality distribution: {good_pct:.0f}% Good, {poor_pct:.0f}% Poor")
