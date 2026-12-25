import json, sqlite3, sys, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nucleo import base, coleta, desmonte, estudio, folha, leitores, memoria, mundo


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

    def test_aceita_banco_da_primeira_versao(self):
        db = sqlite3.connect(self.pasta / "radar.db")
        db.executescript("create table video(id text primary key, plataforma text, autor text, url text, titulo text, publicado real, duracao real, seguidores integer);"
                         "create table nicho_video(nicho text, video text, primary key(nicho, video)); insert into nicho_video values('bola', 'youtube:a')")
        db.close()
        self.guardar(v("a", 7))
        self.assertEqual(memoria.consultar("select termo, views from achados join videos on id=video"), [{"termo": "bola", "views": 7}])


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

    def test_recusa_o_que_ja_aconteceu(self):
        self.guardar(v("a", 900))
        with self.assertRaisesRegex(RuntimeError, "já é verdade"):
            mundo.apostar("x", "select views>500 from videos", 0.9, 1, ["youtube:a"])

    def test_registrar_duas_vezes_nao_duplica(self):
        (self.pasta / "x").mkdir()
        (self.pasta / "x/roteiro.json").write_text('{"hook": "h", "versoes": {"a": {}}}')
        mundo.registrar("x/a", "http://u")
        mundo.registrar("x/a", "http://u", 50)
        self.assertEqual([l["views"] for l in memoria.consultar(memoria.SQL_POSTS)], [50])
        with self.assertRaises(RuntimeError):
            mundo.registrar("x/z", "http://u")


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

    def test_mostra_o_ritmo_da_leitura(self):
        p = self.planejar({"cenas": [{"video": "x.mp4", "ate": 5}, {"video": "x.mp4", "ate": 1, "texto": "dez letras"}]})
        f = estudio.fatos(p)
        self.assertEqual((f["duracao"], f["cenas"][1]["entra"], f["textos"][0]["entra"]), (6.0, 5.0, 5.0))


if __name__ == "__main__":
    unittest.main()
