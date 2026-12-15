"""Testes do núcleo determinístico (sem Apollo, sem rede, sem dados reais).

    python -m unittest discover -s tests -v        # ou: pytest
"""
import csv
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

RAIZ_REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FERR = os.path.join(RAIZ_REPO, "_ferramentas")
sys.path.insert(0, FERR)

import cargos  # noqa: E402
import filtrar_bloqueados as fb  # noqa: E402
import disparo  # noqa: E402


class TestCargos(unittest.TestCase):
    def test_decisores_entram(self):
        for c in ["CEO", "Diretora Comercial", "Sócio-Proprietário", "Co-Founder", "Dono",
                  "Chief Financial Officer", "Presidente", "Gerente Geral", "Head de Engenharia"]:
            self.assertEqual(cargos.classificar(c), "ENTRA", c)

    def test_cargo_operacional_nunca_entra_nem_com_diretor_junto(self):
        self.assertEqual(cargos.classificar("Analista Financeiro"), "NUNCA")
        self.assertEqual(cargos.classificar("Assistente de Diretoria"), "NUNCA")

    def test_associate_e_business_partner_nao_sao_socio(self):
        self.assertEqual(cargos.classificar("Associate"), "PERGUNTA")
        self.assertEqual(cargos.classificar("HR Business Partner"), "PERGUNTA")
        self.assertEqual(cargos.classificar("Managing Partner"), "ENTRA")
        self.assertEqual(cargos.classificar("Sócios"), "ENTRA")

    def test_coordenador_e_reserva(self):
        self.assertEqual(cargos.classificar("Coordenador de Obras"), "TALVEZ")

    def test_ambiguo_ou_sem_regra_pergunta(self):
        self.assertEqual(cargos.classificar("Gerente de Vendas"), "PERGUNTA")
        self.assertEqual(cargos.classificar("Zelador"), "PERGUNTA")

    def test_acento_e_caixa_nao_importam(self):
        self.assertEqual(cargos.classificar("SÓCIA"), "ENTRA")


class TestNormalizacao(unittest.TestCase):
    def test_nome_sem_sufixo_societario_e_acento(self):
        self.assertEqual(fb.norm("Construções Alfa Ltda."), "construcoes alfa")
        self.assertEqual(fb.norm("ACME S/A"), "acme")
        self.assertEqual(fb.norm("Beta Engenharia ME"), fb.norm("beta engenharia"))

    def test_dominio(self):
        self.assertEqual(fb.norm_dom("https://www.Alfa.com.br/"), "alfa.com.br")
        self.assertEqual(fb.norm_dom("(sem domínio)"), "")  # placeholder não pode virar chave
        self.assertEqual(fb.norm_dom(""), "")

    def test_quase_duplicado(self):
        a, b = fb.norm("Cooperativa Exemplo"), fb.norm("Cooperativa Exemplo Regional Federação")
        self.assertTrue(fb.parecido(a, b))
        self.assertFalse(fb.parecido(a, a))  # igual não é "quase"
        self.assertFalse(fb.parecido(fb.norm("Construtora Alfa"), fb.norm("Construtora Beta")))


