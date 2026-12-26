import contextlib, http.client, io, json, os, re, shutil, sqlite3, subprocess, sys, tempfile, time, unittest, urllib.error
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import radar
from nucleo import base, coleta, desmonte, estudio, folha, leitores, memoria, mundo, prova, saude, sozinho

if os.access("/dev/shm", os.W_OK):  # temporários em RAM: em disco, o fsync do SQLite era quase todo o tempo da suíte
    tempfile.tempdir = "/dev/shm"


def v(id, views, canal="ana", dias=1, titulo="oi"):
    return coleta.video("youtube", id, canal, f"http://{id}", titulo, time.time() - dias * 86400, views=views)


class ComMemoria(unittest.TestCase):
    """Cada teste ganha uma memória vazia em pasta própria."""
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = Path(d.name)
        trocas = {memoria: {"PRODUCOES": p, "DADOS": p, "BANCO": p / "radar.db", "EXPERIMENTOS": p / "exp", "APOSTAS": p / "ap", "POSTS": p / "posts.json", "REFS": p / "refs"},
                  folha: {"PENDENTES": p / "pend", "EXPERIMENTOS": p / "exp"},
                  mundo: {"APOSTAS": p / "ap", "POSTS": p / "posts.json", "PRODUCOES": p}}
        for modulo, nomes in trocas.items():
            for nome, valor in nomes.items():
                troca = patch.object(modulo, nome, valor)
                troca.start()
                self.addCleanup(troca.stop)
        self.pasta = p

    def guardar(self, *videos, termo=None):
        memoria.salvar(memoria.banco(), videos, termo)


class Memoria(ComMemoria):
    def test_compara_com_os_outros_do_canal(self):
        self.guardar(v("a", 900), v("b", 100), v("c", 100), v("d", 300), v("e", 5, canal="bia"))
        r = {l["id"]: l for l in memoria.consultar("select * from videos")}
        self.assertEqual((r["youtube:a"]["vezes"], r["youtube:a"]["canal_n"], r["youtube:a"]["posicao"]), (9.0, 3, 1.0))
        self.assertIsNone(r["youtube:e"]["vezes"])

    def test_ganho_por_dia_entre_medicoes(self):
        with patch.object(memoria.time, "time", return_value=time.time() - 2 * 86400):
            self.guardar(v("a", 1000))
        self.guardar(v("a", 3000))
        self.assertAlmostEqual(memoria.consultar("select ganho_dia from videos")[0]["ganho_dia"], 1000, delta=2)

    def test_consulta_nao_altera_nem_abre_outro_banco(self):
        self.guardar(v("a", 1))
        for sql in ("delete from videos", "attach 'x.db' as x", "pragma query_only=off"):
            with self.assertRaises(sqlite3.Error):
                memoria.consultar(sql)
        self.assertEqual(len(memoria.consultar("select 1 from videos")), 1)

    def test_exemplos_dados_ao_agente_funcionam(self):
        self.guardar(v("a", 1, titulo="x #natal"))
        for sql in memoria.EXEMPLOS.values():
            memoria.consultar(sql)

    def test_frequencia_de_estouro_conta_as_duas_redes(self):
        for rede, ordem in (("youtube", True), ("tiktok", False)):
            self.guardar(*[coleta.video(rede, f"{rede}{i}", "ana", "http://x", "oi", time.time() - 10 * 86400, views=100 + i, ordem=i if ordem else None) for i in range(20)])
        sql = next(s for n, s in memoria.EXEMPLOS.items() if n.startswith("com que frequência"))
        self.assertEqual({l["rede"] for l in memoria.consultar(sql)}, {"youtube", "tiktok"})

    def test_indice_do_saber_guarda_a_afirmacao_e_o_que_nao_tem_negrito(self):
        texto = "# T\n\n- **Vale isto.** porque 0,6\n  e mais\n  - detalhe\n- sem negrito\n  que continua\nparágrafo"
        self.assertEqual(memoria.indice(texto), ["# T", "- Vale isto.", "- sem negrito que continua", "parágrafo"])

    def test_data_exata_substitui_a_estimada(self):
        self.guardar(v("a", 1, dias=365))
        self.guardar({**v("a", 1, dias=400), "data_exata": 1})
        self.guardar(v("a", 1, dias=365))
        l = memoria.consultar("select idade_dias, data_exata from videos")[0]
        self.assertAlmostEqual(l["idade_dias"], 400, delta=0.1)
        self.assertEqual(l["data_exata"], 1)


