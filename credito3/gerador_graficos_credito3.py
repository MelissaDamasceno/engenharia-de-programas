import os
import json
import argparse
import numpy as np
import matplotlib.pyplot as plt
from matplotlib import cm

# ==============================================================================
# 1. CONFIGURAÇÃO MANUAL DA EQUIPE (PREENCHER COM OS DADOS DA SUA MISSÃO!)
# ==============================================================================
ITERACOES_PADRAO = 20  # Equipe 9: epsilon = 0 e max_iter = 20 na bancada do Crédito 2

# TODO: Substitua os zeros abaixo pelos coeficientes [c_iter, c_fixo] da sua equipe!
# Exemplo: se alpha0(I) = 122*I + 30, coloque "c_iter": 122, "c_fixo": 30
COEF_MANUAIS = {  # Equipe 9, Missão 3 (SoA): saída de auditor_foca.py
    "theta_nK2": {"c_iter": 15,  "c_fixo": 0},   # Coeficiente de n * K^2
    "alpha0_nK": {"c_iter": 122, "c_fixo": 30},  # Coeficiente de n * K
    "beta0_n":   {"c_iter": 27,  "c_fixo": 59},  # Coeficiente de n
    "gamma0_K":  {"c_iter": 54,  "c_fixo": 0},   # Coeficiente de K
    "delta0_1":  {"c_iter": 27,  "c_fixo": 49},  # Termo independente (1)
}

# TODO: Substitua pela malha de tamanhos de imagem (n) e clusters (K) da sua equipe no Crédito 2
GRADE_N_PADRAO = [35000, 61875, 74400, 98000]  # 175x200, 275x225, 310x240, 350x280
GRADE_K_PADRAO = [2, 3, 4]

# TODO: Matriz de tempos médios (segundos) medidos no Crédito 2 (linhas = n, colunas = K)
TEMPOS_CREDITO2_PADRAO = [  # fcm/resultados/soa/resultados_foca_aluno.csv
    [1.849428, 2.804221, 3.893960],
    [3.264401, 4.985262, 6.959074],
    [3.962373, 6.049619, 8.461594],
    [5.296814, 8.030018, 11.238730],
]

# TODO: Coeficientes ajustados pelo curve_fit no Crédito 2: T(n,K) = alpha*(nK) + beta*n + gamma*K + delta
COEF_EXP_CREDITO2 = {  # fcm/resultados/soa/coeficientes.csv (R^2 = 0,9991)
    "alpha_exp": 3.097761e-05,
    "beta_exp":  -8.135402e-06,
    "gamma_exp": -6.283131e-02,
    "delta_exp": 4.632772e-02,
}

# ==============================================================================
# 2. FUNÇÕES DE PROCESSAMENTO, PONTE DE PROJEÇÃO (5 -> 4 TERMOS) E PLOTAGEM
# ==============================================================================
def carregar_coeficientes_foca(caminho_json, I_val):
    if caminho_json and os.path.exists(caminho_json):
        with open(caminho_json, 'r', encoding='utf-8') as f:
            dados = json.load(f)
        cf = dados["coeficientes_f"]
        origem = f"JSON AST ({dados.get('arquivo_auditado', caminho_json)})"
    else:
        cf = COEF_MANUAIS
        origem = "Configuração Manual da Equipe (COEF_MANUAIS)"

    avaliados = {}
    for chave in ["theta_nK2", "alpha0_nK", "beta0_n", "gamma0_K", "delta0_1"]:
        c_iter = cf[chave]["c_iter"]
        c_fixo = cf[chave]["c_fixo"]
        avaliados[chave] = c_iter * I_val + c_fixo

    if sum( abs(v) for v in avaliados.values() ) == 0:
        print("[AVISO] Todos os coeficientes em COEF_MANUAIS estão zerados! Preencha-os antes de rodar.")

    return avaliados, cf, origem


def carregar_tempos_csv(caminho_csv):
    dados = np.genfromtxt(caminho_csv, delimiter=',', names=True)
    n_vals = np.unique(dados['n']).astype(int)
    K_vals = np.unique(dados['K']).astype(int)
    T_mat = np.zeros((len(n_vals), len(K_vals)), dtype=float)
    for row in dados:
        i_n = np.where(n_vals == int(row['n']))[0][0]
        j_k = np.where(K_vals == int(row['K']))[0][0]
        T_mat[i_n, j_k] = float(row['tempo_medio'])
    return n_vals, K_vals, T_mat