class _Base(unittest.TestCase):
    """Cria uma raiz temporária com mestre/ledger mínimos e aponta os módulos para ela."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "Pasta A"))
        self.mestre = os.path.join(self.tmp, "_global_empresas_bloqueadas.csv")
        self.ledger = os.path.join(self.tmp, "_global_creditos_gastos.csv")
        with open(self.mestre, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";", lineterminator="\r\n")
            w.writerow(["Empresa", "Domínio", "Org ID", "Nicho", "Responsável", "Data", "Status"])
            w.writerow(["Construtora Alfa Ltda", "alfa.example", "org-alfa", "X", "A", "2026-01-01", "Ativo"])
            w.writerow(["Delta Obras", "delta.example", "org-delta", "X", "A", "2026-01-01", "Liberado"])
            w.writerow(["Gama Incorporadora", "gama-incorporadora", "", "X", "A", "2026-01-01", "Ativo"])
        with open(self.ledger, "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f, delimiter=";", lineterminator="\r\n").writerow(
                ["Data", "Responsável", "Nicho", "Leads pedidos", "Leads entregues", "Lotes rodados",
                 "Créditos gastos", "Saldo após"])
        self._salvo = {m: dict(vars(m)) for m in (fb, disparo)}
        # os scripts imprimem (e fazem sys.stdout.reconfigure); silencia a saída durante o teste
        self._stdout, sys.stdout = sys.stdout, io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        fb.RAIZ, fb.MESTRE, fb._ORGS_TOTAL = self.tmp, self.mestre, None
        fb.PARES = os.path.join(self.tmp, "pares.csv")
        fb.APROVADOS = os.path.join(self.tmp, "aprovados.txt")
        fb.QUASE = os.path.join(self.tmp, "quase.txt")
        disparo.RAIZ, disparo.MESTRE, disparo.LEDGER = self.tmp, self.mestre, self.ledger
        disparo.RASC = os.path.join(self.tmp, "rascunho")
        disparo.BACKUP = os.path.join(disparo.RASC, "backup")

    def tearDown(self):
        sys.stdout = self._stdout
        for m, d in self._salvo.items():
            for k in ("RAIZ", "MESTRE", "LEDGER", "RASC", "BACKUP", "PARES", "APROVADOS", "QUASE", "_ORGS_TOTAL"):
                if k in d:
                    setattr(m, k, d[k])
        shutil.rmtree(self.tmp, ignore_errors=True)


class TestDuplicidade(_Base):
    def classificar(self, empresa, org="", dom=""):
        return fb.classificar(empresa, org, dom, fb.carregar_chaves(), pares=set())

    def test_prioridade_org_id_dominio_nome(self):
        self.assertEqual(self.classificar("Outro Nome", org="org-alfa"), ("barrado", "Org ID"))
        self.assertEqual(self.classificar("Outro Nome", dom="https://www.alfa.example/"), ("barrado", "domínio"))
        self.assertEqual(self.classificar("CONSTRUTORA ALFA"), ("barrado", "nome"))

    def test_empresa_sem_dominio_e_barrada_pelo_nome(self):
        self.assertEqual(self.classificar("Gama Incorporadora S/A"), ("barrado", "nome"))

    def test_liberado_nao_bloqueia(self):
        self.assertEqual(self.classificar("Delta Obras", org="org-delta", dom="delta.example"), ("ok", None))

    def test_empresa_nova_passa(self):
        self.assertEqual(self.classificar("Zeta Construções", org="org-zeta", dom="zeta.example"), ("ok", None))

    def test_quase_duplicado_vai_para_revisao_e_par_liberado_nao_volta(self):
        self.assertEqual(self.classificar("Construtora Alfa Brasil")[0], "revisar")
        par = {frozenset((fb.norm("Construtora Alfa Brasil"), "org-alfa"))}
        r = fb.classificar("Construtora Alfa Brasil", "", "", fb.carregar_chaves(), pares=par)
        self.assertEqual(r, ("ok", None))


class TestDisparo(_Base):
    def _acumular(self, linhas, flags=()):
        stdin, sys.stdin = sys.stdin, io.TextIOWrapper(io.BytesIO("\n".join(linhas).encode()), encoding="utf-8")
        try:
            disparo.cmd_add("t", set(flags))
        finally:
            sys.stdin = stdin
        with open(os.path.join(disparo.RASC, "t.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_add_recusa_cargo_nunca_e_telefone_fora_do_brasil(self):
        dados = self._acumular([
            "1|Zeta|zeta.example|Campinas|Ana|Diretora|+5519900000001|10||org-z",
            "2|Eta|eta.example|Campinas|Bia|Analista|+5519900000002|10||org-e",
            "3|Theta|theta.example|Campinas|Caio|CEO|+351910000000|10||org-t",
            "4|Iota|iota.example|Campinas|Dia|Gerente de Vendas|+5519900000004|10||org-i",
        ])
        self.assertEqual([d["empresa"] for d in dados], ["Zeta"])

    def test_cargo_ambiguo_so_com_confirmacao(self):
        dados = self._acumular(
            ["4|Iota|iota.example|Campinas|Dia|Gerente de Vendas|+5519900000004|10||org-i"], ["--cargos-ok"])
        self.assertEqual(len(dados), 1)

    def test_fechar_grava_tres_csvs_com_telefone_apostrofo(self):
        self._acumular(["1|Zeta|zeta.example|Campinas|Ana|Diretora|+5519900000001|10|Sim|org-z"])
        disparo.cmd_fechar(["t", "Resp", "Nicho", "Pasta A", "1", "1", "2", "998"], set())
        planilha = [f for f in os.listdir(os.path.join(self.tmp, "Pasta A")) if f.endswith(".csv")]
        self.assertEqual(len(planilha), 1)
        with open(os.path.join(self.tmp, "Pasta A", planilha[0]), encoding="utf-8-sig", newline="") as f:
            linhas = list(csv.DictReader(f, delimiter=";"))
        self.assertEqual(linhas[0]["Telefone"], "'+5519900000001")
        self.assertEqual(linhas[0]["DNC"], "Sim")
        with open(self.mestre, encoding="utf-8-sig") as f:
            self.assertIn("Zeta;zeta.example;org-z", f.read())
        with open(self.ledger, encoding="utf-8-sig") as f:
            self.assertTrue(f.read().strip().endswith("1;1;2;998"))
        self.assertTrue(os.listdir(disparo.BACKUP))  # backup automático antes de gravar

    def test_fechar_recusa_saldo_nao_numerico_e_nao_grava(self):
        self._acumular(["1|Zeta|zeta.example|Campinas|Ana|Diretora|+5519900000001|10||org-z"])
        with open(self.mestre, encoding="utf-8-sig") as f:
            antes = f.read()
        with self.assertRaises(SystemExit):
            disparo.cmd_fechar(["t", "Resp", "Nicho", "Pasta A", "1", "1", "2", "N/D"], set())
        with open(self.mestre, encoding="utf-8-sig") as f:
            self.assertEqual(f.read(), antes)

    def test_fechar_para_quando_sobra_lead(self):
        self._acumular(["1|Zeta|zeta.example|Campinas|Ana|Diretora|+5519900000001|10||org-z",
                        "2|Eta|eta.example|Campinas|Bia|CEO|+5519900000002|10||org-e"])
        with self.assertRaises(SystemExit):
            disparo.cmd_fechar(["t", "Resp", "Nicho", "Pasta A", "1", "1", "2", "998"], set())

    def test_fechar_descarta_duplicado_do_mestre(self):
        self._acumular(["1|Alfa Nova|outro.example|Campinas|Ana|Diretora|+5519900000001|10||org-alfa",
                        "2|Zeta|zeta.example|Campinas|Bia|CEO|+5519900000002|10||org-z"])
        disparo.cmd_fechar(["t", "Resp", "Nicho", "Pasta A", "1", "1", "2", "998"], set())
        with open(self.mestre, encoding="utf-8-sig") as f:
            conteudo = f.read()
        self.assertIn("Zeta", conteudo)
        self.assertNotIn("Alfa Nova", conteudo)


class TestHookBloqueio(unittest.TestCase):
    """O hook é a trava que impede gastar crédito fora das regras: roda como o Claude Code o roda."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "_ferramentas"))
        with open(os.path.join(self.tmp, "_ferramentas", "aprovados.txt"), "w") as f:
            f.write("ok-1" + chr(10) + "ok-2" + chr(10))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def chamar(self, modo, tool_input, bruto=None):
        import subprocess
        r = subprocess.run([sys.executable, os.path.join(FERR, "hook_bloqueio.py"), modo],
                           input=bruto if bruto is not None else json.dumps({"tool_input": tool_input}),
                           text=True, capture_output=True,
                           env={**os.environ, "PROSPECCAO_RAIZ": self.tmp})
        return r.returncode

    def test_reveal_de_id_aprovado_passa(self):
        self.assertEqual(self.chamar("reveal", {"id": "ok-1", "reveal_phone_number": True}), 0)

    def test_reveal_em_lote_bloqueia_se_um_id_nao_foi_filtrado(self):
        det = [{"id": "ok-1"}, {"id": "intruso"}]
        self.assertEqual(self.chamar("reveal", {"details": det, "reveal_phone_number": True}), 2)

    def test_reveal_sem_id_bloqueia(self):
        self.assertEqual(self.chamar("reveal", {"reveal_phone_number": True}), 2)

    def test_waterfall_sempre_bloqueia(self):
        self.assertEqual(self.chamar("reveal", {"id": "ok-1", "run_waterfall_phone": True}), 2)

    def test_ferramentas_de_ia_do_apollo_bloqueiam(self):
        self.assertEqual(self.chamar("proibido", {}), 2)

    def test_entradas_malformadas_falham_fechado(self):
        # exit 1 (exceção) NÃO bloqueia no Claude Code; só exit 2 bloqueia.
        casos = [{"id": 123, "reveal_phone_number": True},
                 {"details": ["y"], "reveal_phone_number": True},
                 {"details": {"id": "ok-1"}, "reveal_phone_number": True}]
        for c in casos:
            self.assertEqual(self.chamar("reveal", c), 2, c)
        self.assertEqual(self.chamar("reveal", None, bruto="[]"), 2)
        self.assertEqual(self.chamar("reveal", None, bruto="não é json"), 2)
        self.assertEqual(self.chamar("reveal", None, bruto='{"tool_input": "texto"}'), 2)

    def test_chamada_sem_reveal_nao_e_tocada(self):
        self.assertEqual(self.chamar("reveal", {"id": "qualquer"}), 0)


class TestNichos(unittest.TestCase):
    def test_exemplo_tem_codigos_validos(self):
        with open(os.path.join(FERR, "nichos.example.csv"), encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f, delimiter=";"):
                for cod in r["SIC"].replace("/", ",").split(","):
                    if cod.strip():
                        self.assertRegex(cod.strip(), r"^\d{4}$", r["Consultor"])
                for cod in r["NAICS"].replace("/", ",").split(","):
                    if cod.strip():
                        self.assertRegex(cod.strip(), r"^\d{2,5}$", r["Consultor"])

    def test_exemplo_nao_tem_nomes_reais(self):
        with open(os.path.join(FERR, "nichos.example.csv"), encoding="utf-8-sig") as f:
            self.assertTrue(all(l.startswith("Consultor ") for l in f.read().splitlines()[1:]))


if __name__ == "__main__":
    unittest.main()
