"""
Auditor F.O.C.A. estático (Crédito 3) via AST + SymPy.

Lê o FCM base e o FCM da Missão, percorre a árvore sintática da função
principal e deriva simbolicamente f(n, K, I) = O + C + A pelas regras do
Crédito 1. Salva no diretório atual:

    auditoria_foca_log.txt      (tabela linha a linha, subtotais, polinômios, Delta_f)
    foca_audit_resultado.json   (compatível com gerador_graficos_credito3_alunos.py)

Uso:
    python auditor_foca.py --base FCM_PURO_v3.py --missao fcm_missao.py [--iteracoes 20]
"""
import argparse
import ast
import json
import sys

import sympy as sp

n, K, I = sp.symbols("n K I", integer=True, positive=True)
ZERO = sp.Integer(0)

# Nomes de variáveis associados a cada símbolo quando aparecem como limite de laço
SIMBOLOS = {
    "N": n, "n": n, "num_pixels": n, "pixels_2d": n, "X": n,
    "X_R": n, "X_G": n, "X_B": n,  # Missão 3 (SoA): cada canal tem n elementos
    "K": K, "k": K, "num_clusters": K, "K_clusters": K,
    "max_iter": I, "I": I, "iteracoes_max": I,
}

# Chamadas de I/O e metadados de bancada: custo zero, sem descer nos argumentos
CHAMADAS_IGNORADAS = {"print", "len", "list", "range", "new", "getdata", "open", "convert"}

# Equação oficial do Baseline fornecida pelo professor (homologação do auditor)
F_BASELINE_OFICIAL = (15 * I * n * K**2 + (122 * I + 30) * n * K + (27 * I + 61) * n
                      + 54 * I * K + (27 * I + 43))

MONOMIOS = [  # (chave JSON, rótulo, expoente de n, expoente de K)
    ("theta_nK2", "theta  (n*K^2)", 1, 2),
    ("alpha0_nK", "alpha0 (n*K)  ", 1, 1),
    ("beta0_n",   "beta0  (n)    ", 1, 0),
    ("gamma0_K",  "gamma0 (K)    ", 0, 1),
    ("delta0_1",  "delta0 (1)    ", 0, 0),
]


# ------------------------------------------------------------------------------
# Vetor [O, C, A]
# ------------------------------------------------------------------------------
class Vec:
    __slots__ = ("o", "c", "a")

    def __init__(self, o=0, c=0, a=0):
        self.o, self.c, self.a = sp.sympify(o), sp.sympify(c), sp.sympify(a)

    def __add__(self, b):
        return Vec(self.o + b.o, self.c + b.c, self.a + b.a)

    def __mul__(self, k):
        return Vec(self.o * k, self.c * k, self.a * k)

    __rmul__ = __mul__

    def expand(self):
        return Vec(sp.expand(self.o), sp.expand(self.c), sp.expand(self.a))

    @property
    def f(self):
        return sp.expand(self.o + self.c + self.a)

    def __str__(self):
        e = self.expand()
        return f"[{e.o}, {e.c}, {e.a}]"


O1, C1, A1 = Vec(1, 0, 0), Vec(0, 1, 0), Vec(0, 0, 1)


def custo_laco(L, corpo):
    """g_1 = [0,0,2] uma vez; g_r = [1,1,4] executado (L+1) vezes; corpo L vezes."""
    return Vec((L + 1) + L * corpo.o, (L + 1) + L * corpo.c, 2 + 4 * (L + 1) + L * corpo.a)


def controle_laco(L):
    return Vec(L + 1, L + 1, 2 + 4 * (L + 1))


def eh_constante(no):
    """Literal puramente constante (número, -número, lista/tupla de constantes)."""
    if isinstance(no, ast.Constant):
        return True
    if isinstance(no, ast.UnaryOp) and isinstance(no.op, (ast.USub, ast.UAdd)):
        return isinstance(no.operand, ast.Constant)
    if isinstance(no, (ast.List, ast.Tuple)):
        return all(eh_constante(e) for e in no.elts)
    return False


