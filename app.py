from pathlib import Path
import pandas as pd
import numpy as np
import plotly.express as px
import streamlit as st

DATA = Path(__file__).parent / 'data' / 'app'
st.set_page_config(page_title='Clinical Trial Termination', layout='wide')

@st.cache_data
def load(name):
    return pd.read_csv(DATA / name)

page = st.sidebar.radio('Page', ['1. Data', '2. Curves', '3. Risk factors',
                                 '4. Model quality', '5. Active trials'])

# ---------------- Page 1: Data ----------------
if page == '1. Data':
    st.title('Which clinical trials get terminated, and when?')
    st.write('Phase 2 and 3 trials from ClinicalTrials.gov (AACT snapshot, 12 Sep 2026).')

    log = load('exclusion_log.csv')
    log['reason'] = log['reason'].replace({
    'Withdrawn (set aside for sub-question 8)': 'Withdrawn (analyzed separately)',
    'Duration over 20': 'Duration over 20 years'})
    summ = load('cohort_summary.csv')
    term_share = summ.loc[summ['overall_status'] == 'TERMINATED', 'n'].sum() / summ['n'].sum()

    c1, c2, c3 = st.columns(3)
    c1.metric('Trials pulled from registry', f"{log['n_remaining'].iloc[0]:,}")
    c2.metric('Trials analyzed', f"{log['n_remaining'].iloc[-1]:,}")
    c3.metric('Share terminated', f'{term_share:.1%}')

    fig = px.bar(log.iloc[1:], x='n_removed', y='reason', orientation='h',
                 title='Trials removed at each cleaning step',
                 labels={'n_removed': 'Trials removed', 'reason': ''})
    fig.update_yaxes(autorange='reversed')
    st.plotly_chart(fig, use_container_width=True)

    st.subheader('Trials by phase and sponsor')
    st.dataframe(summ.pivot_table(index='phase', columns='sponsor_type',
                                  values='n', aggfunc='sum'))

# ---------------- Page 2: Curves ----------------
elif page == '2. Curves':
    st.title('When do trials get terminated?')
    st.write('Each line shows the share of trials terminated by each year after they started. '
             'Trials that completed count as not terminated, so these are real-world probabilities.')

    curves = load('curves.csv')
    names = {'phase': 'Phase', 'sponsor_type': 'Sponsor type', 'area_grp': 'Therapeutic area',
             'enroll_bin': 'Enrollment size', 'start_era': 'Start period',
             'allocation_grp': 'Randomization', 'masking_grp': 'Blinding',
             'dmc_grp': 'Data monitoring committee', 'sites_bin': 'Number of sites',
             'arms_bin': 'Number of arms', 'us_grp': 'US site'}

    factor = st.selectbox('Compare trials by', list(names), format_func=names.get)
    sub = curves[curves['factor'] == factor].copy()

    options = sorted(sub['group'].unique())
    chosen = st.multiselect('Groups to show', options,
                            default=options if len(options) <= 6 else options[:6])
    max_years = st.slider('Years since start', 1, 15, 10)

    sub = sub[sub['group'].isin(chosen) & (sub['years'] <= max_years)]
    sub['label'] = sub['group'] + ' (n=' + sub['n'].map('{:,}'.format) + ')'

    fig = px.line(sub, x='years', y='cif', color='label', line_shape='hv',
                  labels={'years': 'Years since trial start',
                          'cif': 'Share terminated', 'label': ''})
    fig.update_yaxes(tickformat='.0%')
    st.plotly_chart(fig, width='stretch')

    t5 = load('cif_5yr.csv')
    t5 = t5[t5['factor'] == factor]
    if len(t5):
        st.subheader('Chance of termination within 5 years (with 95% CI)')
        t5 = t5.assign(err_hi=t5['upper'] - t5['cif_5yr'],
                       err_lo=t5['cif_5yr'] - t5['lower'])
        fig5 = px.bar(t5.sort_values('cif_5yr'), x='cif_5yr', y='group', orientation='h',
                      error_x='err_hi', error_x_minus='err_lo',
                      labels={'cif_5yr': 'Share terminated by year 5', 'group': ''})
        fig5.update_xaxes(tickformat='.0%')
        st.plotly_chart(fig5, width='stretch')

