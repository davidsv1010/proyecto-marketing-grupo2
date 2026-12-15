# ============================================================
# Proyecto Final ADM-3083 · Caso C: Marketing y segmentación
# Archivo del grupo: carga, limpieza, variable calculada,
# filtros, métricas y estructura de pestañas.
# ============================================================
import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import textwrap

# ---------- bloque 1: página y paleta ----------
st.set_page_config(page_title="Marketing y segmentación", layout="wide")

# paleta propia (se usa en TODA la app; nadie usa los colores por defecto de Plotly)
AZUL = "#1F4E79"    # color principal
ROJO = "#C8102E"    # lo que se quiere resaltar
GRIS = "#C9CDD2"    # el resto / contexto
VERDE = "#2E7D5B"   # apoyo (segundo énfasis)

st.title("Marketing y segmentación: ¿quién es el cliente de alto valor?")
st.markdown("---")

# ---------- bloque 2: cargar y limpiar los datos ----------
ANIO_REF = 2014  # último año en que se registró un cliente (Dt_Customer llega a jun-2014)

@st.cache_data
def cargar_datos():
    # utf-8-sig quita el carácter invisible que viene al inicio del CSV
    df = pd.read_csv("marketing_campaign.csv", encoding="utf-8-sig")
    log = {"Filas originales": len(df)}

    # 1) columnas sin información: valen lo mismo en todas las filas
    df = df.drop(columns=["Z_CostContact", "Z_Revenue"])

    # 2) filas repetidas: iguales en todo menos en ID -> mismo cliente, se deja una
    cols = [c for c in df.columns if c != "ID"]
    n = len(df)
    df = df.drop_duplicates(subset=cols)
    log["Filas repetidas eliminadas"] = n - len(df)

    # 3) estado civil sin sentido (Absurd, YOLO)
    n = len(df)
    df = df[~df["Marital_Status"].isin(["Absurd", "YOLO"])]
    log["Estado civil sin sentido eliminados"] = n - len(df)
    # Alone es lo mismo que Single; Together/Married -> con pareja
    df["Marital_Status"] = df["Marital_Status"].replace({"Alone": "Single"})
    df["Pareja"] = df["Marital_Status"].map(
        {"Married": "Con pareja", "Together": "Con pareja",
         "Single": "Sin pareja", "Divorced": "Sin pareja", "Widow": "Sin pareja"})

    # 4) años de nacimiento imposibles (1893, 1899, 1900)
    n = len(df)
    df = df[df["Year_Birth"] >= 1920]
    log["Años de nacimiento imposibles eliminados"] = n - len(df)

    # 5) ingreso vacío o imposible (666,666; el siguiente es 162,397)
    n = len(df)
    df = df[df["Income"].notna() & (df["Income"] < 600000)]
    log["Ingresos vacíos o imposibles eliminados"] = n - len(df)

    # 6) datos que no tienen sentido entre sí
    #    a) gasta más del 30% de su ingreso anual (ID 5376: gana $2,447 y gastó $1,730)
    #    b) más compras con descuento que compras totales (IDs 10749, 6862, 9931)
    gasto = df[[c for c in df.columns if c.startswith("Mnt")]].sum(axis=1)
    compras = df["NumWebPurchases"] + df["NumCatalogPurchases"] + df["NumStorePurchases"]
    n = len(df)
    df = df[(gasto <= 0.3 * df["Income"]) & (df["NumDealsPurchases"] <= compras)]
    log["Gasto o compras incoherentes eliminados"] = n - len(df)
    log["Filas finales"] = len(df)

    df = df.reset_index(drop=True)

    # ---------- variables calculadas ----------
    # edad al año de referencia (2014), no a hoy: los datos son de 2012-2014
    df["Edad"] = ANIO_REF - df["Year_Birth"]

    # gasto total = suma de lo gastado en los 6 tipos de producto
    mnt = ["MntWines", "MntFruits", "MntMeatProducts",
           "MntFishProducts", "MntSweetProducts", "MntGoldProds"]
    df["Gasto_Total"] = df[mnt].sum(axis=1)

    # cliente de alto valor = gasto total en el 25% superior de TODOS los clientes
    # (el corte se calcula una sola vez, sobre todos; no cambia con los filtros)
    corte = df["Gasto_Total"].quantile(0.75)
    df["Alto_Valor"] = df["Gasto_Total"] >= corte
    df["Segmento"] = df["Alto_Valor"].map({True: "Alto valor", False: "Resto"})

    # hogar según niños y adolescentes
    def hogar(f):
        if f["Kidhome"] == 0 and f["Teenhome"] == 0: return "Sin hijos"
        if f["Kidhome"] > 0 and f["Teenhome"] == 0: return "Con niños"
        if f["Kidhome"] == 0 and f["Teenhome"] > 0: return "Con adolescentes"
        return "Con niños y adolescentes"
    df["Hogar"] = df.apply(hogar, axis=1)

    # compras totales por canal
    df["Compras_Total"] = (df["NumWebPurchases"] + df["NumCatalogPurchases"]
                           + df["NumStorePurchases"])
    return df, log, corte

datos, log_limpieza, CORTE_ALTO_VALOR = cargar_datos()

# ---------- bloque 3: filtros en la barra lateral (4 tipos distintos) ----------
st.sidebar.header("Filtros")

# multiselect: educación
educacion = st.sidebar.multiselect(
    "Educación:", sorted(datos["Education"].unique()),
    default=sorted(datos["Education"].unique()))