class Folha(ComMemoria):
    def abrir(self):
        self.guardar(*[v(f"{c}{i}", n, canal=c) for c in ("ana", "bia") for i, n in ((1, 900), (2, 100))])
        with patch.object(folha, "baixar_capa", return_value=Path("x")), patch.object(folha, "montar"):
            return folha.abrir("p", "select id, case when views>500 then 'estouro' else 'comum' end grupo from videos")

    def test_nao_entrega_o_grupo_antes_das_notas(self):
        r = self.abrir()
        self.assertTrue(r["cega"])
        self.assertEqual({tuple(x) for x in r["videos"]}, {("n", "titulo")})

    def test_video_ja_visto_nao_da_pontaria(self):
        self.guardar(v("ana1", 900, canal="ana"))
        memoria.marcar_vistos(["youtube:ana1"])
        r = self.abrir()
        self.assertEqual(r["ja_vistos_nao_contam_na_pontaria"], 1)
        s = folha.anotar(r["folha"], {str(n): {"palpite": "estouro"} for n in range(1, 5)})
        self.assertEqual(s["pontaria"]["de"], 3)

    def test_exige_todos_e_depois_conta(self):
        r = self.abrir()
        with self.assertRaisesRegex(RuntimeError, "faltam"):
            folha.anotar(r["folha"], {"1": {"palpite": "estouro"}})
        s = folha.anotar(r["folha"], {str(n): {"palpite": "estouro"} for n in range(1, 5)}, modelo="m")
        self.assertEqual(s["pontaria"], {"acertos": 2, "de": 4, "acaso": 2.0})
        self.assertEqual(mundo.modelos()["m"]["acertos"], 2)
        with self.assertRaisesRegex(RuntimeError, "depois de revelar"):
            folha.anotar(r["folha"], {"1": {"palpite": "comum"}})
        self.assertEqual(folha.anotar(r["folha"], {"1": {"cor": "azul"}})["campos_apos_revelar"], ["cor"])


class Mundo(ComMemoria):
    def apostar(self, horas):
        self.guardar(v("a", 100))
        return mundo.apostar("a passa de 500", "select views>500 from videos where id='youtube:a'", 0.8, horas, ["youtube:a"], "m")["aposta"]

    def medir(self, views=None, lidos=("youtube:a",)):
        def busca(alvos, segundos):
            if views is not None:
                self.guardar(v("a", views))
            return {"lidos": {a: "youtube:a" for a in alvos if a in lidos}, "erros": {}}
        with patch.object(mundo, "buscar", side_effect=busca):
            return mundo.medir()

    def test_aposta_so_fecha_depois_do_prazo(self):
        self.apostar(1)
        self.assertEqual(self.medir(900)["apostas_resolvidas"], [])

    def test_mundo_decide_e_modelo_ganha_nota(self):
        self.apostar(0)
        self.assertTrue(self.medir(900)["apostas_resolvidas"][0]["aconteceu"])
        self.assertEqual(self.medir(1)["apostas_resolvidas"], [])
        self.assertEqual(mundo.modelos()["m"]["erro_quadratico"], 0.04)

    def test_sem_medida_nova_continua_aberta(self):
        nome = self.apostar(0)
        self.assertEqual(self.medir(lidos=())["sem_medida_nova"], [nome])

    def test_sem_base_para_julgar_anula_e_nao_vira_erro(self):
        self.guardar(v("a", 100))
        mundo.apostar("acima do canal", "select vezes>1 from videos where id='youtube:a'", 0.4, 0, ["youtube:a"], "m")
        r = self.medir(900)["apostas_resolvidas"][0]
        self.assertEqual((r["aconteceu"], r["anulada"]), (None, True))
        self.assertEqual(self.medir(900)["apostas_resolvidas"], [])
        self.assertEqual(mundo.modelos(), {})

    def test_aposta_antes_de_postar(self):
        (self.pasta / "x").mkdir()
        (self.pasta / "x/roteiro.json").write_text('{"versoes": {"a": {}}}')
        sql = "select v.views>500 from posts p join videos v on v.id=p.video where p.producao='x'"
        mundo.apostar("x passa de 500", sql, 0.6, 0, ["x/a"], "m")
        self.assertEqual(self.medir()["apostas_resolvidas"], [])  # o prazo nem começou
        mundo.registrar("x/a", "http://u")
        self.assertTrue(self.medir(900, lidos=("http://u",))["apostas_resolvidas"][0]["aconteceu"])

    def test_avisa_a_aposta_que_o_medir_nao_fecha(self):
        self.guardar(v("a", 1))
        sql = "select views>5 from videos where id='youtube:a'"
        self.assertNotIn("atencao", mundo.apostar("x", sql, 0.5, 1, ["youtube:a"]))
        self.assertIn("fica aberta", mundo.apostar("y", sql, 0.5, 1, ["https://www.instagram.com/reel/abc/"])["atencao"][0])

    def test_recusa_o_que_ja_aconteceu(self):
        self.guardar(v("a", 900))
        with self.assertRaisesRegex(RuntimeError, "já é verdade"):
            mundo.apostar("x", "select views>500 from videos", 0.9, 1, ["youtube:a"])

    def test_registrar_duas_vezes_nao_duplica(self):
        (self.pasta / "x").mkdir()
        (self.pasta / "x/roteiro.json").write_text('{"hook": "h", "versoes": {"a": {}}}')
        mundo.registrar("x/a", "http://u")
        mundo.registrar("x/a", "http://u", {"views": 40})
        mundo.registrar("x/a", "http://u", {"views": 50, "retencao_3s": 0.6})
        self.assertEqual([l["views"] for l in memoria.consultar(memoria.SQL_POSTS)], [50])
        self.assertEqual(memoria.consultar("select campo, valor from painel order by em, campo")[1:], [{"campo": "retencao_3s", "valor": 0.6}, {"campo": "views", "valor": 50}])
        with self.assertRaises(RuntimeError):
            mundo.registrar("x/z", "http://u")


