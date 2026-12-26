# O que sabemos

## Objetivo
Posts nossos acima do normal da nossa conta. Conta, público e tema ainda não foram informados, e não há post medido.

## O que decide (medido em 2026-12-25)
Achado em um grupo de criadores e conferido em outro que o Radar nunca tinha lido. Exames em `provas/`, estudos em `experimentos/algoritmo/`.
"Acerto" é acertar qual de dois vídeos do mesmo criador foi melhor; o acaso é 0,50. Entre parênteses, a faixa de 95%.
- **O vídeo pesa mais que a sorte.** O mesmo vídeo no TikTok e no YouTube: quem vai melhor em uma rede vai melhor na outra, 0,632 em 46
  criadores e 0,642 (0,584 a 0,697) em 99 novos. Dos que ficaram no topo no TikTok, 44% ficaram no topo no YouTube, contra 17% dos outros.
  Quase todos saíram no mesmo dia, então falta provar que esperar uma rede ajuda a decidir a outra.
- **Há um teto.** A correlação entre as redes é de 0,41 a 0,46. Se o que sobra for acaso de cada rede, um previsor perfeito que só visse o vídeo
  acertaria perto de 0,72.
- **Nada do que se copia de outro criador passou no teste.** O critério foi escrito antes: a faixa inteira acima de 0,50 em um grupo, e de novo em outro.
  - Assunto (palavras do título): 0,476 (0,445 a 0,504) e 0,498 (0,482 a 0,515), prevendo o futuro só com o passado.
  - Som: 0,501 e 0,502. Só 71 de 1.270 sons aparecem em mais de um criador, então isto quase não testa um som em alta.
  - Capa: 0,572 em 197 canais antigos, mas 0,521 (0,486 a 0,554) em 138 criadores novos. O primeiro número não se repetiu.
  - Formato, descrito às cegas pela capa: 0,554 (0,504 a 0,609) em 138 criadores e 0,525 (0,479 a 0,568) em outros 140. Ver o vídeo inteiro
    para descrever o formato ainda não foi testado. Um efeito pequeno, abaixo de uns 5 pontos, pode ter escapado.
- **O próprio assunto que funciona: ligação sim, previsão não.** Perto de um estouro (5 vezes a mediana dos 10 anteriores), os 10 vídeos seguintes do
  mesmo assunto fizeram 1,3 vez as views dos de outro assunto, nos quatro grupos. O assunto já ia melhor antes do estouro. Como previsão, um script
  deu 0,52 a 0,53, mas o exame dá 0,502 (0,485 a 0,519) e 0,509 (0,497 a 0,521), e o valor muda com a montagem do teste.
- **Em canal de comida, receita vai melhor que o resto do canal, e anúncio vai pior.** 161 canais do TikTok. No grupo que ficou guardado para conferir
  (41 canais): receita 0,615 (0,563 a 0,668, 35 canais) e anúncio 0,225 (0,127 a 0,337, 17 canais). Legendas curtas explicam parte da vantagem da receita. Entre
  receitas, doce, carne, "fácil" e duração não separam: 0,501 (0,482 a 0,519). Só a legenda foi lida. Ver `experimentos/receita_grupo_d.py`.
- **Em uma hora de medição, curtida, comentário, envio e salvamento não dizem quem vai crescer.** TikTok, vídeos de 2 a 72 h, duas leituras com 1,1 h entre
  elas. Idade e velocidade acertam 0,766 (0,700 a 0,824) em 65 criadores e 0,807 (0,734 a 0,874) em 70 novos; com as reações, 0,740 e 0,787.
  Quase todo o acerto é a idade: vídeo novo cresce mais em proporção. Isto mede a hora seguinte, não onde o vídeo chega.
- **Taxa de curtida, comentário, envio ou salvamento no TikTok não diz como o vídeo vai no YouTube** quando as views são parecidas (571 pares).
- **Duração não separa** (0,501 e 0,518).
- **Em canal de futebol, a forma do gancho na legenda não diz qual vídeo vai melhor.** 176 canais, 7.621 vídeos: ter "POV" acerta 0,507 (0,502 a 0,513),
  pergunta 0,502 e abrir com "E se" 0,501. Só a legenda foi lida, não o texto na tela. Ver `provas/futebol_*.py`. Medido em 2026-12-25.

## Crenças
- **Texto fixo que nomeia a situação não separa estouro de vídeo comum.** Somando duas folhas, estava em 10 de 35 estouros e em 11
  de 35 comuns dos mesmos canais (`1225-012228` e `1225-013748`; a segunda comparou vídeos vizinhos no canal). Antes era tido
  como padrão, porque só vencedores tinham sido olhados.
- **Olhar capa e título e palpitar não funciona.** `claude-opus-5-6` acertou 43 de 80 só com o título e 40 de 80 com a capa, um par por
  canal (`1225-021000`, `1225-021100`). O 42 de 70 das primeiras folhas era sorte.
