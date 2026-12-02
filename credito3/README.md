# Crédito 3 · Auditor F.O.C.A. (AST + SymPy) · Equipe 9 Machado98

| Arquivo | O que é |
| --- | --- |
| `auditor_foca.py` | Contador estático de primitivas: lê o FCM base e o da Missão e deriva f(n, K, I) = O + C + A |
| `auditoria_foca_log.txt` | Saída do auditor: tabela linha a linha, subtotais por bloco, polinômios e Delta_f |
| `foca_audit_resultado.json` | Coeficientes da Missão no formato do gerador de gráficos |
| `gerador_graficos_credito3.py` | Script do professor (`gerador_graficos_credito3_alunos.py`) com os dados da equipe e os rótulos `\bar`/`\times` corrigidos |
| `relatorio/` | Relatório do Crédito 3 (`main.tex`, `main.pdf`) e as Figuras 1–3 |

## Rodar

Desta pasta, com o venv da raiz (precisa de `sympy`, que está em `requirements.txt`):

```bash
../.venv/bin/python auditor_foca.py --base ../fcm/FCM_PURO_v3.py --missao ../fcm/fcm_soa.py --iteracoes 20
../.venv/bin/python gerador_graficos_credito3.py --json foca_audit_resultado.json --iteracoes 20 --prefixo relatorio/
```

O auditor grava os dois arquivos de saída no diretório atual. `--iteracoes` é o I da bancada (20, porque rodamos com `epsilon = 0`) e só serve para avaliar os coeficientes na Tabela 2. Os polinômios são sempre simbólicos em I. O gerador usa os tempos e o ajuste da bancada SoA do Crédito 2 e grava as figuras em `relatorio/`.

O relatório usa `fontspec` e `babel` com `bidi=basic`, então precisa ser compilado com **LuaLaTeX** (no Overleaf: Menu → Compiler → LuaLaTeX).

## Autoverificação

- **Homologação do Baseline:** o polinômio derivado do `FCM_PURO_v3.py` é comparado com a equação oficial do professor, `15I·nK² + (122I+30)·nK + (27I+61)·n + 54I·K + (27I+43)`. O resultado atual é **IDÊNTICO**.
- **Verificação cruzada:** a soma de (execuções × vetor local) sobre as linhas da tabela tem que dar o total obtido pela fórmula recursiva dos laços.

## Decisões onde o prompt guia era ambíguo

Todas confirmadas pela homologação: com qualquer outra escolha, o Baseline deixa de bater com a equação oficial.

- Indexação (`X[i][c]`) e acesso a atributo (`img.size`) custam 0. Só o que está dentro do índice é contado (`paleta_cores[cluster_vencedor % len(...)]` → 1O).
- `return C, U, imagem_final` não é contabilizado. Se a tupla do retorno contasse 3A, δ₀ fixo daria 46 em vez de 43.
- `if` sem `else` cujo corpo **termina** em `break` é tratado como guarda com parada: conta só a condição, mesmo que haja instruções antes do `break` (caso de `if distancias[j] == 0.0:`).
- No `if/else`, o pior caso é o ramo de maior f total. As linhas do ramo descartado aparecem na tabela marcadas com `~`.
- Uma tupla de variáveis (`X_canais = (X_R, X_G, X_B)`) é "tupla dinâmica": 3A, mais 1A da atribuição.
- A parte fixa do laço principal (g₁ = 2A e o teste final [1, 1, 4], total 8) roda uma vez e fica no bloco A0, como no template ("Setup + Entrada/Saída de I"). Assim, o Subtotal A é exatamente a parte fixa de f, e o Subtotal B, a parte ×I.

## Resultado da Missão 3 (SoA)

```
f_Missão = 15I·nK² + (122I+30)·nK + (27I+59)·n + 54I·K + (27I+49)
Delta_f  = -2n + 6      (Delta_O = 0, Delta_C = 0, Delta_A = -2n + 6)
```

A mudança fica toda no Grupo A. O laço de extração deixa de alocar uma lista de 3 elementos por pixel (−2A por pixel), e aparecem `X_G = []`, `X_B = []` e a tupla `X_canais` (+6A fixos). O Grupo B tem custo F.O.C.A. idêntico, porque `X[i][c]` e `X_canais[c][i]` são duas indexações cada.