class Sozinho(ComMemoria):
    def setUp(self):
        super().setUp()
        for nome, valor in {"DADOS": self.pasta, "RAIZ": self.pasta, "AJUSTE": self.pasta / "s.json", "PROXIMO": self.pasta / "p.json", "DIARIO": self.pasta / "s.jsonl", "RECADO": self.pasta / "R.md"}.items():
            troca = patch.object(sozinho, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)

    def test_pulso_rele_o_que_ja_se_conhece(self):
        self.guardar(v("a", 1, canal="ana"), termo="bolo")
        with patch.object(sozinho, "buscar", return_value={"videos_lidos": 1, "nao_lidos": 0, "leitura_de_reserva": [], "bloqueadas": [], "erros": {}}) as b:
            sozinho.pulso()
        self.assertEqual([(c[0][0], c[0][2]) for c in b.call_args_list], [(["bolo", "youtube:ana"], ["youtube"])])  # nada de levar o tema para outra rede
        self.assertEqual(sozinho.estado()["ultimos"]["pulso"]["videos"], 1)

    def test_turno_entrega_o_pedido_e_nao_se_chama_de_novo(self):
        base.gravar(self.pasta / "s.json", {"agente": ["sh", "-c", 'echo "$RADAR_TURNO $1"', "x", "{pedido}"]})
        r = sozinho.turno()
        self.assertEqual(r["codigo"], 0)
        self.assertIn("1 Este é um turno", (self.pasta / r["relato"]).read_text())
        self.assertIn("dormindo_por_h", sozinho.turno())
        with patch.dict("os.environ", {"RADAR_TURNO": "1"}), self.assertRaisesRegex(RuntimeError, "já está"):
            sozinho.turno()
        for proibido in (sozinho.ligar, sozinho.desligar):
            with patch.dict("os.environ", {"RADAR_TURNO": "1"}), self.assertRaisesRegex(RuntimeError, "só uma pessoa"):
                proibido()

    def test_so_diz_ligado_se_a_agenda_for_desta_pasta(self):
        with patch.object(sozinho, "UNIDADES", self.pasta):
            (self.pasta / "radar-pulso.timer").touch()
            for pasta, ligado in ((sozinho.RAIZ, True), ("/outra/copia", False)):
                (self.pasta / "radar-pulso.service").write_text(f"[Service]\nWorkingDirectory={pasta}\n")
                e = sozinho.estado()
                self.assertEqual((e["ligado"]["pulso"], "agendado_para_outra_pasta" in e), (ligado, not ligado))

    def test_video_parado_nao_enche_a_memoria(self):
        for views in (5, 5, 5, 5, 9):
            self.guardar(v("a", views))
        self.assertEqual([l["views"] for l in memoria.consultar("select views from medicoes order by em")], [5, 5, 9])