def nome_chamada(func):
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def poly_nK(expr):
    """Coeficientes (em I) de cada monômio n^a K^b."""
    p = sp.Poly(sp.expand(expr), n, K)
    return {m: sp.expand(c) for m, c in zip(p.monoms(), p.coeffs())}


# ------------------------------------------------------------------------------
# Auditor
# ------------------------------------------------------------------------------
class Auditor:
    def __init__(self, caminho, nome_funcao, simbolos_extra):
        self.caminho = caminho
        with open(caminho, "r", encoding="utf-8") as fh:
            self.fonte = fh.read()
        self.linhas_fonte = self.fonte.splitlines()
        self.simbolos = dict(SIMBOLOS)
        self.simbolos.update(simbolos_extra)
        self.consts = {}   # variáveis com valor inteiro/simbólico conhecido (canais = 3, ...)
        self.linhas = []   # registros da tabela de auditoria
        self.avisos = []
        self.blocos = []   # (grupo, rótulo, Vec total)
        self.funcao = self._achar_funcao(nome_funcao)

    # ---------------- utilidades ----------------
    def _achar_funcao(self, nome):
        arvore = ast.parse(self.fonte)
        funcoes = [no for no in ast.walk(arvore) if isinstance(no, ast.FunctionDef)]
        for fn in funcoes:
            if fn.name == nome:
                return fn
        raise SystemExit(f"[ERRO] Função '{nome}' não encontrada em {self.caminho}. "
                         f"Funções disponíveis: {[f.name for f in funcoes]}")

    def aviso(self, no, msg):
        self.avisos.append(f"linha {getattr(no, 'lineno', '?')}: {msg}")

    def codigo(self, no):
        txt = self.linhas_fonte[no.lineno - 1].strip()
        return txt if len(txt) <= 70 else txt[:67] + "..."

    def valor(self, no):
        """Resolve uma expressão de limite para inteiro ou expressão em n, K, I."""
        if isinstance(no, ast.Constant) and isinstance(no.value, int):
            return sp.Integer(no.value)
        if isinstance(no, ast.Name):
            if no.id in self.simbolos:
                return self.simbolos[no.id]
            if no.id in self.consts:
                return self.consts[no.id]
            raise ValueError(f"não sei o tamanho de '{no.id}' (use --simbolo {no.id}=n|K|I)")
        if isinstance(no, ast.Call) and nome_chamada(no.func) == "len" and no.args:
            return self.valor(no.args[0])
        if isinstance(no, ast.BinOp):
            a, b = self.valor(no.left), self.valor(no.right)
            ops = {ast.Add: a + b, ast.Sub: a - b, ast.Mult: a * b}
            if type(no.op) in ops:
                return ops[type(no.op)]
            if isinstance(no.op, ast.FloorDiv):
                return sp.floor(a / b)
        raise ValueError(f"expressão de limite não suportada: {ast.unparse(no)}")

    def limite(self, it):
        if isinstance(it, ast.Call) and nome_chamada(it.func) == "range":
            args = it.args
            if len(args) == 1:
                return self.valor(args[0])
            if len(args) == 2:
                return self.valor(args[1]) - self.valor(args[0])
            raise ValueError("range com passo não suportado")
        return self.valor(it)

    def maior(self, a, b, no):
        """Pior caso entre dois ramos: o de maior custo total f."""
        d = sp.expand(a.f - b.f)
        if d.is_number:
            return (a, 0) if d >= 0 else (b, 1)
        coefs = sp.Poly(d, n, K, I).coeffs()
        if all(c >= 0 for c in coefs):
            return a, 0
        if all(c <= 0 for c in coefs):
            return b, 1
        self.aviso(no, f"ramos incomparáveis simbolicamente ({d}); decidido em n=1e5, K=4, I=20")
        return (a, 0) if d.subs({n: 10**5, K: 4, I: 20}) >= 0 else (b, 1)

    # ---------------- custo de expressões ----------------
    def expr(self, no):
        if no is None or isinstance(no, (ast.Constant, ast.Name, ast.JoinedStr)):
            return Vec()

        if isinstance(no, ast.UnaryOp):
            if isinstance(no.operand, ast.Constant):   # -1.0: literal negativo
                return Vec()
            return O1 + self.expr(no.operand)

        if isinstance(no, ast.BinOp):
            if isinstance(no.op, ast.Mult):            # replicação [0.0] * L
                for lst, rep in ((no.left, no.right), (no.right, no.left)):
                    if isinstance(lst, ast.List):
                        return O1 + self.expr(rep)
            return O1 + self.expr(no.left) + self.expr(no.right)

        if isinstance(no, ast.Compare):
            v = C1 * len(no.ops) + self.expr(no.left)
            for c in no.comparators:
                v = v + self.expr(c)
            return v

        if isinstance(no, ast.BoolOp):
            v = C1 * (len(no.values) - 1)
            for e in no.values:
                v = v + self.expr(e)
            return v

        if isinstance(no, ast.IfExp):
            escolhido, _ = self.maior(self.expr(no.body), self.expr(no.orelse), no)
            return self.expr(no.test) + escolhido

        if isinstance(no, ast.Subscript):
            return self.expr(no.value) + self.expr(no.slice)

        if isinstance(no, ast.Attribute):
            return self.expr(no.value)

        if isinstance(no, ast.List):
            if not no.elts or eh_constante(no):
                return Vec()
            v = A1 * (len(no.elts) + 1)
            for e in no.elts:
                v = v + self.expr(e)
            return v

        if isinstance(no, ast.Tuple):
            if not no.elts or eh_constante(no):
                return Vec()
            v = A1 * len(no.elts)
            for e in no.elts:
                v = v + self.expr(e)
            return v

        if isinstance(no, ast.Call):
            return self.chamada(no)

        self.aviso(no, f"expressão {type(no).__name__} sem regra; somando custo dos filhos")
        v = Vec()
        for filho in ast.iter_child_nodes(no):
            if isinstance(filho, ast.expr):
                v = v + self.expr(filho)
        return v

    def chamada(self, no):
        nome = nome_chamada(no.func)
        args = Vec()
        for a in no.args:
            args = args + self.expr(a)

        if nome == "append":
            return A1 + args
        if nome == "putdata":
            return A1
        if nome == "random":
            return O1 + A1
        if nome in ("float", "int"):
            return O1 + args
        if nome == "abs":
            return O1 + C1 + args
        if nome in CHAMADAS_IGNORADAS:
            return Vec()
        self.aviso(no, f"chamada '{ast.unparse(no.func)}' sem regra; contando só os argumentos")
        return args

    # ---------------- instruções ----------------
    def registrar(self, no, grupo, escopo, local, nota=""):
        mult = sp.Integer(1)
        for L in escopo:
            mult *= L
        self.linhas.append({
            "linha": no.lineno, "grupo": grupo, "escopo": list(escopo), "mult": mult,
            "local": local, "codigo": self.codigo(no), "nota": nota, "conta": True,
        })

    def descartar(self, inicio, nota):
        for r in self.linhas[inicio:]:
            if r["conta"]:
                r["conta"] = False
                r["nota"] = (nota + " " + r["nota"]).strip()

    def bloco(self, stmts, grupo, escopo):
        total = Vec()
        for s in stmts:
            total = total + self.instr(s, grupo, escopo)
        return total

    def custo_alvo(self, alvo):
        if isinstance(alvo, ast.Subscript):
            return self.expr(alvo.value) + self.expr(alvo.slice)
        if isinstance(alvo, ast.Attribute):
            return self.expr(alvo.value)
        return Vec()

    def atualizar_consts(self, alvo, valor):
        if not isinstance(alvo, ast.Name):
            return
        try:
            self.consts[alvo.id] = self.valor(valor)
        except ValueError:
            self.consts.pop(alvo.id, None)

    def instr(self, s, grupo, escopo):
        # Docstring
        if isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant):
            return Vec()

        if isinstance(s, ast.Assign):
            if len(s.targets) == 1 and isinstance(s.targets[0], (ast.Tuple, ast.List)):
                elts = s.targets[0].elts
                v = A1 * len(elts) + self.expr(s.value)
                for e in elts:
                    v = v + self.custo_alvo(e)
                nota = f"desempacotamento ({len(elts)}A)"
            else:
                v = self.expr(s.value)
                for t in s.targets:
                    v = v + A1 + self.custo_alvo(t)
                    self.atualizar_consts(t, s.value)
                nota = ""
            self.registrar(s, grupo, escopo, v, nota)
            return v

        if isinstance(s, ast.AnnAssign):
            v = (A1 + self.expr(s.value) + self.custo_alvo(s.target)) if s.value else Vec()
            if s.value is not None:
                self.atualizar_consts(s.target, s.value)
            self.registrar(s, grupo, escopo, v)
            return v

        if isinstance(s, ast.AugAssign):
            v = O1 + A1 + self.expr(s.value) + self.custo_alvo(s.target)
            if isinstance(s.target, ast.Name):
                self.consts.pop(s.target.id, None)
            self.registrar(s, grupo, escopo, v)
            return v

        if isinstance(s, ast.Expr):
            v = self.expr(s.value)
            self.registrar(s, grupo, escopo, v)
            return v

        if isinstance(s, ast.For):
            try:
                L = self.limite(s.iter)
            except ValueError as e:
                raise SystemExit(f"[ERRO] {self.caminho}, linha {s.lineno}: {e}")
            if isinstance(s.target, ast.Name):
                self.consts.pop(s.target.id, None)
            if s.orelse:
                self.aviso(s, "for/else: o bloco else foi ignorado")
            self.registrar(s, grupo, escopo, controle_laco(L), f"laço L={L}")
            corpo = self.bloco(s.body, grupo, escopo + [L])
            return custo_laco(L, corpo)

        if isinstance(s, ast.If):
            cond = self.expr(s.test)
            corpo_termina_em_parada = s.body and isinstance(s.body[-1], (ast.Break, ast.Return))
            if not s.orelse and corpo_termina_em_parada:
                self.registrar(s, grupo, escopo, cond, "guarda com parada: só a condição")
                inicio = len(self.linhas)
                self.bloco(s.body, grupo, escopo)
                self.descartar(inicio, "(poda não disparada)")
                return cond

            self.registrar(s, grupo, escopo, cond, "if: cond + max(ramos)")
            ini_corpo = len(self.linhas)
            v_corpo = self.bloco(s.body, grupo, escopo)
            ini_else = len(self.linhas)
            v_else = self.bloco(s.orelse, grupo, escopo)
            fim = len(self.linhas)
            escolhido, idx = self.maior(v_corpo, v_else, s)
            perdedor = self.linhas[ini_else:fim] if idx == 0 else self.linhas[ini_corpo:ini_else]
            for r in perdedor:
                r["conta"] = False
                r["nota"] = ("(ramo descartado) " + r["nota"]).strip()
            return cond + escolhido

        if isinstance(s, (ast.Break, ast.Continue, ast.Pass)):
            self.registrar(s, grupo, escopo, Vec())
            return Vec()

        if isinstance(s, ast.Return):
            self.registrar(s, grupo, escopo, Vec(), "retorno: não contabilizado")
            return Vec()

        if isinstance(s, ast.While):
            raise SystemExit(f"[ERRO] {self.caminho}, linha {s.lineno}: laço while não suportado "
                             "(o número de repetições não é estático)")

        self.aviso(s, f"instrução {type(s).__name__} não suportada; custo zero")
        return Vec()

    # ---------------- função principal ----------------
    def auditar(self):
        total_A, total_B = Vec(), Vec()
        simples_A, simples_B = Vec(), Vec()
        idx_A = 0
        for s in self.funcao.body:
            eh_iterativo = False
            if isinstance(s, ast.For):
                try:
                    eh_iterativo = self.limite(s.iter).has(I)
                except ValueError:
                    pass

            if not eh_iterativo:
                v = self.instr(s, "A", [])
                total_A = total_A + v
                if isinstance(s, ast.For):
                    idx_A += 1
                    self.blocos.append(("A", f"A{idx_A}. L{s.lineno}: {self.codigo(s)}", v))
                else:
                    simples_A = simples_A + v
                continue

            # Laço principal: g_1 e o teste final de saída rodam 1 vez (Grupo A, bloco A0);
            # o controle por repetição e o corpo rodam I vezes (Grupo B).
            L = self.limite(s.iter)
            self.registrar(s, "B", [], controle_laco(L), f"laço principal L={L}")
            fixo, por_iter = Vec(1, 1, 6), Vec(1, 1, 4)
            corpo = Vec()
            blocos_B = []
            idx_B = 0
            for t in s.body:
                v = self.instr(t, "B", [L])
                corpo = corpo + v
                if isinstance(t, ast.For):
                    idx_B += 1
                    blocos_B.append(("B", f"B{idx_B}. L{t.lineno}: {self.codigo(t)}", v * L))
                else:
                    simples_B = simples_B + v
            total_A = total_A + fixo
            simples_A = simples_A + fixo
            total_B = total_B + (por_iter + corpo) * L
            self.blocos.append(("B", "B0. passo e controle de iteracao + instruções simples (×I)",
                                (por_iter + simples_B) * L))
            self.blocos.extend(blocos_B)

        self.blocos.insert(0, ("A", "A0. instruções simples + entrada/saída do laço de I", simples_A))
        self.total_A = total_A.expand()
        self.total_B = total_B.expand()
        self.total = (total_A + total_B).expand()

        # Verificação cruzada: Σ execuções × vetor local == total
        soma = Vec()
        for r in self.linhas:
            if r["conta"]:
                soma = soma + r["local"] * r["mult"]
        soma = soma.expand()
        self.verificacao_ok = all(sp.expand(x - y) == 0 for x, y in
                                  ((soma.o, self.total.o), (soma.c, self.total.c),
                                   (soma.a, self.total.a)))
        return self