def processar_analise_comparativa(coefs_f, n_vals, K_vals, T_mat, I_val):
    N_grid, K_grid = np.meshgrid(n_vals, K_vals, indexing='ij')

    theta  = coefs_f["theta_nK2"]
    alpha0 = coefs_f["alpha0_nK"]
    beta0  = coefs_f["beta0_n"]
    gamma0 = coefs_f["gamma0_K"]
    delta0 = coefs_f["delta0_1"]

    f_mat = (
        theta  * (N_grid * (K_grid ** 2)) +
        alpha0 * (N_grid * K_grid) +
        beta0  * N_grid +
        gamma0 * K_grid +
        delta0
    ).astype(float)

    f_bar = float(np.mean(f_mat)) if np.mean(f_mat) != 0 else 1.0
    T_bar = float(np.mean(T_mat)) if np.mean(T_mat) != 0 else 1.0

    f_hat = f_mat / f_bar
    T_hat = T_mat / T_bar

    c1, c0 = np.polyfit(K_vals, K_vals ** 2, 1)
    alpha_proj = alpha0 + c1 * theta
    beta_proj  = beta0  + c0 * theta
    gamma_proj = gamma0
    delta_proj = delta0

    return {
        "N_grid": N_grid, "K_grid": K_grid,
        "f_mat": f_mat, "T_mat": T_mat,
        "f_bar": f_bar, "T_bar": T_bar,
        "f_hat": f_hat, "T_hat": T_hat,
        "c1": c1, "c0": c0,
        "proj": {
            "alpha_proj": alpha_proj,
            "beta_proj":  beta_proj,
            "gamma_proj": gamma_proj,
            "delta_proj": delta_proj,
        }
    }


def imprimir_relatorio_tabela3(coefs_f, cf_simb, origem, n_vals, K_vals, res, I_val):
    n_bar = float(np.mean(n_vals))
    K_bar = float(np.mean(K_vals))
    K2_bar = float(np.mean(K_vals ** 2))
    f_bar = res["f_bar"]
    T_bar = res["T_bar"]

    theta  = coefs_f["theta_nK2"]
    alpha0 = coefs_f["alpha0_nK"]
    beta0  = coefs_f["beta0_n"]
    gamma0 = coefs_f["gamma0_K"]
    delta0 = coefs_f["delta0_1"]

    print("=" * 94)
    print(f"  RELATÓRIO DE NORMALIZAÇÃO PELA MÉDIA E PONTE DE PROJEÇÃO (I = {I_val})")
    print(f"  Fonte dos Coeficientes F.O.C.A.: {origem}")
    print("=" * 94)
    print(f"  Grade de n             : {[int(v) for v in n_vals]} -> Média n_bar = {n_bar:,.1f}")
    print(f"  Grade de K             : {[int(v) for v in K_vals]} -> Média K_bar = {K_bar:,.2f} | (K^2)_bar = {K2_bar:,.2f}")
    print(f"  Custo Médio F.O.C.A.   : f_bar = {f_bar:,.2f} primitivas")
    print(f"  Tempo Médio Crédito 2  : T_bar = {T_bar:,.6f} segundos")
    print("-" * 94)
    print("  1. PARTICIPAÇÃO MÉDIA DOS 5 TERMOS REAIS NA GRADE EXPERIMENTAL:")
    p_theta = (theta * n_bar * K2_bar) / f_bar * 100
    p_alpha = (alpha0 * n_bar * K_bar) / f_bar * 100
    p_beta  = (beta0 * n_bar) / f_bar * 100
    p_gamma = (gamma0 * K_bar) / f_bar * 100
    p_delta = (delta0) / f_bar * 100
    print(f"     * theta  (n*K^2) = {theta:>8d}  | Peso Médio na Grade: {p_theta:>8.4f}%")
    print(f"     * alpha0 (n*K)   = {alpha0:>8d}  | Peso Médio na Grade: {p_alpha:>8.4f}%")
    print(f"     * beta0  (n)     = {beta0:>8d}  | Peso Médio na Grade: {p_beta:>8.4f}%")
    print(f"     * gamma0 (K)     = {gamma0:>8d}  | Peso Médio na Grade: {p_gamma:>8.4f}%")
    print(f"     * delta0 (1)     = {delta0:>8d}  | Peso Médio na Grade: {p_delta:>8.4f}%")
    print(f"     * SOMA TOTAL     = {p_theta + p_alpha + p_beta + p_gamma + p_delta:>8.4f}%")

    print("-" * 94)
    print(f"  2. TABELA 3 — PONTE DE PROJEÇÃO ANALÍTICA (5 -> 4 TERMOS: K^2 ~ {res['c1']:.2f}*K {res['c0']:+.2f}):")
    ap = res["proj"]["alpha_proj"]
    bp = res["proj"]["beta_proj"]
    gp = res["proj"]["gamma_proj"]
    dp = res["proj"]["delta_proj"]

    ae = COEF_EXP_CREDITO2["alpha_exp"]
    be = COEF_EXP_CREDITO2["beta_exp"]
    ge = COEF_EXP_CREDITO2["gamma_exp"]
    de = COEF_EXP_CREDITO2["delta_exp"]

    print(f"  {'Parâmetro (4 Termos)':<22} | {'Teórico Projetado (FOCA)':<24} | {'Norm. (c_proj / f_bar)':<22} | {'Norm. Exp. (c_exp / T_bar)'}")
    print("  " + "-" * 90)
    print(f"  {'alpha (n*K)':<22} | {ap:>24.2f} | {ap/f_bar:>22.4e} | {ae/T_bar:>22.4e}")
    print(f"  {'beta  (n) [Negativo!]':<22} | {bp:>24.2f} | {bp/f_bar:>22.4e} | {be/T_bar:>22.4e}")
    print(f"  {'gamma (K)':<22} | {gp:>24.2f} | {gp/f_bar:>22.4e} | {ge/T_bar:>22.4e}")
    print(f"  {'delta (1)':<22} | {dp:>24.2f} | {dp/f_bar:>22.4e} | {de/T_bar:>22.4e}")

    erro_medio_pct = float(np.mean(np.abs(res["f_hat"] - res["T_hat"])) * 100)
    print("-" * 94)
    print(f"  Desvio Médio Absoluto entre Superfícies Normalizadas |f_hat - T_hat|: {erro_medio_pct:.2f}%")
    print("=" * 94)


