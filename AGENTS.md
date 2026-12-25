# Radar
Acha vídeos fora da curva, extrai os hooks e os aplica nos nossos vídeos. Quem opera é um agente.

- O fluxo está em `skills/radar/SKILL.md`. Leia antes de agir.
- `radar.py` é a CLI e `nucleo/` tem um módulo por etapa: agora, leitores, saude, coleta, nota, desmonte, estudio, placar.
- O código faz só o que precisa ser determinístico; interpretação fica na skill.
- Vão para o Git: `hooks/`, `nichos.json`, `placar.json`, `roteiro.json`, `ANALISE.md`, `ficha.json`. Vídeos de terceiros e `dados/` não.
- Teste: `uv run python -m unittest discover -s tests`
- Se um site mudar, siga **Conserto** na skill. `./radar saude` é quem diz se está certo.