@unittest.skipUnless(shutil.which("bwrap"), "sem bubblewrap")
class Prova(ComMemoria):
    def provar(self, codigo, nome="p"):
        pasta = self.pasta / "provas"
        pasta.mkdir(exist_ok=True)
        (pasta / f"{nome}.py").write_text(codigo)
        self.guardar(*[v(f"{c}{i}", 10 ** (i % 2 + 2), canal=c, titulo="bom" if i % 2 else "ruim") for c in "abcdefgh" for i in range(4)])
        with patch.object(prova, "PROVAS", pasta), patch.object(prova, "DADOS", self.pasta), patch.object(prova, "ambiente", lambda _: Path(sys.prefix)):
            return prova.provar(nome, "select id, titulo, views alvo from videos")

    def test_mede_so_em_canais_que_nao_estavam_no_treino(self):
        r = self.provar("""def prever(treino, alvos):
    assert not {l["canal"] for l in treino} & {l["canal"] for l in alvos}
    assert all("alvo" in l for l in treino) and not any("alvo" in l for l in alvos)
    return [l["titulo"] == "bom" for l in alvos]""")
        self.assertEqual((r["acerto"], r["canais"]), (1.0, 8))
        self.assertEqual(self.provar("def prever(t, a): return [0] * len(a)", "q")["acerto"], 0.5)

    def test_com_quando_o_treino_nunca_tem_o_futuro(self):
        linhas = [{"canal": "c", "quando": q} for q in (5, 3, 3, 9, 1, 7, 2, 8, 3, 6, 4, None)]
        vistos = []
        for treino, alvos in prova.partes(linhas):
            self.assertLess(max((linhas[i]["quando"] for i in treino), default=0), min(linhas[i]["quando"] for i in alvos))
            vistos += alvos
        self.assertEqual(len(vistos), len(set(vistos)))

    def test_previsor_nao_alcanca_a_rede_nem_os_arquivos_da_pessoa(self):
        r = self.provar(f"""import os, socket
def prever(treino, alvos):
    assert not os.path.exists({str(Path.home() / ".config")!r}) and not os.path.exists({str(base.RAIZ / "dados")!r})
    try:
        socket.create_connection(("1.1.1.1", 443), 2)
    except OSError:
        return [0] * len(alvos)
    raise SystemExit("tem rede")""")
        self.assertEqual(r["acerto"], 0.5)