# ---------------- Page 3: Risk factors ----------------
elif page == '3. Risk factors':
    st.title('Which trial characteristics raise or lower termination risk?')
    st.write('Hazard ratios from a Cox model that looks at all factors at once. '
             'HR = 2 means twice the termination rate of the reference group; '
             'HR = 0.5 means half. Bars crossing the dashed line mean no clear effect.')

    hr = load('hazard_ratios.csv')
    hr = hr[~hr['covariate'].str.endswith('_x_late')]

    prefixes = {'phase_': 'Phase', 'sponsor_type_': 'Sponsor', 'area_grp_': 'Therapeutic area',
                'allocation_grp_': 'Randomization', 'masking_grp_': 'Blinding',
                'dmc_grp_': 'Data monitoring committee', 'sites_bin_': 'Number of sites',
                'arms_bin_': 'Number of arms', 'us_grp_': 'US site'}
    for p, name in prefixes.items():
        mask = hr['covariate'].str.startswith(p)
        hr.loc[mask, 'factor'] = name
        hr.loc[mask, 'group'] = hr.loc[mask, 'covariate'].str[len(p):]

    hr['effect'] = np.select([hr['lower'] > 1, hr['upper'] < 1],
                             ['Raises risk', 'Lowers risk'], 'No clear effect')

    chosen = st.multiselect('Factors to show', list(prefixes.values()),
                            default=['Phase', 'Sponsor', 'Number of sites', 'US site', 'Blinding'])
    sub = hr[hr['factor'].isin(chosen)].copy()
    sub['label'] = sub['factor'] + ': ' + sub['group']

    fig = px.scatter(sub, x='HR', y='label', color='effect', log_x=True,
                     error_x=sub['upper'] - sub['HR'], error_x_minus=sub['HR'] - sub['lower'],
                     color_discrete_map={'Raises risk': '#e4572e', 'Lowers risk': '#2e86ab',
                                         'No clear effect': '#9e9e9e'},
                     labels={'HR': 'Hazard ratio (log scale)', 'label': '', 'effect': ''},
                     height=max(300, 32 * len(sub)))
    fig.add_vline(x=1, line_dash='dash', line_color='white')
    sub = sub.sort_values(['factor', 'HR'])
    fig.update_xaxes(tickvals=[0.25, 0.5, 1, 2, 3], ticktext=['0.25', '0.5', '1', '2', '3'])
    st.plotly_chart(fig, width='stretch')

    st.caption('Reference groups: Phase 2, Academic/Other sponsor, Neoplasms, randomized, '
               'double-or-more blind, has DMC, 1 site, 1 arm, no US site. '
               'Model stratified by start period (2008–12, 2013–17, 2018–22, 2023–26).')

    st.subheader('Some effects change over time')
    st.write('For these three factors, the risk is different in the first 3 years than afterward.')
    el = load('hr_early_late.csv')
    el['factor'] = el['factor'].replace({'sponsor_type_Industry': 'Industry sponsor',
                                         'us_grp_US site': 'Has a US site',
                                         'sites_bin_21+': '21+ sites'})
    st.dataframe(el.round(2), hide_index=True)

    # ---------------- Page 4: Model quality ----------------
elif page == '4. Model quality':
    st.title('How good is the model?')

    m = load('metrics.csv').set_index('metric')['value']
    c1, c2, c3 = st.columns(3)
    c1.metric('C-index (full model)', f"{m['C-index (full)']:.3f}")
    c2.metric('95% confidence interval',
              f"{m['C-index 95% CI low']:.3f} – {m['C-index 95% CI high']:.3f}")
    c3.metric('Baseline (phase + sponsor only)', f"{m['C-index (baseline)']:.3f}")
    st.caption('Tested on trials that started in 2017 or later; the model learned only from 2008–2016 trials. '
               'C-index = how often the model ranks the trial terminated sooner as riskier. 0.5 = coin flip.')

    st.subheader('Calibration: do predicted risks match what happened?')
    cal = load('calibration.csv')
    fig = px.line(cal, x='predicted', y='observed', color='horizon', markers=True,
                  hover_data=['risk group', 'n'],
                  labels={'predicted': 'Predicted chance of termination',
                          'observed': 'Observed share terminated', 'horizon': ''})
    lim = cal[['predicted', 'observed']].max().max() * 1.1
    fig.add_shape(type='line', x0=0, y0=0, x1=lim, y1=lim,
                  line=dict(dash='dash', color='gray'))
    fig.update_xaxes(tickformat='.0%', range=[0, lim])
    fig.update_yaxes(tickformat='.0%', range=[0, lim])
    st.plotly_chart(fig, width='stretch')
    st.caption('Each dot is one quarter of test trials, from lowest to highest predicted risk. '
               'Dots on the dashed line = perfect predictions; above it = the model underestimates.')

    st.subheader('Do the results hold under different data choices?')
    sens = load('sensitivity.csv')
    st.dataframe(sens.round(2), hide_index=True)
    st.caption('A: trials with estimated end dates removed. B: trials starting before 2008 included. '
               'C: late registration ignored. Hazard ratios barely change, so the findings are robust.')

    # ---------------- Page 5: Active trials ----------------