# ------------------------------------------------------------------------------
# Relatório
# ------------------------------------------------------------------------------
class Saida:
    def __init__(self):
        self.buf = []

    def __call__(self, txt=""):
        print(txt)
        self.buf.append(txt)


def fmt_poly(expr):
    """Polinômio coletado por monômio em n, K com coeficientes em I."""
    termos = []
    for m, c in sorted(poly_nK(expr).items(), key=lambda t: (-t[0][0], -t[0][1])):
        mono = "*".join(x for x in [
            "n" if m[0] == 1 else (f"n**{m[0]}" if m[0] else ""),
            "K" if m[1] == 1 else (f"K**{m[1]}" if m[1] else ""),
        ] if x)
        if not mono:
            termos.append(str(c))
        elif c == 1:
            termos.append(mono)
        else:
            termos.append(f"({c})*{mono}" if c.is_Add else f"{c}*{mono}")
    return " + ".join(termos) if termos else "0"


def imprimir_auditoria(out, aud, titulo):
    L = 118
    out("=" * L)
    out(f"  AUDITORIA F.O.C.A. — {titulo}: {aud.caminho} (função {aud.funcao.name})")
    out("=" * L)
    out(f"  {'Linha':>5} | {'G':1} | {'Escopo de Laços Ativo':<21} | {'Vetor Local [O, C, A]':<30} | Código Python")
    out("  " + "-" * (L - 2))
    for r in aud.linhas:
        escopo = " > ".join(str(x) for x in r["escopo"]) or "1"
        nota = f"   # {r['nota']}" if r["nota"] else ""
        marca = " " if r["conta"] else "~"
        out(f"  {r['linha']:>5} |{marca}{r['grupo']:1} | {escopo:<21} | {str(r['local']):<30} | "
            f"{r['codigo']}{nota}")
    out("  (~ = linha listada mas fora do pior caso: poda não disparada ou ramo descartado)")
    out("-" * L)
    out("  SUBTOTAIS POR BLOCO (vetores já multiplicados pelas repetições do bloco)")
    for grupo, rotulo, v in aud.blocos:
        e = v.expand()
        out(f"  [{grupo}] {rotulo}")
        out(f"        O = {fmt_poly(e.o)}")
        out(f"        C = {fmt_poly(e.c)}")
        out(f"        A = {fmt_poly(e.a)}")
        out(f"        f = {fmt_poly(e.f)}")
    out("-" * L)
    for nome, v in (("Subtotal GRUPO A (×1)", aud.total_A), ("Subtotal GRUPO B (×I)", aud.total_B)):
        out(f"  {nome}:")
        out(f"        O = {fmt_poly(v.o)}")
        out(f"        C = {fmt_poly(v.c)}")
        out(f"        A = {fmt_poly(v.a)}")
        out(f"        f = {fmt_poly(v.f)}")
    out("  (a parte fixa do laço principal, g_1 = [0, 0, 2] e o teste final de saída [1, 1, 4], "
        "executa 1 vez e está no bloco A0)")
    out("-" * L)
    t = aud.total
    out("  POLINÔMIOS TOTAIS (Grupo A + Grupo B):")
    out(f"    O(n,K,I) = {fmt_poly(t.o)}")
    out(f"    C(n,K,I) = {fmt_poly(t.c)}")
    out(f"    A(n,K,I) = {fmt_poly(t.a)}")
    out(f"    f(n,K,I) = {fmt_poly(t.f)}")
    out(f"  Verificação cruzada Σ(execuções × vetor local) == total: "
        f"{'OK' if aud.verificacao_ok else 'FALHOU'}")
    if aud.avisos:
        out("  AVISOS:")
        for a in aud.avisos:
            out(f"    - {a}")
    out()