# slider de rango: ingreso anual
# se muestra en miles de dólares ($2k ... $163k); para filtrar se multiplica por 1,000
ing_min = int(datos["Income"].min() // 1000)        # 1,730   -> 1
ing_max = int(-(-datos["Income"].max() // 1000))    # 162,397 -> 163 (redondeo hacia arriba)
ingreso = st.sidebar.slider("Ingreso anual (miles de $):", ing_min, ing_max,
                            (ing_min, ing_max), format="$%dk")

# selectbox: tipo de hogar
hogar_sel = st.sidebar.selectbox(
    "Hogar:", ["Todos", "Sin hijos", "Con niños", "Con adolescentes",
               "Con niños y adolescentes"])

# radio: pareja
pareja_sel = st.sidebar.radio("Estado civil:", ["Todos", "Con pareja", "Sin pareja"])

# ---------- bloque 4: conectar los filtros ----------
df = datos[
    (datos["Education"].isin(educacion)) &
    (datos["Income"] >= ingreso[0] * 1000) & (datos["Income"] <= ingreso[1] * 1000)
]
if hogar_sel != "Todos":
    df = df[df["Hogar"] == hogar_sel]
if pareja_sel != "Todos":
    df = df[df["Pareja"] == pareja_sel]

# sección de fuentes y uso de IA (al final de la barra lateral)
with st.sidebar.expander("Fuentes y uso de IA"):
    st.markdown(
        "**Dataset:** Rodsaldanha. (s.f.). *Marketing campaign* [Conjunto de datos]. "
        "Kaggle. https://www.kaggle.com/datasets/rodsaldanha/arketing-campaign\n\n"
        "**IA:** Anthropic. (2026). *Claude* (versión Claude Sonnet 5.5) "
        "[Modelo de lenguaje grande]. https://claude.ai")

with st.sidebar.expander("Cómo limpiamos los datos"):
    for k, v in log_limpieza.items():
        st.write(f"{k}: {v:,}")

if df.empty:
    st.warning("No hay clientes con esta selección. Ajusta los filtros de la barra lateral.")
    st.stop()

# ---------- bloque 5: métricas ----------
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Clientes", f"{len(df):,}")
c2.metric("Gasto total promedio", f"${df['Gasto_Total'].mean():,.0f}")
c3.metric("Clientes de alto valor", f"{df['Alto_Valor'].mean()*100:.1f}%")
c4.metric("Ingreso mediano", f"${df['Income'].median():,.0f}")
c5.metric("Aceptaron la última campaña", f"{df['Response'].mean()*100:.1f}%")

# explicación de la variable calculada (obligatoria en la app)
st.info(
    f"**Cliente de alto valor:** el que gastó en total (vinos, frutas, carnes, pescado, dulces y "
    f"productos exclusivos) ${CORTE_ALTO_VALOR:,.0f} o más, es decir, el 25% que más gasta "
    f"entre todos los clientes. El corte no cambia con los filtros.")

# ---------- bloque 6: pestañas ----------
tab1, tab2, tab3, tab4, tab5 = st.tabs(
    ["Perfil de alto valor", "Canal", "Campañas", "Pregunta propia", "Conclusiones"])

# ---------- textos ----------
# Streamlit lee lo que está entre dos "$" como fórmula matemática (LaTeX) y lo deforma.
# Estas funciones escapan el "$" para que se vea como texto normal.
def _sin_latex(t):
    return t.replace("$", r"\$")
def info(t):  st.info(_sin_latex(t))
def texto(t): st.markdown(_sin_latex(t))
def nota(t):  st.caption(_sin_latex(t))

# ---------- estilo común de los gráficos ----------
def estilo(fig, insight="", alto=420, ancho=55):
    """Fondo blanco, sin cuadrículas ni bordes, título a la izquierda y, debajo,
    el insight clave en gris (calculado con los datos filtrados).
    'ancho' = caracteres por línea antes de partir el título (55 en media pantalla)."""
    titulo = fig.layout.title.text or ""
    lin_t = textwrap.wrap(titulo, ancho)
    lin_i = textwrap.wrap(insight, int(ancho * 1.3)) if insight else []
    texto = "<b>" + "<br>".join(lin_t) + "</b>"
    if lin_i:
        texto += ("<br><span style='font-size:13px;color:#555555'>"
                  + "<br>".join(lin_i) + "</span>")
    margen = 40 + 24 * len(lin_t) + 19 * len(lin_i)
    fig.update_layout(plot_bgcolor="white", paper_bgcolor="white", height=alto + margen - 70,
                      font=dict(color="#333333", size=13),
                      title=dict(text=texto, x=0, xanchor="left", yref="container", y=1,
                                 yanchor="top", pad=dict(t=12), font=dict(size=17)),
                      margin=dict(t=margen, l=10, r=10, b=10))
    fig.update_xaxes(showgrid=False, zeroline=False, showline=False)
    fig.update_yaxes(showgrid=False, zeroline=False, showline=False)
    return fig

ROJO_CLARO = "#F4C7CD"   # fondo suave para el recuadro del treemap
GRIS_PUNTOS = "#9AA1A9"  # gris más oscuro para que los puntos del "Resto" se vean en la dispersión

def clientes(n):
    """'1 cliente', '15 clientes' (plural correcto)."""
    return f"{n:,} cliente" + ("" if n == 1 else "s")

def aviso_pocos(a, b):
    """Aviso cuando alguno de los dos grupos comparados es muy chico (< 30 clientes)."""
    if 0 < min(len(a), len(b)) < 30:
        nota(f"⚠️ Pocos clientes con estos filtros ({clientes(len(a))} de alto valor y "
                   f"{clientes(len(b))} en el resto): tomen las cifras con cuidado.")
COLOR_SEG = {"Alto valor": ROJO, "Resto": GRIS}
ORDEN_HOGAR = ["Sin hijos", "Con adolescentes", "Con niños", "Con niños y adolescentes"]

# ============================================================
# PESTAÑA 1 · PERFIL DEL CLIENTE DE ALTO VALOR
# ============================================================
with tab1:
    st.header("¿Cómo es el cliente de alto valor?")
    texto(
        "Esta pestaña compara a los clientes de **alto valor** (el 25% que más gasta) con el "
        "**resto**, según tres rasgos: cuánto ganan, si tienen hijos en casa y qué estudios "
        "tienen. En todos los gráficos, el **rojo** marca lo que más importa y el **gris**, "
        "el contexto. Todo cambia con los filtros de la barra lateral.")

    av = df[df["Alto_Valor"]]
    resto = df[~df["Alto_Valor"]]

    # --- texto que cambia con los filtros ---
    if len(av) and len(resto):
        info(
            f"Con los filtros actuales hay **{clientes(len(av))} de alto valor** "
            f"({len(av)/len(df)*100:.1f}% de {len(df):,}). Ganan una mediana de "
            f"**${av['Income'].median():,.0f}** frente a ${resto['Income'].median():,.0f} del resto. "
            + (f"El **{(av['Hogar']=='Sin hijos').mean()*100:.0f}%** vive sin hijos en casa "
               f"(en el resto, {(resto['Hogar']=='Sin hijos').mean()*100:.0f}%). " if hogar_sel == "Todos" else "")
            + f"En promedio gastan "
            f"**${av['MntWines'].mean():,.0f} en vinos** y ${av['MntGoldProds'].mean():,.0f} en "
            f"productos exclusivos (el resto: ${resto['MntWines'].mean():,.0f} y "
            f"${resto['MntGoldProds'].mean():,.0f}).")
    elif len(av):
        info(f"Con estos filtros, {'el único cliente es' if len(av) == 1 else f'los {len(av):,} clientes son todos'} de alto valor.")
    else:
        info("Con estos filtros no hay clientes de alto valor.")
    aviso_pocos(av, resto)

    col_a, col_b = st.columns(2)

    # --- gráfico 1: BOXPLOT del ingreso por segmento ---
    with col_a:
        med = df.groupby("Segmento")["Income"].median()
        if {"Alto valor", "Resto"} <= set(med.index):
            r = med["Alto valor"] / med["Resto"]
            if r >= 1.15:
                titulo = (f"El cliente de alto valor gana {(r - 1) * 100:.0f}% más que el resto "
                          f"(mediana ${med['Alto valor']:,.0f} frente a ${med['Resto']:,.0f})")
            elif r <= 0.87:
                titulo = (f"Con estos filtros, el alto valor gana menos que el resto "
                          f"(mediana ${med['Alto valor']:,.0f} frente a ${med['Resto']:,.0f})")
            else:
                titulo = (f"Con estos filtros, el alto valor gana casi lo mismo que el resto "
                          f"(mediana ${med['Alto valor']:,.0f} frente a ${med['Resto']:,.0f})")
        else:
            titulo = "Ingreso anual por segmento"
        fig = px.box(df, x="Segmento", y="Income", color="Segmento",
                     color_discrete_map=COLOR_SEG,
                     category_orders={"Segmento": ["Alto valor", "Resto"]},
                     labels={"Income": "Ingreso anual ($)", "Segmento": ""},
                     title=titulo, points=False)
        fig.update_layout(showlegend=False)
        fig.update_yaxes(tickprefix="$", tickformat=",.0f")
        ins = ""
        if len(av) and len(resto):
            ins = (f"La mitad central del alto valor gana entre ${av['Income'].quantile(.25):,.0f} y "
                   f"${av['Income'].quantile(.75):,.0f}; la del resto, entre "
                   f"${resto['Income'].quantile(.25):,.0f} y ${resto['Income'].quantile(.75):,.0f}.")
        st.plotly_chart(estilo(fig, ins))
        nota("La caja va del 25% al 75% de los clientes; la línea del medio es la mediana.")

    # --- gráfico 2: BARRAS de gasto en vino + exclusivos por tipo de hogar (énfasis + promedio) ---
    with col_b:
        g = (df.assign(Vino_Oro=df["MntWines"] + df["MntGoldProds"])
               .groupby("Hogar", as_index=False)["Vino_Oro"].mean())
        g["Hogar"] = pd.Categorical(g["Hogar"], ORDEN_HOGAR, ordered=True)
        g = g.sort_values("Hogar")
        promedio = (df["MntWines"] + df["MntGoldProds"]).mean()
        top = g.loc[g["Vino_Oro"].idxmax()]
        if len(g) > 1:
            low = g.loc[g["Vino_Oro"].idxmin()]
            titulo = (f"Los hogares '{top['Hogar'].lower()}' gastan en vinos y exclusivos "
                      f"{top['Vino_Oro']/low['Vino_Oro']:.1f} veces lo que gastan los '{low['Hogar'].lower()}'")
        else:
            titulo = f"Hogares '{top['Hogar'].lower()}': ${top['Vino_Oro']:,.0f} en vinos y exclusivos"
        fig = px.bar(g, x="Hogar", y="Vino_Oro", text_auto="$,.0f", title=titulo,
                     labels={"Vino_Oro": "", "Hogar": ""})
        fig.update_traces(marker_color=[ROJO if h == top["Hogar"] else GRIS for h in g["Hogar"]],
                          textposition="outside", cliponaxis=False)
        fig.add_hline(y=promedio, line_dash="dash", line_color=AZUL,
                      annotation_text=f"Promedio: ${promedio:,.0f}",
                      annotation_position="top right", annotation_font_color=AZUL)
        fig.update_yaxes(visible=False)
        if len(g) > 1:
            dif = (top["Vino_Oro"] / promedio - 1) * 100
            ins = (f"Un cliente '{top['Hogar'].lower()}' gasta ${top['Vino_Oro']:,.0f} en vinos y exclusivos, "
                   f"{abs(dif):.0f}% {'más' if dif >= 0 else 'menos'} que el promedio de ${promedio:,.0f}.")
        else:
            vo = df["MntWines"] + df["MntGoldProds"]
            ins = (f"Dentro de este hogar, el alto valor gasta ${vo[df['Alto_Valor']].mean():,.0f} "
                   f"y el resto ${vo[~df['Alto_Valor']].mean():,.0f}.") if len(av) and len(resto) else ""
        st.plotly_chart(estilo(fig, ins))
        nota("Gasto promedio por cliente en vinos + productos exclusivos (MntWines + MntGoldProds).")

    # --- gráfico 3: TREEMAP de los clientes de alto valor por pareja y educación ---
    if len(av):
        t = av.groupby(["Pareja", "Education"], as_index=False).size()
        # % de alto valor dentro de cada nivel educativo (con los datos filtrados)
        tasa = df.groupby("Education")["Alto_Valor"].agg(["sum", "count"])
        tasa["pct"] = tasa["sum"] / tasa["count"] * 100
        # nodos: raíz -> pareja -> educación (se arma a mano para controlar colores y textos)
        ids, labels, parents, values, colors = ["Alto valor"], ["Alto valor"], [""], [len(av)], [ROJO_CLARO]
        for par, sub in t.groupby("Pareja"):
            ids.append(par); labels.append(par); parents.append("Alto valor")
            values.append(int(sub["size"].sum())); colors.append(AZUL if par == "Con pareja" else VERDE)
            for _, f in sub.iterrows():
                ids.append(f"{par}/{f['Education']}"); labels.append(f["Education"])
                parents.append(par); values.append(int(f["size"]))
                colors.append(AZUL if par == "Con pareja" else VERDE)
        fig = go.Figure(go.Treemap(
            ids=ids, labels=labels, parents=parents, values=values, branchvalues="total",
            text=[clientes(v) for v in values],
            texttemplate="%{label}<br>%{text}<br>%{percentRoot:.0%}",
            hovertemplate="%{label}: %{text} (%{percentRoot:.0%} del alto valor)<extra></extra>",
            marker=dict(colors=colors, line=dict(color="white", width=2))))
        otros = tasa.drop(index="Basic", errors="ignore")
        if "Basic" in tasa.index and tasa.loc["Basic", "sum"] == 0:
            titulo = (f"Ningún cliente con educación básica llega a alto valor "
                      f"(0 de {int(tasa.loc['Basic', 'count'])})")
            # solo se dice que "casi no los distingue" si los demás niveles están cerca (≤ 10 puntos)
            if len(otros) > 1 and otros["pct"].max() - otros["pct"].min() <= 10:
                titulo += "; entre los demás, la educación casi no los distingue"
        elif "Basic" in tasa.index:
            titulo = (f"Solo {int(tasa.loc['Basic', 'sum'])} de {clientes(int(tasa.loc['Basic', 'count']))} "
                      f"con educación básica llega a alto valor")
        else:
            titulo = "Clientes de alto valor por pareja y nivel de educación"
        fig.update_layout(title=titulo)
        ins = ""
        if len(otros) > 1:
            ins = (f"En los demás niveles, entre {otros['pct'].min():.0f}% y {otros['pct'].max():.0f}% "
                   f"de los clientes es de alto valor. ")
        if pareja_sel == "Todos":
            sin_p = (av["Pareja"] == "Sin pareja").mean() * 100
            ins += f"{100 - sin_p:.0f}% del alto valor vive en pareja y {sin_p:.0f}% no."
        st.plotly_chart(estilo(fig, ins, alto=380, ancho=110))
        nota("Cada rectángulo es un grupo de clientes de alto valor; su tamaño es cuántos son. "
                   "'2n Cycle' es un nivel de maestría (segundo ciclo de Bolonia).")

# ============================================================
# PESTAÑA 2 · CANAL
# ============================================================
ING_ALTO = 70000   # desde aquí consideramos "ingreso alto" (ver explicación en la pestaña)

with tab2:
    st.header("¿Por qué canal conviene llegarle?")
    texto(
        "Esta pestaña muestra **por dónde compra** cada tipo de cliente: **web**, **tienda** o "
        "**catálogo**. Las compras con descuento (*NumDealsPurchases*) no son un canal aparte: son "
        "compras de esos tres canales hechas con descuento, por eso se muestran como porcentaje. "
        f"Consideramos **ingreso alto desde ${ING_ALTO:,}**: a partir de ese nivel el catálogo "
        "pasa a ser un canal importante y las compras con descuento casi desaparecen.")

    canales = {"NumWebPurchases": "Web", "NumStorePurchases": "Tienda",
               "NumCatalogPurchases": "Catálogo"}
    d2 = df.copy()
    d2["Tramo_Ingreso"] = pd.cut(d2["Income"], [0, 35000, 50000, ING_ALTO, float("inf")],
                                 labels=["Menos de $35k", "$35k–50k", f"$50k–{ING_ALTO//1000}k",
                                         f"Más de ${ING_ALTO//1000}k"], right=False)

    # --- texto que cambia con los filtros ---
    def reparto(x):
        tot = x[list(canales)].sum().sum()
        return {v: x[k].sum() / tot * 100 for k, v in canales.items()} if tot else None
    r_av, r_resto = reparto(d2[d2["Alto_Valor"]]), reparto(d2[~d2["Alto_Valor"]])
    if r_av:
        desc_av = d2[d2["Alto_Valor"]]["NumDealsPurchases"].sum() / max(d2[d2["Alto_Valor"]]["Compras_Total"].sum(), 1) * 100
        txt = (f"Con los filtros actuales, los clientes de alto valor hacen el **{r_av['Tienda']:.0f}%** "
               f"de sus compras en tienda, el **{r_av['Catálogo']:.0f}%** por catálogo y el "
               f"**{r_av['Web']:.0f}%** por la web; {'solo ' if desc_av < 15 else ''}el **{desc_av:.0f}%** de sus compras es con descuento.")
        if r_resto:
            desc_r = d2[~d2["Alto_Valor"]]["NumDealsPurchases"].sum() / max(d2[~d2["Alto_Valor"]]["Compras_Total"].sum(), 1) * 100
            txt += (f" El resto compra {r_resto['Catálogo']:.0f}% por catálogo y el {desc_r:.0f}% "
                    f"de sus compras es con descuento.")
        info(txt)
    aviso_pocos(d2[d2["Alto_Valor"]], d2[~d2["Alto_Valor"]])

    col_a, col_b = st.columns(2)

    # --- gráfico 4: MAPA DE CALOR tramo de ingreso x canal (% de las compras) ---
    with col_a:
        h = d2.groupby("Tramo_Ingreso", observed=True)[list(canales)].sum().rename(columns=canales)
        h = h.div(h.sum(axis=1), axis=0) * 100
        if len(h) > 1:
            titulo = (f"El catálogo pasa de {h['Catálogo'].iloc[0]:.0f}% a {h['Catálogo'].iloc[-1]:.0f}% "
                      f"de las compras a medida que sube el ingreso")
        else:
            titulo = f"Reparto de compras por canal ({h.index[0]})"
        fig = px.imshow(h.round(1), text_auto=".0f", aspect="auto",
                        color_continuous_scale=[[0, "#FFFFFF"], [1, AZUL]],
                        labels=dict(x="", y="", color="% de compras"), title=titulo)
        fig.update_traces(texttemplate="%{z:.0f}%")
        fig.update_coloraxes(showscale=False)
        n_tienda = int((h.idxmax(axis=1) == "Tienda").sum())
        ins = (f"La tienda es el canal más usado en {n_tienda} de {len(h)} tramos de ingreso. "
               f"La web pesa {h['Web'].iloc[-1]:.0f}% en el tramo más alto "
               f"y {h['Web'].iloc[0]:.0f}% en el más bajo.") if len(h) > 1 else \
              (f"En este tramo, {h.iloc[0].idxmax().lower()} concentra el "
               f"{h.iloc[0].max():.0f}% de las compras.")
        st.plotly_chart(estilo(fig, ins))
        nota("Cada fila suma 100%: es cómo reparte sus compras cada tramo de ingreso.")

    # --- filtro DENTRO de la pestaña: solo cambia el gráfico 5 y su texto ---
    with col_b:
        espacio_grafico = st.container()   # el gráfico va arriba; el filtro, debajo
        canal_sel = st.radio("Canal a analizar (solo afecta este gráfico):",
                             ["Tienda", "Web", "Catálogo"], horizontal=True, key="canal_tab2")
        col = {v: k for k, v in canales.items()}[canal_sel]
        alto = d2[d2["Income"] >= ING_ALTO][col].mean()
        bajo = d2[d2["Income"] < ING_ALTO][col].mean()
        if pd.notna(alto) and pd.notna(bajo) and bajo > 0:
            titulo = (f"Con ingreso alto se hacen {alto:.1f} compras por {canal_sel.lower()}, "
                      f"frente a {bajo:.1f} del resto")
        else:
            titulo = f"Compras por {canal_sel.lower()} según ingreso"

        # --- gráfico 5: DISPERSIÓN ingreso vs compras en el canal elegido ---
        fig = px.scatter(d2, x="Income", y=col, color="Segmento", color_discrete_map={"Alto valor": ROJO, "Resto": GRIS_PUNTOS},
                         category_orders={"Segmento": ["Resto", "Alto valor"]}, opacity=0.65,
                         labels={"Income": "Ingreso anual ($)", col: f"Compras por {canal_sel.lower()}",
                                 "Segmento": ""}, title=titulo)
        fig.add_vline(x=ING_ALTO, line_dash="dash", line_color=AZUL,
                      annotation_text=f"Ingreso alto: ${ING_ALTO//1000}k",
                      annotation_font_color=AZUL)
        fig.update_xaxes(tickprefix="$", tickformat=",.0f")
        fig.update_yaxes(range=[-0.5, max(d2[col].max(), 1) * 1.18])  # espacio arriba para la etiqueta
        fig.update_layout(legend=dict(orientation="h", y=1.02, x=1, xanchor="right", yanchor="bottom",
                                      title=None))
        m_av = d2[d2["Alto_Valor"]][col].mean()
        m_r = d2[~d2["Alto_Valor"]][col].mean()
        ins = (f"Clientes de alto valor: {m_av:.1f} compras por {canal_sel.lower()} en promedio; "
               f"resto: {m_r:.1f}.") if pd.notna(m_av) and pd.notna(m_r) else ""
        with espacio_grafico:
            st.plotly_chart(estilo(fig, ins))
        nota("Cada punto es un cliente. A la derecha de la línea azul están los de ingreso alto.")


# ============================================================
# FUNCIONES AUXILIARES
# ============================================================
def pct(serie):
    """% de una serie de 0/1 (o True/False). Si no hay clientes devuelve NaN."""
    return serie.mean() * 100 if len(serie) else float("nan")

def p(x, dec=0):
    """Texto de un porcentaje; si no se puede calcular muestra '—'."""
    return "—" if pd.isna(x) else f"{x:.{dec}f}%"

TRAMOS_ING = [0, 35000, 50000, ING_ALTO, float("inf")]
ETIQ_ING = ["Menos de $35k", "$35k–50k", f"$50k–{ING_ALTO//1000}k", f"Más de ${ING_ALTO//1000}k"]
CAMPANAS = {"AcceptedCmp1": "Campaña 1", "AcceptedCmp2": "Campaña 2", "AcceptedCmp3": "Campaña 3",
            "AcceptedCmp4": "Campaña 4", "AcceptedCmp5": "Campaña 5", "Response": "Última"}

# variable calculada nueva: ¿aceptó alguna de las campañas 1 a 5?
d3 = df.copy()
d3["Acepto_Previa"] = d3[["AcceptedCmp1", "AcceptedCmp2", "AcceptedCmp3",
                          "AcceptedCmp4", "AcceptedCmp5"]].sum(axis=1) > 0
d3["Tramo_Ingreso"] = pd.cut(d3["Income"], TRAMOS_ING, labels=ETIQ_ING, right=False)
av3, re3 = d3[d3["Alto_Valor"]], d3[~d3["Alto_Valor"]]

# ============================================================
# PESTAÑA 3 · CAMPAÑAS
# ============================================================
with tab3:
    st.header("¿Quién aceptó la última campaña?")
    texto(
        "Marketing hizo **5 campañas anteriores** y una **última campaña**. Esta pestaña muestra "
        "**qué tipo de cliente aceptó** y **cómo le fue a cada campaña** con los clientes de alto "
        "valor frente al resto. 'Aceptar' significa que el cliente respondió a la oferta de la campaña. "
        "Las campañas se muestran en el orden en que vienen numeradas en los datos.")

    # --- texto que cambia con los filtros ---
    tot_acep = int(d3["Response"].sum())
    if len(av3) and len(re3) and tot_acep > 0:
        parte = av3["Response"].sum() / tot_acep * 100
        info(
            f"Con los filtros actuales, aceptó la última campaña el **{p(pct(d3['Response']), 1)}** de "
            f"los {len(d3):,} clientes. Entre los de alto valor fue **{p(pct(av3['Response']), 1)}** "
            f"({clientes(len(av3))}) y entre el resto, **{p(pct(re3['Response']), 1)}**. "
            f"Los clientes de alto valor son el {len(av3)/len(d3)*100:.0f}% de la base, pero "
            f"el **{parte:.0f}%** de quienes aceptaron.")
    elif tot_acep == 0:
        info("Con estos filtros nadie aceptó la última campaña.")
    else:
        info(f"Con estos filtros solo hay clientes {'de alto valor' if len(av3) else 'del resto'}: aceptó la "
             f"última campaña el **{p(pct(d3['Response']), 1)}**.")
    aviso_pocos(av3, re3)

    col_a, col_b = st.columns(2)

    # --- gráfico 6: LOLLIPOP del % que aceptó la última campaña, con filtro propio de la pestaña ---
    with col_a:
        espacio_lollipop = st.container()     # el gráfico va arriba; el selector, debajo
        opciones = {"Tipo de hogar": "Hogar", "Estado civil": "Pareja",
                    "Educación": "Education", "Tramo de ingreso": "Tramo_Ingreso"}
        agrupar = st.radio("Agrupar a los clientes por (solo afecta este gráfico):",
                           list(opciones), horizontal=True, key="agrupar_tab3")
        colg = opciones[agrupar]
        g = (d3.groupby(colg, observed=True)["Response"].agg(["mean", "count"]).reset_index())
        g["mean"] *= 100
        g["Etiqueta"] = g[colg].astype(str) + " (" + g["count"].astype(str) + ")"
        g = g.sort_values("mean")                       # el más alto queda arriba
        prom = pct(d3["Response"])
        grandes = g[g["count"] >= 30]                   # el "mejor grupo" se busca solo entre grupos de 30+
        mejor = (grandes if len(grandes) else g).iloc[-1] if len(g) else None
        if mejor is not None and len(g) > 1 and prom > 0:
            titulo = (f"Entre los clientes '{str(mejor[colg]).lower()}' aceptó {mejor['mean']:.0f}% "
                      f"la última campaña: {mejor['mean']/prom:.1f} veces el promedio")
        elif mejor is not None:
            titulo = f"Con estos filtros aceptó la última campaña el {mejor['mean']:.0f}% de los clientes"
        else:
            titulo = "Aceptación de la última campaña"
        colores = [ROJO if (mejor is not None and r[colg] == mejor[colg]) else GRIS_PUNTOS
                   for _, r in g.iterrows()]
        fig = go.Figure()
        for _, r in g.iterrows():                       # la "paleta" del lollipop: un palito por grupo
            fig.add_shape(type="line", x0=0, x1=r["mean"], y0=r["Etiqueta"], y1=r["Etiqueta"],
                          line=dict(color=GRIS, width=3))
        fig.add_trace(go.Scatter(x=g["mean"], y=g["Etiqueta"], mode="markers+text",
                                 marker=dict(color=colores, size=15),
                                 text=[f"{v:.0f}%" for v in g["mean"]], textposition="middle right",
                                 textfont=dict(color="#333333"), hoverinfo="skip", showlegend=False))
        if len(g) > 1:
            fig.add_vline(x=prom, line_dash="dash", line_color=AZUL,
                          annotation_text=f"Promedio: {prom:.0f}%", annotation_font_color=AZUL,
                          annotation_position="top")
        fig.update_xaxes(visible=False, range=[0, max(g["mean"].max() * 1.25, 5)])
        fig.update_yaxes(title="")
        fig.update_layout(title=titulo)
        if len(g) > 1:
            peor = g.iloc[0]
            ins = (f"En el otro extremo, solo {peor['mean']:.0f}% de los '{str(peor[colg]).lower()}' aceptó. "
                   f"El número entre paréntesis es cuántos clientes hay en cada grupo.")
        else:
            ins = "Hay un solo grupo con estos filtros. El número entre paréntesis es cuántos clientes tiene."
        with espacio_lollipop:
            st.plotly_chart(estilo(fig, ins, alto=380))
        if (g["count"] < 30).any():
            nota("⚠️ Hay grupos con menos de 30 clientes: tomen sus porcentajes con cuidado.")

    # --- gráfico 7: LÍNEA del % de aceptación por campaña, alto valor vs resto ---
    with col_b:
        nombres = list(CAMPANAS.values())
        t_av = [pct(av3[c]) for c in CAMPANAS]
        t_re = [pct(re3[c]) for c in CAMPANAS]
        if len(av3) and len(re3):
            mayor = sum(a > r for a, r in zip(t_av, t_re))
            titulo = (f"El alto valor aceptó más que el resto en {mayor} de 6 campañas; "
                      f"en la última, {t_av[-1]:.0f}% frente a {t_re[-1]:.0f}%")
        else:
            titulo = "Aceptación por campaña"
        fig = go.Figure()
        for nom, vals, color, pos in [("Alto valor", t_av, ROJO, "top center"),
                                      ("Resto", t_re, GRIS_PUNTOS, "bottom center")]:
            if (nom == "Alto valor" and len(av3)) or (nom == "Resto" and len(re3)):
                fig.add_trace(go.Scatter(x=nombres, y=vals, mode="lines+markers+text", name=nom,
                                         line=dict(color=color, width=3), marker=dict(size=8),
                                         text=[f"{v:.0f}%" for v in vals], textposition=pos,
                                         textfont=dict(color=color), hoverinfo="skip"))
        fig.update_yaxes(visible=False, range=[-6, max([v for v in t_av + t_re if pd.notna(v)] + [5]) * 1.2])
        fig.update_layout(showlegend=True,
                          legend=dict(orientation="h", y=1.02, x=1, xanchor="right", yanchor="bottom", title=None))
        fig.update_layout(title=titulo)
        if len(av3):
            vals_av = pd.Series(t_av, index=nombres)
            ins = (f"Entre los de alto valor, la campaña con más aceptación fue la "
                   f"'{vals_av.idxmax().lower()}' ({vals_av.max():.0f}%) y la de menos, la "
                   f"'{vals_av.idxmin().lower()}' ({vals_av.min():.0f}%).")
        else:
            ins = ""
        st.plotly_chart(estilo(fig, ins, alto=380))
        nota("Cada punto es el % de clientes del grupo que aceptó esa campaña.")

    # --- variable calculada: aceptó alguna campaña anterior ---
    st.subheader("Variable calculada: ¿había aceptado alguna campaña antes?")
    texto("Creamos **Acepto_Previa**: vale *Sí* si el cliente aceptó al menos una de las campañas 1 a 5 "
          "(se suman las columnas AcceptedCmp1 a AcceptedCmp5 y se mira si el total es mayor que 0).")
    si, no = d3[d3["Acepto_Previa"]], d3[~d3["Acepto_Previa"]]
    if len(si) and len(no):
        info(f"Con los filtros actuales, **{clientes(len(si))}** ({len(si)/len(d3)*100:.0f}%) había aceptado "
             f"alguna campaña antes; de ellos, **{p(pct(si['Response']))}** aceptó la última. "
             f"Entre quienes nunca habían aceptado, solo **{p(pct(no['Response']))}**.")
        # tabla con los números a la vista: así se ve de dónde sale cada porcentaje
        tabla = pd.DataFrame({
            "Grupo": ["Ya había aceptado alguna campaña (1 a 5)", "Nunca había aceptado ninguna"],
            "Clientes": [f"{len(si):,}", f"{len(no):,}"],
            "Aceptaron la última": [f"{int(si['Response'].sum()):,}", f"{int(no['Response'].sum()):,}"],
            "% que aceptó la última": [f"{pct(si['Response']):.1f}%", f"{pct(no['Response']):.1f}%"]})
        st.table(tabla.set_index("Grupo"))
        nota("El porcentaje es 'Aceptaron la última' dividido entre 'Clientes' de cada fila.")
    else:
        info("Con estos filtros no hay clientes de los dos tipos (con y sin aceptación previa) para comparar.")

# ============================================================
# PESTAÑA 4 · PREGUNTA PROPIA
# ============================================================
PREGUNTA = "¿Importa hace cuántos días compró el cliente para decidir a quién contactar primero?"

with tab4:
    st.header("Pregunta propia del grupo")
    st.subheader(PREGUNTA)
    texto(
        "**Cómo surgió.** Al revisar las columnas del archivo vimos que *Recency* (los días que "
        "pasaron desde la última compra del cliente) no se usaba en ninguna de las otras pestañas. "
        "Marketing quiere concentrar el presupuesto y no puede llamar a todos a la vez; "
        "entonces nos preguntamos si el orden de contacto debería depender de qué tan reciente fue la última compra.")
    texto(
        "**Para qué le sirve a la gerencia.** Si los clientes que compraron hace poco responden mucho "
        "más que los que llevan meses sin comprar, Marketing puede empezar por ellos y ahorrar presupuesto. "
        "Lo que muestran las cifras de abajo es una relación entre dos datos, no prueba que la compra reciente cause la respuesta.")

    d4 = d3.copy()

    # --- texto que cambia con los filtros ---
    rec_nuevo = d4[d4["Recency"] < 20]
    rec_viejo = d4[d4["Recency"] >= 80]
    if len(rec_nuevo) and len(rec_viejo):
        info(f"Con los filtros actuales, aceptó la última campaña el **{p(pct(rec_nuevo['Response']))}** de "
             f"los clientes que compraron hace menos de 20 días ({clientes(len(rec_nuevo))}) frente a "
             f"**{p(pct(rec_viejo['Response']))}** de los que llevan 80 días o más sin comprar "
             f"({clientes(len(rec_viejo))}).")
    else:
        info("Con estos filtros no hay clientes en los dos extremos (compra muy reciente y compra antigua) para comparar.")

    col_a, col_b = st.columns(2)

    # --- gráfico 8: LÍNEA del % que aceptó según días desde la última compra (con filtro propio) ---
    with col_a:
        espacio_linea = st.container()
        ancho_t = st.radio("Tamaño de los tramos de días (solo afecta este gráfico):",
                           [20, 10], format_func=lambda v: f"Cada {v} días", horizontal=True,
                           key="tramo_tab4")
        limites = list(range(0, 100 + ancho_t, ancho_t))
        etiquetas = [f"{a}–{a + ancho_t - 1}" for a in limites[:-1]]
        d4["Tramo_Recencia"] = pd.cut(d4["Recency"], limites, labels=etiquetas, right=False)
        gr = (d4.groupby(["Tramo_Recencia", "Segmento"], observed=False)["Response"]
                .agg(["mean", "count"]).reset_index())
        gr["mean"] = gr["mean"] * 100
        gr.loc[gr["count"] < 10, "mean"] = np.nan        # tramos con menos de 10 clientes no se dibujan
        # el título usa los mismos números que se dibujan en las líneas (primer y último punto de cada grupo)
        def extremos(nom):
            s_ = gr[gr["Segmento"] == nom]["mean"].dropna()
            return (s_.iloc[0], s_.iloc[-1]) if len(s_) > 1 else None
        e_av, e_re = extremos("Alto valor"), extremos("Resto")
        partes = []
        if e_av: partes.append(f"en alto valor de {e_av[0]:.0f}% a {e_av[1]:.0f}%")
        if e_re: partes.append(f"en el resto de {e_re[0]:.0f}% a {e_re[1]:.0f}%")
        if partes and all(e[0] > e[1] + 3 for e in (e_av, e_re) if e):
            titulo = "Cuantos más días sin comprar, menos aceptan: " + " y ".join(partes)
        elif partes:
            titulo = ("Con estos filtros, la aceptación casi no cambia según los días sin comprar: "
                      + " y ".join(partes))
        else:
            titulo = "Aceptación según días desde la última compra"
        fig = go.Figure()
        for nom, color in [("Alto valor", ROJO), ("Resto", GRIS_PUNTOS)]:
            sub = gr[gr["Segmento"] == nom]
            if sub["mean"].notna().sum():
                fig.add_trace(go.Scatter(x=sub["Tramo_Recencia"], y=sub["mean"], name=nom, mode="lines+markers+text",
                                         connectgaps=False, line=dict(color=color, width=3), marker=dict(size=8),
                                         text=[f"{v:.0f}%" if pd.notna(v) else "" for v in sub["mean"]],
                                         textposition="top center" if nom == "Alto valor" else "bottom center",
                                         textfont=dict(color=color), hoverinfo="skip"))
        fig.update_xaxes(title="Días desde la última compra")
        fig.update_yaxes(visible=False, range=[-6, max(gr["mean"].max(skipna=True) if gr["mean"].notna().any() else 5, 5) * 1.2])
        fig.update_layout(title=titulo, showlegend=True,
                          legend=dict(orientation="h", y=1.02, x=1, xanchor="right", yanchor="bottom", title=None))
        ins = ("La caída se ve tanto en los clientes de alto valor como en el resto." if
               {"Alto valor", "Resto"} <= set(gr.dropna(subset=["mean"])["Segmento"]) else "")
        with espacio_linea:
            st.plotly_chart(estilo(fig, ins, alto=380))
        nota("Cada punto es el % de clientes del grupo que aceptó la última campaña. "
             "No se dibujan tramos con menos de 10 clientes.")

    # --- gráfico 9: ÁREA de captura acumulada ---
    with col_b:
        por_dia = d4.groupby("Recency")["Response"].agg(["count", "sum"]).sort_index()
        if por_dia["sum"].sum() > 0:
            cx = np.r_[0, por_dia["count"].cumsum() / por_dia["count"].sum() * 100]
            cy = np.r_[0, por_dia["sum"].cumsum() / por_dia["sum"].sum() * 100]
            ALCANCE = 40
            g40 = float(np.interp(ALCANCE, cx, cy))
            titulo = (f"Contactar solo al {ALCANCE}% que compró más recientemente alcanza al "
                      f"{g40:.0f}% de quienes aceptan")
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=cx, y=cy, mode="lines", fill="tozeroy", fillcolor=ROJO_CLARO,
                                     line=dict(color=ROJO, width=3), hoverinfo="skip", showlegend=False))
            fig.add_trace(go.Scatter(x=[0, 100], y=[0, 100], mode="lines", line=dict(color=GRIS_PUNTOS, dash="dash"),
                                     hoverinfo="skip", showlegend=False))
            fig.add_trace(go.Scatter(x=[ALCANCE], y=[g40], mode="markers", marker=dict(color=ROJO, size=12),
                                     hoverinfo="skip", showlegend=False))
            fig.add_annotation(x=ALCANCE, y=g40, text=f"{ALCANCE}% de clientes → {g40:.0f}% de los que aceptan",
                               ax=70, ay=45, showarrow=True, arrowcolor=ROJO, font=dict(color=ROJO))
            fig.add_annotation(x=84, y=60, text="Contactar al azar", showarrow=False,
                               font=dict(color=GRIS_PUNTOS), textangle=0)
            fig.update_xaxes(title="% de clientes contactados (los más recientes primero)", ticksuffix="%", range=[0, 100])
            fig.update_yaxes(title="% de quienes aceptan que se alcanza", ticksuffix="%", range=[0, 102])
            fig.update_layout(title=titulo)
            ins = (f"Si se contactara al azar, ese {ALCANCE}% de clientes traería solo el {ALCANCE}% de los que aceptan. "
                   f"La diferencia es {g40 - ALCANCE:.0f} puntos.")
            st.plotly_chart(estilo(fig, ins, alto=380))
            nota("Se ordenan los clientes de la compra más reciente a la más antigua y se suma cuántos de los que "
                 "aceptaron la última campaña se van alcanzando.")
        else:
            st.info("Con estos filtros nadie aceptó la última campaña, así que no se puede calcular esta curva.")

# ============================================================
# PESTAÑA 5 · CONCLUSIONES Y RECOMENDACIONES
# ============================================================
with tab5:
    st.header("Conclusiones y recomendaciones")
    texto("Respuesta a la pregunta principal: **¿cómo es el cliente de alto valor y por qué canal conviene llegarle?** "
          "Cada recomendación trae una cifra que se recalcula con los filtros de la barra lateral.")

    # cifras que se usan abajo (todas con los datos filtrados)
    av5, re5 = d3[d3["Alto_Valor"]], d3[~d3["Alto_Valor"]]
    canales5 = {"NumStorePurchases": "tienda", "NumCatalogPurchases": "catálogo", "NumWebPurchases": "web"}
    recomendaciones = []

    # 1) Perfil y prioridad
    if len(av5) and len(re5):
        tot_a = int(d3["Response"].sum())
        txt = (f"**Cifra:** el alto valor ganó una mediana de ${av5['Income'].median():,.0f} frente a "
               f"${re5['Income'].median():,.0f} del resto, y aceptó la última campaña un {p(pct(av5['Response']), 1)} "
               f"frente a {p(pct(re5['Response']), 1)}.")
        if tot_a > 0:
            txt += (f" Son el {len(av5)/len(d3)*100:.0f}% de los clientes pero el "
                    f"{av5['Response'].sum()/tot_a*100:.0f}% de quienes aceptaron.")
        recomendaciones.append(("Concentrar el presupuesto en los clientes de alto valor",
                                "Priorizar las ofertas a quien gasta más: responden mucho más que el resto.", txt))

    # 2) Canal
    if len(av5):
        tot_c = av5[list(canales5)].sum()
        if tot_c.sum() > 0:
            share = (tot_c / tot_c.sum() * 100).rename(index=canales5).sort_values(ascending=False)
            alto_ing = d3[d3["Income"] >= ING_ALTO]
            extra = ""
            if len(alto_ing) and alto_ing["Compras_Total"].sum() > 0:
                extra = (f" Con ingreso de ${ING_ALTO:,} o más, el catálogo es el "
                         f"{alto_ing['NumCatalogPurchases'].sum()/alto_ing['Compras_Total'].sum()*100:.0f}% de las compras.")
            if share.iloc[1] - share.iloc[2] >= 5:
                tit_c = f"Llegarles sobre todo por {share.index[0]} y {share.index[1]}"
                acc_c = f"Usar {share.index[0]} y {share.index[1]} como canales principales y la {share.index[2]} como apoyo."
            else:
                tit_c = f"Llegarles sobre todo por {share.index[0]}"
                acc_c = (f"Usar {share.index[0]} como canal principal; {share.index[1]} y {share.index[2]} "
                         f"pesan casi lo mismo, así que sirven como apoyo.")
            recomendaciones.append((
                tit_c, acc_c,
                f"**Cifra:** los clientes de alto valor hacen el {share.iloc[0]:.0f}% de sus compras en {share.index[0]}, "
                f"el {share.iloc[1]:.0f}% en {share.index[1]} y el {share.iloc[2]:.0f}% en {share.index[2]}.{extra}"))

    # 3) Recencia (pregunta propia)
    if len(rec_nuevo) and len(rec_viejo) and por_dia["sum"].sum() > 0:
        recomendaciones.append((
            "Contactar primero a quienes compraron hace poco",
            "Ordenar las listas de contacto de la compra más reciente a la más antigua.",
            f"**Cifra:** aceptó la última campaña el {p(pct(rec_nuevo['Response']))} de quienes compraron hace menos de "
            f"20 días y el {p(pct(rec_viejo['Response']))} de quienes llevan 80 días o más sin comprar. "
            f"Contactar solo al 40% más reciente alcanza al {g40:.0f}% de los que aceptan."))

    # 4) Aceptación previa
    if len(si) and len(no) and no["Response"].sum() + si["Response"].sum() > 0:
        recomendaciones.append((
            "Volver a ofrecer a quienes ya habían aceptado una campaña",
            "Armar una lista de 'clientes que responden' con quienes aceptaron alguna campaña anterior.",
            f"**Cifra:** de los {clientes(len(si))} que ya habían aceptado alguna campaña, el "
            f"{p(pct(si['Response']))} aceptó la última; entre quienes nunca habían aceptado, solo el {p(pct(no['Response']))}."))

    # 5) Hogar
    gh = d3.groupby("Hogar")["Response"].agg(["mean", "count"])
    gh = gh[gh["count"] >= 30]
    if len(gh) > 1:
        top_h, low_h = gh["mean"].idxmax(), gh["mean"].idxmin()
        recomendaciones.append((
            f"Dar prioridad a los hogares '{top_h.lower()}'",
            "Adaptar el mensaje y la oferta al tipo de hogar con mejor respuesta.",
            f"**Cifra:** aceptó la última campaña el {gh.loc[top_h, 'mean']*100:.0f}% de los hogares '{top_h.lower()}' "
            f"({clientes(int(gh.loc[top_h, 'count']))}) frente a {gh.loc[low_h, 'mean']*100:.0f}% de los '{low_h.lower()}'."))

    if recomendaciones:
        for i, (tit, accion, cifra) in enumerate(recomendaciones, 1):
            st.markdown(f"#### {i}. {_sin_latex(tit)}")
            texto(f"**Qué hacer:** {accion}")
            texto(cifra)
    else:
        info("Con estos filtros no hay suficientes clientes para calcular recomendaciones. Amplíen la selección de la barra lateral.")

    st.markdown("---")
    nota("Límites: los datos son de clientes de 2012 a 2014 y las relaciones que mostramos no prueban causas. "
         "Cuando un grupo tiene pocos clientes (menos de 30) sus porcentajes son poco confiables.")
