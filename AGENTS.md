# Radar
Olhos, memória, mãos e placar para um agente que pesquisa e produz vídeo curto. Quem opera é um agente, de qualquer modelo.

- Para usar, leia `skills/radar/SKILL.md` e rode `./radar memoria`.
- `radar.py` é a CLI. `nucleo/`: leitores (páginas), coleta (busca), memoria (SQL), folha (teste cego), mundo (posts e apostas),
  desmonte, estudio, saude.
- **O código mede, guarda, renderiza e confere. Ele não julga.** Nada de nota de corte, rótulo, veredito ou lista de padrões.
  Antes de somar uma regra, pergunte se um modelo melhor a tornaria inútil; se sim, dê a ele o dado.
- Mudou algo que o agente usa? Dê uma tarefa real a um agente sem contexto e leia onde ele tropeça. Opinião não substitui isso.
- Conhecimento vai para `SABER.md`, com a evidência. Não vai para o código nem para a skill.
- Vão para o Git: `SABER.md`, `experimentos/`, `apostas/`, `posts.json`, `roteiro.json`, `ficha.json`. Vídeos de terceiros e `dados/` não.
- Teste: `uv run python -m unittest discover -s tests`
- Se um site mudar, siga `skills/radar/CONSERTO.md`. `./radar saude` é quem diz se está certo.