def coeficientes(expr, origem):
    pol = poly_nK(expr)
    extras = [m for m in pol if m not in {(a, b) for _, _, a, b in MONOMIOS}]
    if extras:
        raise SystemExit(f"[ERRO] {origem}: monômios fora do modelo de 5 termos: {extras}")
    res = {}
    for chave, _, a, b in MONOMIOS:
        c = pol.get((a, b), ZERO)
        if sp.degree(c, I) > 1:
            raise SystemExit(f"[ERRO] {origem}: coeficiente de {chave} não é linear em I: {c}")
        res[chave] = {"c_iter": int(c.coeff(I, 1)), "c_fixo": int(c.subs(I, 0))}
    return res


def imprimir_delta(out, base, missao, I_val):
    L = 118
    out("=" * L)
    out("  CONFRONTO ALGÉBRICO  Delta_f = f_Missao(n,K,I) - f_Baseline(n,K,I)")
    out("=" * L)
    d = (missao.total + base.total * -1).expand()
    out(f"  Delta_O = {fmt_poly(d.o)}")
    out(f"  Delta_C = {fmt_poly(d.c)}")
    out(f"  Delta_A = {fmt_poly(d.a)}")
    out(f"  Delta_f = {fmt_poly(d.f)}")
    out("-" * L)
    out(f"  {'Monômio':<16} | {'Baseline':<14} | {'Missão':<14} | {'Delta_O':<10} | {'Delta_C':<10} | "
        f"{'Delta_A':<10} | {'Delta_f':<10}")
    out("  " + "-" * (L - 2))
    pb, pm = poly_nK(base.total.f), poly_nK(missao.total.f)
    po, pc, pa = poly_nK(d.o), poly_nK(d.c), poly_nK(d.a)
    alterados = []
    for chave, rot, a, b in MONOMIOS:
        m = (a, b)
        vals = [pb.get(m, ZERO), pm.get(m, ZERO), po.get(m, ZERO), pc.get(m, ZERO), pa.get(m, ZERO)]
        df = sp.expand(vals[1] - vals[0])
        marca = "  <== alterado" if df != 0 else ""
        if df != 0:
            alterados.append(rot.strip())
        out(f"  {rot:<16} | {str(vals[0]):<14} | {str(vals[1]):<14} | {str(vals[2]):<10} | "
            f"{str(vals[3]):<10} | {str(vals[4]):<10} | {str(df):<10}{marca}")
    out("-" * L)
    out(f"  Monômios alterados pela Missão: {', '.join(alterados) if alterados else 'nenhum'}")

    if I_val is not None:
        out("-" * L)
        out(f"  COEFICIENTES AVALIADOS EM I = {I_val}  (Tabela 2 do relatório)")
        out(f"  {'Modelo':<24} | " + " | ".join(f"{r.split()[0]:>12}" for _, r, _, _ in MONOMIOS))
        for nome, p in (("Baseline", pb), ("FCM + Missão", pm)):
            out(f"  {nome:<24} | " + " | ".join(
                f"{int(p.get((a, b), ZERO).subs(I, I_val)):>12}" for _, _, a, b in MONOMIOS))
        out(f"  {'Diferença (Missão-Base)':<24} | " + " | ".join(
            f"{int((pm.get((a, b), ZERO) - pb.get((a, b), ZERO)).subs(I, I_val)):>+12}"
            for _, _, a, b in MONOMIOS))
    out("=" * L)
    return d