class Leitores(unittest.TestCase):
    def test_le_views_e_idade_do_cartao(self):
        casos = {"Pão, fácil, 5,9 milhões de visualizações, há 2 semanas - ver o Shorts": ("Pão, fácil", 5900000, 14),
                 "X, 7,6 mil visualizações, há 12 horas - ver o Shorts": ("X", 7600, 0.5),
                 "X, 1.234 visualizações, há 1 mês - ver o Shorts": ("X", 1234, 30),
                 "X, 0 visualização, há 4 dias - ver o Shorts": ("X", 0, 4),
                 "X, 119 mil visualizações - ver o Shorts": ("X", 119000, None)}
        for texto, (titulo, views, idade) in casos.items():
            r = leitores.ler_cartao(texto)
            self.assertEqual((r["titulo"], r["views"], r["idade_dias"]), (titulo, views, idade))

    def test_le_pagina_real_do_tiktok(self):
        reais = json.loads((Path(__file__).parent / "tiktok_embed.json").read_text())
        def ler(nome):
            return leitores.ler_tiktok(f'<script id="__FRONTITY_CONNECT_STATE__" type="x">{json.dumps(reais[nome])}</script>')
        videos, total = ler("tag")
        self.assertEqual((videos[0]["canal"], videos[0]["views"], total), ("adiensina", 63900000, 78186668906))
        self.assertEqual(videos[0]["url"], "https://www.tiktok.com/@adiensina/video/7080576747304996102")
        publicado = time.time() - videos[0]["idade_dias"] * 86400
        self.assertEqual(time.strftime("%Y-%m-%d", time.gmtime(publicado)), "2022-03-29")
        self.assertEqual({v["canal"] for v in ler("perfil")[0]}, {"cazetv"})

    def test_tiktok_sobrevive_a_troca_de_nomes(self):
        novo = {"app": {"pagina": [{"aweme_id": "7080576747304996102", "description": "oi", "stats": {"play_count": 900}, "author": {"unique_id": "ana"}}]}}
        videos, _ = leitores.ler_tiktok(f"<script>window.X = {json.dumps(novo)};</script>")
        self.assertEqual([(v["canal"], v["views"], v["titulo"]) for v in videos], [("ana", 900, "oi")])

    def test_youtube_sobrevive_a_troca_de_bloco(self):
        novo = {"grade": [{"rotulo": "Pão, 7,6 mil visualizações, há 12 horas - ver o Shorts", "toque": {"videoId": "abcdefghijk"}}]}
        videos = leitores.ler_youtube(f"<script nonce='x'>var outroNome = {json.dumps(novo, ensure_ascii=False)};</script>")
        self.assertEqual([(v["id"], v["views"]) for v in videos], [("abcdefghijk", 7600)])

    def test_pagina_sem_dados_acusa_mudanca(self):
        with self.assertRaises(leitores.Mudou):
            leitores.ler_tiktok("<html><script>oi()</script></html>")

    def test_tema_vazio_nao_e_quebra(self):
        with patch.object(leitores, "pagina_tiktok", return_value=([{"id": "1"}], 5)):
            self.assertTrue(coleta.respira("tiktok"))
        with patch.object(leitores, "pagina_tiktok", side_effect=leitores.Mudou("x")):
            self.assertFalse(coleta.respira("tiktok"))

    def test_hashtag_sem_espaco_nem_acento(self):
        self.assertEqual(coleta.hashtags("São João"), ["sãojoão", "saojoao"])

    def test_separa_canal_de_termo(self):
        self.assertEqual(coleta.endereco("https://www.tiktok.com/@a.b_c/video/123"), ("tiktok", "a.b_c"))
        self.assertEqual(coleta.endereco("https://www.youtube.com/@CazeTV/shorts"), ("youtube", "CazeTV"))
        self.assertIsNone(coleta.endereco("receita fácil"))

    def test_link_de_video_nao_e_lido_como_canal(self):
        db = sqlite3.connect(":memory:")
        db.execute("create table video(id text, url text)")
        for link in ("https://www.tiktok.com/@a/video/123", "https://youtu.be/abcdefghijk", "https://www.instagram.com/reel/x/"):
            self.assertEqual(coleta.entender(db, link), ("video", link))
        self.assertEqual(coleta.entender(db, "tiktok:ana"), ("canal", ("tiktok", "ana")))
        with self.assertRaises(RuntimeError):
            coleta.entender(db, "https://exemplo.com/x")

    def test_mudancas_seguidas_viram_uma(self):
        self.assertEqual(desmonte.agrupar([0.1, 0.2, 0.3, 2.0, 2.1, 5.0]), [0.1, 2.0, 5.0])


class Base(unittest.TestCase):
    def test_hypit_instala_uma_vez_e_de_novo_quando_a_trava_muda(self):
        with tempfile.TemporaryDirectory() as d:
            d, passos = Path(d), []
            (d / "node_modules").mkdir()
            (d / "package-lock.json").touch()

            def roda(cmd, **_):
                passos.append(cmd[0])
                return subprocess.CompletedProcess(cmd, len(passos) == 1, "", "sem rede")
            with patch.object(base, "RAIZ", d), patch.object(base, "DADOS", d), patch.object(base.subprocess, "run", roda), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "sem rede"):
                    base.instalar_hypit()
                base.instalar_hypit()  # a falha não deixou marca
                base.instalar_hypit()
                self.assertEqual(len(passos), 3)
                depois = (d / "node_modules/.radar-pronto").stat().st_mtime + 10
                os.utime(d / "package-lock.json", (depois, depois))
                base.instalar_hypit()
                self.assertEqual(len(passos), 5)

    def test_grava_em_projeto_recem_clonado(self):
        with tempfile.TemporaryDirectory() as d:
            base.gravar(Path(d) / "dados/x.json", [1])
            self.assertEqual(base.ler(Path(d) / "dados/x.json", None), [1])