- **Ver o vídeo inteiro ajuda um pouco.** Quadros e falas, sem som: 12 de 18 pares e depois 27 de 43 em canais novos. Somados, 39 de 61
  (64%, p = 0,02; `1225-015839`, `1225-022300`). Só um modelo testado.
- **O título e a idade do vídeo quase não separam.** 53,5% (50,7 a 56,4) e 52,8% (49,3 a 56,2), sem repetição em criadores novos. Ver `provas/`.
- **O mesmo título postado de novo quase nunca repete o estouro.** De 28 pares do mesmo canal em que um passou de 4 vezes a mediana, o outro
  passou em 7; vídeos vizinhos sugeriam 4 (p = 0,08). Em 120 pares, a diferença entre as duas versões foi de 2,1 vezes, contra 2,3 entre
  vídeos quaisquer à mesma distância. Título igual não garante vídeo igual, então isto não mede a sorte pura. Medido em 2026-12-25.
- **Em futebol, ver o vídeo inteiro acertou 12 de 16** (`1225-220724`, `claude-sonnet-5-6`, 6 de 8 pares; chutando, sairia assim em 14% das vezes).
- **Estouro é raro.** Entre 7.489 Shorts conhecidos, fora os mais novos de cada canal, 12% passam de 5 vezes o normal do canal e 27% passam de 2. A
  amostra nasce de buscas, então deve ser otimista.
- **Os comentários contam o que a capa esconde.** Em `youtube:EgIbnn1rwG8`, 2.146 vezes a mediana do canal, os mais votados falam da
  voz de desenho animado, e não da receita. É um caso só.

## O que outros mediram
- Um modelo da Meta que entende o vídeo vale no máximo uma hora de reação real do público; depois disso o comportamento domina (arXiv 2612.14174).
- Cada vídeo novo recebe um lote inicial de views, e a resposta rápida a esse lote decide se vem mais (Snap, arXiv 2608.29430).
- Em 420 canais do YouTube, 36 medidas de capa, fala e texto explicaram 1,1% da diferença entre vídeos do mesmo canal. O primeiro estouro subiu os
  vídeos seguintes em 164%, e só repetir o assunto rendeu; repetir o visual, não (arXiv 2609.32925). Aqui a subida depois do estouro foi de 1,2 a 1,4 vez.
- No X, o código publicado soma peso vezes a chance prevista de cada ação: copiar o link 20, citar 7, responder 5, enviar por DM 5, seguir 4, curtir 0,7,
  "não tenho interesse" -61,8, denunciar -234. Os pesos multiplicam chances previstas por pessoa, não contagens (xai-org/x-algorithm, 2026-12-24).
- Pessoas deram nota maior a sessões com conteúdo diferente do seu histórico; prever se alguém assiste ou passa parou em 70% (arXiv 2503.20030).
- Mesmo autor e mesmo assunto, só muda o texto: uma pessoa acerta 61%, a maioria de um grupo 73%, um modelo treinado 66% (arXiv 1405.1438).
- Prever cascatas no Twitter com todos os dados explicou menos da metade da variação; o limite parece real (arXiv 1602.01013).
- Em memes, só o conteúdo para num teto baixo. As primeiras horas mudam tudo: 0,43 com 30 minutos e 0,80 com 7 horas, em PR AUC (arXiv 2510.05761).
- Em Shorts, juntar o que o mundo discute na hora do post, com treino, levou a correlação de 0,45 para 0,61; jogar a web crua no modelo piorou (arXiv 2605.18653).
- Modelo que também ouve foi melhor que o que só vê, 0,69 contra 0,67 (arXiv 2508.02516).
- Repetir o mesmo modelo soma pouco; modelos diferentes erram em lugares diferentes (arXiv 2606.29661).
- No ARC-AGI-3, a Tufa Labs venceu com um ambiente simples em que o agente escreve, se quiser, um modelo do mundo em código, e o ambiente confere cada
  previsão. Obrigar a escrever custou 3,5 pontos. Pedir reflexão ou auditoria não teve efeito medido (tufalabs.github.io/arc-writeups).
- Ideias que o próprio agente anotou pioraram o resultado: 76 fases contra 90 (arXiv 2612.08999). Lição escrita aqui só vale com placar.

## Nosso material
Os clipes em `meus-videos/futswap/` vêm do site do FutSwap: 15 cenas de 5 s, 480x872, sem áudio, geradas pelo próprio produto.
Mostram escudos e marcas de terceiros.

## Ideias sem teste
- O começo do vídeo diz onde ele chega em uma semana? O pulso guarda as leituras; falta tempo para responder.
- Postar em uma rede, esperar um dia e só então decidir a outra.
- Dizer o preço na receita ("sobremesa de R$ 20"): 0,618 (0,530 a 0,706) em 15 canais, mas foi uma entre 16 características olhadas.
- Falas e o que o mundo está buscando na hora do post, como colunas de um previsor.
- Cena comum que vira lance de futebol no corte: `youtube:8sz_s3wR5z8`, `youtube:KgwnOsOKb7c` (um canal só).
- Imagem do fato parada no topo e reação embaixo: `tiktok:7721477541990501633` (um canal só).