def main():
    ap = argparse.ArgumentParser(description="Auditor F.O.C.A. estático (AST + SymPy) — Crédito 3")
    ap.add_argument("--base", default="FCM_PURO_v3.py", help="FCM de referência (Baseline)")
    ap.add_argument("--missao", default="fcm_missao.py", help="FCM modificado pela equipe")
    ap.add_argument("--funcao", default="fcm_processar_imagem", help="Função a auditar")
    ap.add_argument("--iteracoes", type=int, default=20,
                    help="I usado na bancada, para avaliar os coeficientes (padrão: 20)")
    ap.add_argument("--simbolo", action="append", default=[], metavar="NOME=n|K|I",
                    help="Associa uma variável extra a um símbolo (pode repetir)")
    args = ap.parse_args()

    extras = {}
    for item in args.simbolo:
        nome, _, sim = item.partition("=")
        if sim not in ("n", "K", "I"):
            raise SystemExit(f"[ERRO] --simbolo '{item}': use NOME=n, NOME=K ou NOME=I")
        extras[nome] = {"n": n, "K": K, "I": I}[sim]

    for caminho in (args.base, args.missao):
        try:
            open(caminho, encoding="utf-8").close()
        except OSError:
            raise SystemExit(f"[ERRO] Arquivo não encontrado: {caminho} (use --base / --missao)")

    out = Saida()
    base = Auditor(args.base, args.funcao, extras).auditar()
    missao = Auditor(args.missao, args.funcao, extras).auditar()

    imprimir_auditoria(out, base, "BASELINE")
    homologado = sp.expand(base.total.f - F_BASELINE_OFICIAL) == 0
    out(f"  Homologação do Baseline contra a equação oficial do professor:")
    out(f"    f_oficial = {fmt_poly(F_BASELINE_OFICIAL)}")
    out(f"    resultado : {'IDÊNTICO' if homologado else 'DIVERGENTE (revise as regras ou o arquivo base)'}")
    out()
    imprimir_auditoria(out, missao, "MISSÃO")
    d = imprimir_delta(out, base, missao, args.iteracoes)

    with open("auditoria_foca_log.txt", "w", encoding="utf-8") as fh:
        fh.write("\n".join(out.buf) + "\n")

    resultado = {
        "arquivo_base": args.base,
        "arquivo_auditado": args.missao,
        "polinomio_f_base": str(base.total.f),
        "polinomio_f_missao": str(missao.total.f),
        "delta_f": str(d.f),
        "coeficientes_f": coeficientes(missao.total.f, args.missao),
    }
    with open("foca_audit_resultado.json", "w", encoding="utf-8") as fh:
        json.dump(resultado, fh, ensure_ascii=False, indent=2)
        fh.write("\n")

    print("\n[ARQUIVOS SALVOS] auditoria_foca_log.txt, foca_audit_resultado.json")
    if not (base.verificacao_ok and missao.verificacao_ok):
        sys.exit(1)


if __name__ == "__main__":
    main()