class Estudio(unittest.TestCase):
    def test_quebra_sem_cortar_palavra(self):
        texto = "POV: você só ia ver o jogo no bar com a galera 🍺"
        linhas = estudio.quebrar(texto)
        self.assertEqual(" ".join(linhas), texto)
        self.assertLessEqual(max(map(estudio.largura, linhas)), 24)

    def planejar(self, versao, dur=10):
        with tempfile.TemporaryDirectory() as d, patch.object(estudio, "sonda", return_value={"dur": dur, "l": 1, "a": 1, "audio": False}):
            (Path(d) / "x.mp4").touch()
            return estudio.planejar(Path(d), versao)

    def test_recusa_trecho_fora_do_video(self):
        with self.assertRaisesRegex(estudio.Erro, "fora do vídeo"):
            self.planejar({"cenas": [{"video": "x.mp4", "de": 0, "ate": 11}]})

    def test_nao_pede_quadro_depois_do_fim_do_video(self):
        with tempfile.TemporaryDirectory() as d, patch.object(estudio, "DADOS", Path(d)), patch.object(estudio, "sonda", return_value={"dur": 11.9, "l": 1, "a": 1, "audio": False}), patch.object(estudio, "hypit") as h:
            estudio.ampliar(Path(d) / "x.mp4", 0, None, 0.99)
        args = h.call_args.args
        self.assertLess(args[args.index("--end") + 1], 11.9 - 1 / estudio.FPS)

    def test_titulo_pode_descer_sem_cair_no_texto(self):
        cenas = {"cenas": [{"video": "x.mp4", "ate": 5, "texto": "oi"}], "titulo": "um titulo"}
        plano = self.planejar({**cenas, "titulo_y": 700})
        self.assertIn(f'top="{700 / estudio.A:.4%}"', estudio.documento(plano)[0])
        for y, motivo in ((1200, "sobre o texto"), (1900, "vai de 0")):
            with self.assertRaisesRegex(estudio.Erro, motivo):
                self.planejar({**cenas, "titulo_y": y})

    def test_mostra_o_ritmo_da_leitura(self):
        p = self.planejar({"cenas": [{"video": "x.mp4", "ate": 5}, {"video": "x.mp4", "ate": 1, "texto": "dez letras"}]})
        f = estudio.fatos(p)
        self.assertEqual((f["duracao"], f["cenas"][1]["entra"], f["textos"][0]["entra"]), (6.0, 5.0, 5.0))

