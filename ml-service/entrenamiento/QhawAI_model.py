import pandas as pd, numpy as np
f = 'INF_METEOROLOGICA_DIARIA_-_16209.xlsx'

# Pasos 1-3: leer como texto (conserva ceros en CODIGO), solo columnas A–I
d = pd.read_excel(f, usecols=range(9), dtype=str)
d.columns = ['CODIGO','NOMBRE','AÑO','MES','DIA','TMAX','TMIN','HR_M','PP']
for c in ['AÑO','MES','DIA']:
    d[c] = d[c].astype(int)

# Paso 4: S/D -> vacío ; -888 -> 0 ; a número
d['pp'] = pd.to_numeric(d['PP'].str.strip().replace({'S/D': np.nan, '-888': '0'}))
print(d['pp'].isna().sum(), d['pp'].min(), d['pp'].max())   # 32988  0.0  75.2


# Paso 5: filtrar estaciones malas y años
d = d[~d['NOMBRE'].isin(['LAMPA','LUCANAS','PAUZA','CHILCAYOC'])]
d = d[d['AÑO'] >= 1993]

# Pasos 6-7: agrupar a mensual (count() cuenta solo los días con dato)
m = d.groupby(['CODIGO','NOMBRE','AÑO','MES']).agg(
        DiasConDato=('pp','count'), PP_total=('pp','sum')).reset_index()

# Paso 8: regla del 90 %
m['DiasMes'] = pd.to_datetime(dict(year=m['AÑO'], month=m['MES'], day=1)).dt.days_in_month
m['Cobertura'] = m['DiasConDato'] / m['DiasMes']
m['PP_mensual'] = m['PP_total'].where(m['Cobertura'] >= 0.9)   # si no cumple -> vacío
print(m['PP_mensual'].notna().sum())   # 4295 (igual que en Power BI)