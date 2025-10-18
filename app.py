import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import re
import numpy as np
from datetime import datetime

# --- Configuração da Página ---
st.set_page_config(
    page_title="Dashboard de Análise de Obras Públicas",
    page_icon="🏗️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- Funções de Carregamento e Tratamento de Dados ---

# O decorator @st.cache_data garante que os dados da API sejam baixados apenas uma vez.
@st.cache_data
def carregar_dados_api():
    """
    Carrega os dados da API ObrasGov.br e retorna um DataFrame do Pandas.
    Se a API falhar, retorna um DataFrame vazio.
    """
    # Aumentando o tamanho para buscar mais dados para a análise
    url = 'https://api.obrasgov.gestao.gov.br/obrasgov/api/projeto-investimento?uf=DF&pagina=0&tamanhoDaPagina=10'
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()  # Lança um erro para códigos de status ruins (4xx ou 5xx)
        dados_json = response.json()
        
        if 'content' in dados_json and dados_json['content']:
            return pd.DataFrame(dados_json['content'])
        else:
            st.error("A API retornou um conteúdo vazio. Verifique a API ou tente mais tarde.")
            return pd.DataFrame()
            
    except requests.exceptions.RequestException as e:
        st.error(f"Erro ao acessar a API: {e}")
        return pd.DataFrame()

@st.cache_data
def tratar_dataframe(df):
    """
    Aplica todas as transformações necessárias no DataFrame bruto.
    """
    if df.empty:
        return df

    # Funções utilitárias aninhadas para manter a organização
    def extrair_nomes(lista):
        if isinstance(lista, list):
            return ', '.join(str(item.get('nome', '')) for item in lista if item)
        return ''

    def calcular_valor_total(lista):
        if isinstance(lista, list):
            return sum(item.get('valorInvestimentoPrevisto', 0) for item in lista if isinstance(item, dict) and isinstance(item.get('valorInvestimentoPrevisto', 0), (int, float)))
        return 0

    df_tratado = df.copy()
    
    # Criar colunas de valor e nomes simplificados
    df_tratado['valorTotalPrevisto'] = df_tratado['fontesDeRecurso'].apply(calcular_valor_total)
    
    for col in ['tomadores', 'executores', 'repassadores']:
        if col in df_tratado.columns:
            df_tratado[col] = df_tratado[col].apply(extrair_nomes)

    # Converter datas para o formato datetime, tratando erros
    df_tratado['dataCadastro'] = pd.to_datetime(df_tratado['dataCadastro'], errors='coerce')
    
    return df_tratado

def explode_roles(df, col, value_col):
    """
    "Explode" a coluna de agentes (tomadores, etc.) para análise individual.
    """
    rows = []
    df_filtered = df[[col, value_col]].dropna(subset=[value_col])
    
    for _, r in df_filtered.iterrows():
        # Usa regex para dividir por vírgula ou ponto e vírgula, com espaços opcionais
        roles = [p.strip() for p in re.split(r'\s*[,;]\s*', str(r[col] or '')) if p.strip()]
        if not roles:
            rows.append({col: 'Não especificado', value_col: r[value_col]})
        else:
            for role in roles:
                rows.append({col: role, value_col: r[value_col]})
    return pd.DataFrame(rows)


# --- Início da Interface do Streamlit ---

st.title("🏗️ Dashboard de Análise de Obras Públicas")
st.markdown("Este painel apresenta uma análise interativa de projetos de investimento do portal **ObrasGov.br**.")

# --- Carregamento dos dados ---
df_bruto = carregar_dados_api()
df_tratado = tratar_dataframe(df_bruto)

if df_tratado.empty:
    st.warning("Não foi possível carregar ou tratar os dados. O aplicativo não pode continuar.")
    st.stop()

# --- Sidebar de Filtros ---
st.sidebar.header("Filtros")

# Filtro por Estado (UF)
ufs_disponiveis = sorted(df_tratado['uf'].dropna().unique())
ufs_selecionadas = st.sidebar.multiselect("Selecione o Estado (UF)", ufs_disponiveis, default=ufs_disponiveis)

# Filtro por Faixa de Valor
valor_min = float(df_tratado['valorTotalPrevisto'].min())
valor_max = float(df_tratado['valorTotalPrevisto'].max())
valor_selecionado = st.sidebar.slider(
    "Filtre por Valor Total Previsto (R$)",
    min_value=valor_min,
    max_value=valor_max,
    value=(valor_min, valor_max)
)

# Filtro por Período de Cadastro
data_min_dt = df_tratado['dataCadastro'].dropna().min()
data_max_dt = df_tratado['dataCadastro'].dropna().max()

if pd.notna(data_min_dt) and pd.notna(data_max_dt):
    data_selecionada = st.sidebar.date_input(
        "Filtre por Período de Cadastro",
        value=(data_min_dt.date(), data_max_dt.date()),
        min_value=data_min_dt.date(),
        max_value=data_max_dt.date()
    )
    # Aplicando os filtros ao DataFrame
    df_filtrado = df_tratado[
        (df_tratado['uf'].isin(ufs_selecionadas)) &
        (df_tratado['valorTotalPrevisto'].between(valor_selecionado[0], valor_selecionado[1])) &
        (df_tratado['dataCadastro'].dt.date.between(data_selecionada[0], data_selecionada[1]))
    ]
else:
    st.sidebar.warning("Datas de cadastro não disponíveis para filtrar.")
    df_filtrado = df_tratado[
        (df_tratado['uf'].isin(ufs_selecionadas)) &
        (df_tratado['valorTotalPrevisto'].between(valor_selecionado[0], valor_selecionado[1]))
    ]


if df_filtrado.empty:
    st.warning("Nenhum dado encontrado para os filtros selecionados.")
    st.stop()


# --- Métricas Principais ---
st.subheader("Métricas Gerais da Seleção")

total_projetos = len(df_filtrado)
valor_total_investido = df_filtrado['valorTotalPrevisto'].sum()
media_valor_projeto = df_filtrado['valorTotalPrevisto'].mean()
estados_envolvidos = df_filtrado['uf'].nunique()

col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric("Total de Projetos", f"{total_projetos:,}")
with col2:
    st.metric("Valor Total Previsto", f"R$ {valor_total_investido:,.2f}")
with col3:
    st.metric("Média por Projeto", f"R$ {media_valor_projeto:,.2f}")
with col4:
    st.metric("Estados Envolvidos", estados_envolvidos)

st.markdown("---")

# --- Gráficos Principais ---
st.subheader("Análises Visuais")
col_graf1, col_graf2 = st.columns(2)

with col_graf1:
    # Gráfico de Proporção por Situação da Obra
    st.markdown("##### Proporção por Situação das Obras")
    situacao_contagem = df_filtrado['situacao'].value_counts().reset_index()
    situacao_contagem.columns = ['situacao', 'contagem']
    fig_situacao = px.pie(situacao_contagem, names='situacao', values='contagem', hole=.3, title="Situação das Obras")
    fig_situacao.update_layout(showlegend=True)
    st.plotly_chart(fig_situacao, use_container_width=True)

with col_graf2:
    # Gráfico de Investimento por Estado (UF)
    st.markdown("##### Top 10 Estados por Valor Total Previsto")
    uf_valor = df_filtrado.groupby('uf')['valorTotalPrevisto'].sum().nlargest(10).sort_values(ascending=True).reset_index()
    fig_uf = px.bar(uf_valor, x='valorTotalPrevisto', y='uf', orientation='h', text_auto='.2s', title="Investimento por Estado")
    fig_uf.update_layout(yaxis_title='Estado', xaxis_title='Valor Total Previsto (R$)')
    st.plotly_chart(fig_uf, use_container_width=True)


# --- Análise de Agentes ---
st.subheader("Análise dos Principais Agentes (Tomadores, Executores e Repassadores)")

tipo_agente = st.selectbox(
    "Selecione o tipo de agente para analisar:",
    ('Tomadores', 'Executores', 'Repassadores')
)

coluna_agente = tipo_agente.lower()

# Processamento e exibição do gráfico de barras para o agente selecionado
if coluna_agente in df_filtrado.columns:
    df_agente = explode_roles(df_filtrado, coluna_agente, "valorTotalPrevisto")
    top_agentes = (df_agente.groupby(coluna_agente)["valorTotalPrevisto"]
                     .sum().sort_values(ascending=False).reset_index().head(15))

    fig_agente = px.bar(
        top_agentes,
        x=coluna_agente,
        y='valorTotalPrevisto',
        title=f"Top 15 {tipo_agente} por Valor Total Previsto",
        labels={coluna_agente: tipo_agente[:-1], 'valorTotalPrevisto': 'Valor Total Previsto'},
        text_auto='.2s',
        height=500
    )
    fig_agente.update_layout(xaxis={'categoryorder':'total descending'})
    st.plotly_chart(fig_agente, use_container_width=True)

    # Análise de Correlação
    st.markdown(f"##### Análise de Correlação: Nº de Projetos vs. Valor Médio ({tipo_agente})")
    
    agrupado_agente = (df_agente.groupby(coluna_agente)["valorTotalPrevisto"]
             .agg(qtd_projetos="count", valor_medio="mean", valor_total="sum")
             .reset_index())
    agrupado_agente.rename(columns={coluna_agente: "agente"}, inplace=True)
    
    # Evita erro de correlação se houver menos de 2 pontos de dados
    if len(agrupado_agente) > 1:
        corr = agrupado_agente["qtd_projetos"].corr(agrupado_agente["valor_medio"])
        st.info(f"O coeficiente de correlação de Pearson entre a quantidade de projetos e o valor médio é de **{corr:.3f}**.")
    else:
        st.info("Não há dados suficientes para calcular a correlação.")

    fig_corr = px.scatter(
        agrupado_agente,
        x="qtd_projetos",
        y="valor_medio",
        size="valor_total",
        hover_name="agente",
        title=f"{tipo_agente}: Nº Projetos × Valor Médio<br>(Tamanho da bolha representa o Valor Total)",
        labels={"qtd_projetos": "Número de Projetos", "valor_medio": "Valor Médio por Projeto (R$)"},
        size_max=60,
        height=500
    )
    fig_corr.update_yaxes(tickformat="$.2s")
    st.plotly_chart(fig_corr, use_container_width=True)


# --- Visualização dos Dados Brutos ---
with st.expander("Clique aqui para ver os dados detalhados da sua seleção"):
    st.dataframe(
        df_filtrado[[
            'nome', 'uf', 'situacao', 'especie', 'valorTotalPrevisto', 
            'dataCadastro', 'tomadores', 'executores', 'repassadores'
        ]].style.format({
            'valorTotalPrevisto': 'R$ {:,.2f}',
            'dataCadastro': '{:%d/%m/%Y}'
        })
    )