class Revisao(ComMemoria):
    """Falhas achadas em revisão externa e reproduzidas aqui antes do conserto."""
    def folha_cega(self):
        base.gravar(self.pasta / "pend" / "f.json", {"pergunta": "p", "videos": [
            {"n": n, "grupo": g, "id": f"youtube:{n}", "rede": "youtube", "canal": "ana", "views": 1, "vezes": 1, "canal_n": 1} for n, g in ((1, "a"), (2, "b"))]})

    def test_folha_cega_nao_revela_sem_notas(self):
        self.folha_cega()
        for conclusao in (None, "acho que sim"):
            with self.assertRaisesRegex(RuntimeError, "anote"):
                folha.anotar("f", conclusao=conclusao)
        r = folha.anotar("f", {"1": {"palpite": "a"}, "2": {"palpite": "b"}}, modelo="m")
        self.assertEqual(r["pontaria"]["acertos"], 2)
        self.assertEqual(folha.anotar("f", conclusao="fim")["conclusao"], "fim")

    def test_ganho_dia_ignora_leituras_quase_juntas(self):
        with patch.object(memoria.time, "time") as agora:
            for t, views in ((0, 1000), (6 * 3600, 2000), (6 * 3600 + 3, 2013)):
                agora.return_value = 1.8e9 + t
                self.guardar(v("a", views, dias=1))
        l = memoria.consultar("select ganho_dia, ganho_em_h from videos")[0]
        self.assertAlmostEqual(l["ganho_dia"], 4052, delta=5)
        self.assertEqual(l["ganho_em_h"], 6)

    def test_ganho_dia_e_nulo_com_uma_so_janela_curta(self):
        self.guardar(v("a", 1000))
        self.guardar(v("a", 1013))
        self.assertIsNone(memoria.consultar("select ganho_dia from videos")[0]["ganho_dia"])

    def test_folha_aceita_video_sem_views(self):
        self.guardar(coleta.video("instagram", "x", "ana", "http://x", "oi", None))
        with patch.object(folha, "baixar_capa", return_value=Path("c.jpg")), patch.object(folha, "montar"), patch.object(memoria, "consultar", return_value=[{"id": "instagram:x"}]):
            self.assertEqual(folha.abrir("p", "")["videos"][0]["id"], "instagram:x")

    def test_apostas_iguais_no_mesmo_segundo_nao_se_apagam(self):
        self.guardar(v("a", 1))
        for chance in (0.2, 0.9):
            mundo.apostar("cresce", "select views>5 from videos", chance, 1, ["youtube:a"])
        self.assertEqual(sorted(a["chance"] for a in memoria.apostas().values()), [0.2, 0.9])

    def test_um_video_ruim_nao_derruba_a_busca(self):
        def ytdlp(*args, **_):
            return [] if args[-1].endswith("ruim") else [{"id": "bom", "extractor": "youtube", "title": "oi", "view_count": 5}]
        with patch.object(coleta, "banco", memoria.banco), patch.object(coleta, "ytdlp", ytdlp):
            r = coleta.buscar(["https://youtu.be/ruim", "https://youtu.be/bom"], 5)
        self.assertEqual(r["videos_lidos"], 1)
        self.assertTrue(r["erros"])

    def test_busca_por_tema_diz_o_que_achou_e_como_ver(self):
        pagina = [{"id": "1", "titulo": "oi", "views": 5, "idade_dias": 1, "url": "http://x", "canal": "ana"}]
        with patch.object(coleta, "banco", memoria.banco), patch.object(leitores, "pagina_tiktok", return_value=(pagina, 9)), patch.object(coleta, "canal_tiktok", return_value=[]):
            r = coleta.buscar(["pão d'água"], 5, ["tiktok"])
        self.assertEqual(r["achou_por_tema"], {"pão d'água": 1})
        self.assertEqual([l["id"] for l in memoria.consultar(r["ver_com_sql"])], ["tiktok:1"])
        self.guardar(*[v(f"y{i}", 5, dias=0.1) for i in range(40)], termo="pão d'água")  # uma rede cheia de novos não esconde a outra
        redes = [l["rede"] for l in memoria.consultar(r["ver_com_sql"])]
        self.assertEqual((redes.count("youtube"), redes.count("tiktok")), (20, 1))

    def test_rede_bloqueada_para_e_a_outra_continua(self):
        pedidos = []
        def ytdlp(*args, **_):
            pedidos.append(args[-1])
            raise RuntimeError("[youtube] x: Sign in to confirm you are not a bot")
        perfil = [coleta.video("tiktok", "1", "ana", "http://t", "oi", 1, views=5)]
        alvos = [f"https://youtu.be/{i}" for i in range(60)] + ["tiktok:ana"]
        with patch.object(coleta, "banco", memoria.banco), patch.object(coleta, "ytdlp", ytdlp), patch.object(coleta, "canal_tiktok", return_value=perfil):
            r = coleta.buscar(alvos, 10)
        self.assertEqual((r["bloqueadas"], r["videos_lidos"]), (["youtube"], 1))
        self.assertLessEqual(len(pedidos), 8)  # só os que já tinham saído juntos
        self.assertEqual(r["nao_lidos"], 60 - len(pedidos))

    def test_texto_em_branco_no_roteiro_e_como_nao_ter_texto(self):
        with tempfile.TemporaryDirectory() as d, patch.object(estudio, "sonda", return_value={"dur": 5, "l": 1, "a": 1, "audio": False}):
            (Path(d) / "a.mp4").touch()
            for vazio in ("   ", "\n"):
                self.assertEqual(estudio.planejar(Path(d), {"titulo": vazio, "cenas": [{"video": "a.mp4", "texto": vazio}]})["textos"], [])


    def test_pagina_cortada_no_meio_e_falha_de_rede(self):
        with patch.object(leitores.urllib.request, "urlopen", side_effect=http.client.IncompleteRead(b"x")), self.assertRaises(OSError):
            leitores.bytes_de("http://x")


