# Radar
Olhos, memória, mãos e placar para um agente de IA que pesquisa e produz vídeo curto. Roda na sua máquina, sem chave,
login ou serviço pago.

O código mede e guarda. Quem decide o que é bom é o modelo, então trocar de modelo melhora o produto sem mudar o código.
Cada modelo faz previsões que o mundo confere, e `./radar memoria` mostra quanto cada um acerta.

## Instalar
Precisa de `git`, `uv`, `node` e `ffmpeg`. O resto se instala na primeira execução.

```sh
git clone https://github.com/santleme/radar && cd radar && ./radar instalar
```

`instalar` cria atalhos para usar o Radar de qualquer pasta. Sem ele, basta abrir o agente dentro de `radar/`.

| Agente | Como encontra |
|---|---|
| Claude Code | `CLAUDE.md` e `.claude/skills/radar` |
| Codex, Cursor e outros que leem `AGENTS.md` | `AGENTS.md` e `.agents/skills/radar` |
| Qualquer outro com terminal | peça: "leia `skills/radar/SKILL.md` e siga" |

## Pedir
- "O que está viral em receita fácil esta semana?"
- "Me mostra os mais vistos de academia"
- "Desmonta o 1 e o 3"
- "Isso que você achou separa mesmo quem estoura?"
- "Aposta quais destes vão crescer até domingo"
- "Cria duas versões com os meus vídeos usando esse hook"
- "Postei a versão a, link tal. Como foi?"

## Redes
| Rede | Achar por tema | Views e nota | Baixar e desmontar |
|---|---|---|---|
| TikTok | sim, por hashtag | sim | sim |
| YouTube Shorts | sim | sim | sim |
| Instagram | não, exige login | não | sim, com o link |

## Quando um site muda
A pesquisa passa sozinha para uma reserva mais lenta e avisa. O agente roda `./radar saude`, conserta o leitor e só
termina quando os números batem com uma segunda fonte.