elif page == '5. Active trials':
    st.title('Risk for trials still running today')
    st.write("For each trial still active at the snapshot date, the model's chance that it is "
             "terminated in the next 6, 12 or 24 months, given how long it has already run.")

    pred = load('active_predictions.csv')

    # --- look up one trial ---
    nct = st.text_input('Look up a trial by NCT ID (e.g. NCT05571059)').strip().upper()
    if nct:
        row = pred[pred['nct_id'] == nct]
        if row.empty:
            st.warning('Not found. It may not be an active Phase 2/3 trial in this dataset.')
        else:
            r = row.iloc[0]
            st.write(f"**{r['phase']} · {r['sponsor_type']} · {r['area_grp']} · "
                     f"running {r['age_years']:.1f} years**")
            c1, c2, c3 = st.columns(3)
            c1.metric('Terminated within 6 months', f"{r['term_6mo']:.1%}")
            c2.metric('Terminated within 12 months', f"{r['term_12mo']:.1%}")
            c3.metric('Terminated within 24 months', f"{r['term_24mo']:.1%}")
            if r['age_years'] > 15:
                st.caption('This trial has run over 15 years; few trials run that long, '
                           'so this prediction is less reliable.')

    st.divider()

    # --- browse all active trials ---
    c1, c2, c3 = st.columns(3)
    phases = c1.multiselect('Phase', sorted(pred['phase'].unique()))
    sponsors = c2.multiselect('Sponsor', sorted(pred['sponsor_type'].unique()))
    areas = c3.multiselect('Therapeutic area', sorted(pred['area_grp'].unique()))

    sub = pred.copy()
    if phases:   sub = sub[sub['phase'].isin(phases)]
    if sponsors: sub = sub[sub['sponsor_type'].isin(sponsors)]
    if areas:    sub = sub[sub['area_grp'].isin(areas)]

    st.metric(f'Trials shown: {len(sub):,}',
              f"{sub['term_12mo'].median():.1%} median 12-month termination risk",
              delta_color='off')

    fig = px.histogram(sub, x='term_12mo', nbins=40,
                       labels={'term_12mo': 'Chance of termination in the next 12 months'})
    fig.update_xaxes(tickformat='.0%')
    fig.update_yaxes(title='Number of trials')
    st.plotly_chart(fig, width='stretch')

    show = sub.sort_values('term_12mo', ascending=False).copy()
    show['link'] = 'https://clinicaltrials.gov/study/' + show['nct_id']
    for c in ['term_6mo', 'term_12mo', 'term_24mo']:
        show[c] = show[c] * 100
    st.dataframe(
        show[['link', 'phase', 'sponsor_type', 'area_grp', 'age_years',
              'term_6mo', 'term_12mo', 'term_24mo']],
        hide_index=True,
        column_config={
            'link': st.column_config.LinkColumn('Trial', display_text=r'https://clinicaltrials\.gov/study/(.*)'),
            'phase': 'Phase', 'sponsor_type': 'Sponsor', 'area_grp': 'Area',
            'age_years': st.column_config.NumberColumn('Years running', format='%.1f'),
            'term_6mo':  st.column_config.NumberColumn('6 mo', format='%.1f%%'),
            'term_12mo': st.column_config.NumberColumn('12 mo', format='%.1f%%'),
            'term_24mo': st.column_config.NumberColumn('24 mo', format='%.1f%%'),
        })
    st.caption('Sorted from highest 12-month risk. Click a trial ID to open it on ClinicalTrials.gov.')