class PerfilDoTikTok(unittest.TestCase):
    def test_traz_reacoes_e_titulo_inteiro(self):
        d = {"id": "1", "extractor": "tiktok:user", "title": "corta...", "description": "título inteiro #tag", "view_count": 9, "repost_count": 3, "save_count": 2,
             "timestamp": 1, "thumbnails": [{"url": "http://capa"}]}
        with patch.object(coleta, "ytdlp", return_value=[d]):
            l = coleta.canal_tiktok("ana")[0]
        self.assertEqual([l[c] for c in ("titulo", "shares", "saves", "capa", "autor")], ["título inteiro #tag", 3, 2, "http://capa", "ana"])

    def test_usa_a_pagina_publica_quando_o_ytdlp_falha(self):
        pagina = [{"id": "1", "titulo": "oi", "views": 5, "idade_dias": 1, "url": "http://x", "canal": "ana"}]
        with patch.object(coleta, "ytdlp", side_effect=RuntimeError("mudou")):
            with patch.object(leitores, "pagina_tiktok", return_value=(pagina, 0)):
                self.assertEqual(coleta.canal_tiktok("ana")[0]["views"], 5)
            with patch.object(leitores, "pagina_tiktok", return_value=([], 0)), self.assertRaisesRegex(RuntimeError, "mudou"):
                coleta.canal_tiktok("ana")


class LinhaDeComando(unittest.TestCase):
    def rodar(self, *args):
        saida = io.StringIO()
        with patch.object(sys, "argv", ["radar", *args]), contextlib.redirect_stdout(saida), self.assertRaises(SystemExit) as fim:
            radar.main()
        return fim.exception.code, saida.getvalue()

    def test_arquivo_que_falta_vira_erro_curto(self):
        self.assertIn("FileNotFoundError", self.rodar("sql", f"@{base.RAIZ}/nao-existe.sql")[0])

    def test_programa_que_falha_mostra_o_motivo(self):
        falha = subprocess.CalledProcessError(2, ["uv"], stderr=b"sem espaco em disco")
        with patch.object(radar.saude, "atualizar", side_effect=falha):
            self.assertIn("sem espaco em disco", self.rodar("saude", "--atualizar")[0])

    def test_sem_comando_mostra_tudo_o_que_da_para_fazer(self):
        codigo, saida = self.rodar()
        ajuda = self.rodar("--help")[1]
        comandos = ajuda[ajuda.index("{") + 1:ajuda.index("}")].split(",")
        cartao = " ".join(v for c, v in json.loads(saida).items() if c != "nunca")
        self.assertEqual(codigo, 0)
        self.assertEqual([c for c in comandos if c != "memoria" and not re.search(rf"\b{c}\b", cartao)], [])
        self.assertIn("memoria", cartao)

    def test_codigo_de_saida(self):
        for estado, codigo in (("ok", 0), ("quebrado", 1)):
            with patch.object(radar.saude, "exame", return_value=[{"fonte": "x", "estado": estado}]):
                self.assertEqual(self.rodar("saude")[0], codigo)

    def test_um_alvo_ruim_nao_derruba_o_dissect(self):
        with patch.object(radar.desmonte, "desmontar", side_effect=[KeyError("id"), {"ok": 1}]), patch.object(radar.memoria, "marcar_vistos"):
            codigo, saida = self.rodar("dissect", "http://a", "http://b")
        self.assertEqual(codigo, 0)
        self.assertIn('"ok"', saida)


class Saude(unittest.TestCase):
    def test_separa_bloqueio_quebra_e_falta_de_rede(self):
        http = lambda c: urllib.error.HTTPError("u", c, "x", {}, None)
        for falha, estado in ((http(429), "bloqueado"), (http(500), "quebrado"), (urllib.error.URLError("dns"), "sem rede"), (IndexError("x"), "quebrado"),
                              (RuntimeError("[youtube] x: Faça login para confirmar que você não é um bot"), "bloqueado")):
            def teste():
                raise falha
            with patch.dict(saude.FONTES, {"f": (teste, None, "aqui")}):
                self.assertEqual(saude.examinar("f")["estado"], estado)

    def test_atualizacao_que_falha_no_meio_devolve_a_trava(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "uv.lock").write_text("antiga")

            def roda(cmd, **_):
                if "lock" in cmd:
                    (d / "uv.lock").write_text("nova")
                elif (d / "uv.lock").read_text() == "nova":
                    raise subprocess.CalledProcessError(1, cmd, stderr=b"x")
            with patch.object(saude, "RAIZ", d), patch.object(saude, "DADOS", d), patch.object(saude, "exame", return_value=[]), patch.object(saude.subprocess, "run", roda):
                with self.assertRaises(subprocess.CalledProcessError):
                    saude.atualizar()
            self.assertEqual((d / "uv.lock").read_text(), "antiga")


if __name__ == "__main__":
    unittest.main()
