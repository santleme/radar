import json, sys, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nucleo import agora, base, coleta, desmonte, estudio, leitores, placar
from nucleo.nota import padroes, pontuar, ritmo


def v(id, views, idade, **k):
    return {"id": id, "views": views, "idade": idade, "seguidores": None, "shares": None, "saves": None, **k}


class Nota(unittest.TestCase):
    def test_compara_com_mesma_idade(self):
        novos = [v(f"n{i}", 100, 1) for i in range(5)]
        velhos = [v(f"v{i}", 10000, 60) for i in range(10)]
        alvo = v("x", 500, 1)
        pontuar(alvo, novos + velhos + [alvo])
        self.assertEqual((alvo["lift"], alvo["base"]), (5.0, "mesma idade"))

    def test_nao_entra_na_propria_mediana(self):
        alvo = v("x", 900, 10)
        pontuar(alvo, [alvo] + [v(f"o{i}", 100, 10) for i in range(3)])
        self.assertEqual((alvo["lift"], alvo["confianca"]), (9.0, "baixa"))

    def test_sem_amostra_nao_inventa_nota(self):
        alvo = v("x", 900, 10)
        pontuar(alvo, [alvo, v("o", 1, 10)])
        self.assertIsNone(alvo["lift"])

    def test_ritmo_mostra_aceleracao(self):
        dia = 86400
        atual = {"em": 10 * dia, "views": 3000, "idade": 10}
        self.assertEqual(ritmo([(9 * dia, 2000), (10 * dia, 3000)], atual), 3.33)
        self.assertIsNone(ritmo([(10 * dia, 3000)], atual))

    def test_mesma_pessoa_em_duas_redes_vale_um_voto(self):
        def canal(rede, autor):
            return [{"plataforma": rede, "autor": autor, "titulo": t, "lift": l, "idade": 9, "duracao": 90, "views": 1}
                    for t, l in (("pov a", 4), ("pov b", 4), ("c", 1), ("d", 1))]
        vs = canal("tiktok", "ana") + canal("youtube", "Ana") + canal("youtube", "bia") + canal("youtube", "caio")
        self.assertEqual(next(p for p in padroes(vs) if "POV" in p["padrao"])["criadores_a_favor"], "3/3")


class Agora(unittest.TestCase):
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
        vazio = {"lidos": 0, "notados": []}
        with patch.object(leitores, "pagina_tiktok", return_value=([{"id": "1"}], 5)):
            self.assertFalse(agora.quebrou("tiktok", vazio))
        with patch.object(leitores, "pagina_tiktok", side_effect=leitores.Mudou("x")):
            self.assertTrue(agora.quebrou("tiktok", vazio))

    def test_hashtag_sem_espaco_nem_acento(self):
        self.assertEqual(agora.hashtags("São João")[:2], ["sãojoão", "saojoao"])

    def test_nota_ignora_os_tres_mais_novos(self):
        canal = [{"id": f"n{i}", "views": 1} for i in range(3)] + [{"id": f"v{i}", "views": 100} for i in range(10)]
        self.assertEqual(agora.notar({"id": "x", "views": 500}, canal), {"lift": 5.0, "amostra": 10, "confianca": "alta"})


class Coleta(unittest.TestCase):
    def test_entende_links(self):
        self.assertEqual(coleta.endereco("https://www.tiktok.com/@a.b_c/video/123"), "tiktok:a.b_c")
        self.assertEqual(coleta.endereco("https://www.youtube.com/@CazeTV/shorts"), "youtube:CazeTV")
        with self.assertRaises(RuntimeError):
            coleta.endereco("https://exemplo.com/x")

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

    def test_avisa_texto_rapido_e_comeco_mudo(self):
        p = self.planejar({"cenas": [{"video": "x.mp4", "ate": 5}, {"video": "x.mp4", "ate": 1, "texto": "texto longo demais para um segundo só"}]})
        self.assertIn("precisa de", p["avisos"][0])
        self.assertIn("primeiro quadro", p["avisos"][1])


class Placar(unittest.TestCase):
    def test_veredito_exige_tres_posts(self):
        def posts(n, lift):
            return {f"u{i}": {"hook": "h", "lift": lift} for i in range(n)}
        self.assertEqual(placar.resumir(posts(2, 9))[0]["veredito"], "poucos posts")
        self.assertEqual(placar.resumir(posts(3, 2))[0]["veredito"], "repetir")
        self.assertEqual(placar.resumir(posts(3, 0.5))[0]["veredito"], "largar")

    def test_registrar_duas_vezes_nao_duplica(self):
        with tempfile.TemporaryDirectory() as d, patch.object(placar, "ARQ", Path(d) / "p.json"), patch.object(placar, "PRODUCOES", Path(d)):
            (Path(d) / "x").mkdir()
            (Path(d) / "x/roteiro.json").write_text('{"hook": "h", "versoes": {"a": {}}}')
            placar.registrar("x/a", "http://u")
            placar.registrar("x/a", "http://u", 50)
            self.assertEqual([p["views"] for p in json.loads((Path(d) / "p.json").read_text()).values()], [50])
            with self.assertRaises(RuntimeError):
                placar.registrar("x/z", "http://u")


if __name__ == "__main__":
    unittest.main()