def plotar_tres_graficos(n_vals, K_vals, res, prefixo_saida=""):
    f_hat = res["f_hat"]
    T_hat = res["T_hat"]
    N_grid = res["N_grid"]
    K_grid = res["K_grid"]

    cores_K = ['#1f77b4', '#d62728', '#2ca02c', '#9467bd', '#ff7f0e']
    cores_n = ['#0072B2', '#D55E00', '#009E73', '#CC79A7']

    plt.figure(figsize=(8.5, 5.2), dpi=150)
    for j, k_val in enumerate(K_vals):
        cor = cores_K[j % len(cores_K)]
        plt.plot(n_vals, f_hat[:, j], linestyle='-', marker='o', color=cor, linewidth=2.0,
                 label=f'Teoria F.O.C.A. $\hat{{f}}(n, K={k_val})$')
        plt.plot(n_vals, T_hat[:, j], linestyle='--', marker='s', color=cor, linewidth=1.6, alpha=0.85,
                 label=f'Experimento Créd. 2 $\hat{{T}}(n, K={k_val})$')

    plt.axhline(1.0, color='gray', linestyle=':', linewidth=1.0, label='Média da Grade ($1,0$)')
    plt.title('Figura 1 — Escalonamento Linear em $n$: Teoria $\hat{f}(n,K)$ vs. Experimento $\hat{T}(n,K)$', fontsize=11, fontweight='bold')
    plt.xlabel('Número de Pixels da Imagem ($n$)', fontsize=10)
    plt.ylabel(r'Custo Normalizado pela Média ($\hat{f} = f/\bar{f}$ e $\hat{T} = T/\bar{T}$)', fontsize=10)
    plt.grid(True, linestyle=':', alpha=0.6)
    plt.legend(fontsize=8.5, ncol=2)
    plt.tight_layout()
    arq1 = f"{prefixo_saida}fig1_curvas_2D_por_K.png"
    plt.savefig(arq1)
    plt.close()

    plt.figure(figsize=(8.5, 5.2), dpi=150)
    for i, n_val in enumerate(n_vals):
        cor = cores_n[i % len(cores_n)]
        plt.plot(K_vals, f_hat[i, :], linestyle='-', marker='o', color=cor, linewidth=2.0,
                 label=f'Teoria F.O.C.A. $\hat{{f}}(n={n_val:,}, K)$')
        plt.plot(K_vals, T_hat[i, :], linestyle='--', marker='^', color=cor, linewidth=1.6, alpha=0.85,
                 label=f'Experimento Créd. 2 $\hat{{T}}(n={n_val:,}, K)$')

    plt.axhline(1.0, color='gray', linestyle=':', linewidth=1.0)
    plt.xticks(K_vals)
    plt.title('Figura 2 — Curvatura Quadrática em $K$ ($nK^2$): Teoria $\hat{f}(n,K)$ vs. Experimento $\hat{T}(n,K)$', fontsize=11, fontweight='bold')
    plt.xlabel('Número de Clusters ($K$)', fontsize=10)
    plt.ylabel(r'Custo Normalizado pela Média ($\hat{f} = f/\bar{f}$ e $\hat{T} = T/\bar{T}$)', fontsize=10)
    plt.grid(True, linestyle=':', alpha=0.6)
    plt.legend(fontsize=8.0, ncol=2)
    plt.tight_layout()
    arq2 = f"{prefixo_saida}fig2_curvas_2D_por_n.png"
    plt.savefig(arq2)
    plt.close()

    fig = plt.figure(figsize=(12, 5.2), dpi=150)
    ax1 = fig.add_subplot(1, 2, 1, projection='3d')
    ax1.plot_surface(N_grid / 1000.0, K_grid, f_hat, cmap=cm.Blues, alpha=0.65, edgecolor='navy', linewidth=0.5)
    ax1.scatter(N_grid / 1000.0, K_grid, T_hat, color='crimson', s=45, depthshade=False, label='Pontos Empíricos $\hat{T}(n,K)$')
    ax1.plot_wireframe(N_grid / 1000.0, K_grid, T_hat, color='crimson', linestyle='--', linewidth=1.2)
    ax1.set_title('Superfície Analítica $\hat{f}(n,K)$ vs. Empírica $\hat{T}(n,K)$', fontsize=10, fontweight='bold')
    ax1.set_xlabel(r'$n$ ($\times 10^3$ pixels)', fontsize=9)
    ax1.set_ylabel('Clusters ($K$)', fontsize=9)
    ax1.set_zlabel('Custo Normalizado', fontsize=9)
    ax1.set_yticks(K_vals)

    ax2 = fig.add_subplot(1, 2, 2)
    residuos_pct = (f_hat - T_hat) * 100.0
    im = ax2.imshow(residuos_pct, cmap='RdBu_r', aspect='auto', origin='lower',
                    vmin=-max(5.0, np.max(np.abs(residuos_pct))),
                    vmax=max(5.0, np.max(np.abs(residuos_pct))))
    ax2.set_xticks(range(len(K_vals)))
    ax2.set_xticklabels([f"K={k}" for k in K_vals])
    ax2.set_yticks(range(len(n_vals)))
    ax2.set_yticklabels([f"n={n_v:,}" for n_v in n_vals])
    for i in range(len(n_vals)):
        for j in range(len(K_vals)):
            ax2.text(j, i, f"{residuos_pct[i, j]:+.2f}%", ha='center', va='center', color='black', fontsize=8.5, fontweight='bold')
    ax2.set_title(r'Mapa de Resíduos Relativos $(\hat{f} - \hat{T}) \times 100\%$', fontsize=10, fontweight='bold')
    ax2.set_xlabel('Número de Clusters ($K$)', fontsize=9)
    ax2.set_ylabel('Tamanho da Imagem ($n$)', fontsize=9)
    fig.colorbar(im, ax=ax2, label='Desvio Percentual (%)')

    plt.tight_layout()
    arq3 = f"{prefixo_saida}fig3_superficie_3D_foca.png"
    plt.savefig(arq3)
    plt.close()

    print(f"[GRÁFICOS GERADOS COM SUCESSO]:\n  1) {arq1}\n  2) {arq2}\n  3) {arq3}")
    return [arq1, arq2, arq3]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Gerador de Gráficos — Crédito 3 (F.O.C.A.)")
    parser.add_argument("--json", default=None, help="Arquivo JSON opcional")
    parser.add_argument("--csv", default=None, help="Arquivo CSV opcional com colunas (n, K, tempo_medio)")
    parser.add_argument("--iteracoes", type=int, default=ITERACOES_PADRAO, help="Número de iterações I executadas no FCM")
    parser.add_argument("--prefixo", default="", help="Prefixo opcional para os nomes das figuras PNG")
    args = parser.parse_args()

    coefs_f, cf_simb, origem = carregar_coeficientes_foca(args.json, args.iteracoes)

    if args.csv and os.path.exists(args.csv):
        n_vals, K_vals, T_mat = carregar_tempos_csv(args.csv)
    else:
        n_vals = np.array(GRADE_N_PADRAO, dtype=int)
        K_vals = np.array(GRADE_K_PADRAO, dtype=int)
        T_mat  = np.array(TEMPOS_CREDITO2_PADRAO, dtype=float)

    res = processar_analise_comparativa(coefs_f, n_vals, K_vals, T_mat, args.iteracoes)
    imprimir_relatorio_tabela3(coefs_f, cf_simb, origem, n_vals, K_vals, res, args.iteracoes)
    plotar_tres_graficos(n_vals, K_vals, res, args.prefixo)