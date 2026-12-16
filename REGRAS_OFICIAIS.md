# Regras oficiais — RPG das Runas

## 1. Identidade

O nome do personagem é o nome da classe. O jogo é um Match-3 textual publicado como HTML estático.

## 2. Classes e atributos

São 50 classes e cinco atributos:

- FOR: dano físico e runas A.
- AGI: redução de dano recebido.
- VIG: HP máximo e escudo.
- INT: dano mágico.
- ESP: cura.

Agricultor, Herbalista, Coletor, Pastor, Comerciante e Lenhador recebem 6 pontos; Caçador, Guerreiro, Escudeiro, Arqueiro, Lanceiro, Espadachim, Duelista, Guardião, Cavaleiro, Bárbaro, Monge, Druida, Vigia e Paladino recebem 4; Mago, Clérigo, Bardo, Xamã, Alquimista, Ilusionista, Runista, Oráculo, Assassino e Sábio recebem 3; as demais classes recebem 5.

Todos os pontos livres devem ser distribuídos antes de começar.

## 3. Fórmulas

- HP máximo = 12 + (2 x VIG).
- Poder da arma inicial = 1 + (FOR-base // 4).
- Dano A = 2 + (FOR // 4) + poder da arma.
- Escudo D = 2 + (VIG // 3).
- Cura V = 2 + (ESP // 3).
- Mana M = +34 pontos percentuais por trio, limitada a 100%.
- Golpe de Mana = dano A + 1 + (INT // 5).
- Dano bruto = máximo entre 1 e (ataque inimigo - AGI // 7).

HP, escudo e mana respeitam os limites definidos.

## 4. Tabuleiro

O tutorial usa tabuleiro 4x4 com runas A (Ataque), D (Defesa), V (Vitalidade/cura) e M (Mana). Selecione uma casa pelo controle nativo de teclado para mostrar somente o compasso daquela peça: `^` (cima), `<` (esquerda), `>` (direita) e `v` (baixo). As quatro posições permanecem fixas; direções fora do tabuleiro ficam desativadas e sem link. Uma combinação válida contém pelo menos três símbolos iguais. Resultados válidos aparecem no próximo estado; uma troca inválida mantém o mesmo tabuleiro e estado de combate, mostrando a mensagem de erro junto ao tabuleiro. Os controles usam rádios nativos com CSS `:checked`; a mensagem usa a âncora CSS `:target`. Não há `<details>`, `<summary>` ou JavaScript. O suporte visual deve ser confirmado em navegadores antigos e no aparelho-clone.

Os seis estados pré-calculados usam as runas A, D, V, M, M e M, apresentados um turno por página. Cada formação oferece uma troca vencedora; outras trocas permanecem no mesmo estado sem penalidade. Após cada trio válido, o inimigo contra-ataca enquanto estiver vivo.

A runa especial * está planejada, mas não aparece nos tabuleiros ativos desta edição.

### Campanha dinâmica experimental

O servidor Python separado inicia uma sessão com tabuleiro gerado sem trios prontos e com ao menos três trocas possíveis de dois tipos. As batalhas começam em 4x4; o tabuleiro cresce para 5x5 após 15 vitórias e 6x6 após 35. A runa `*` pode ser trocada por A, D, V ou M; combinações, gravidade, reposição e cascatas são resolvidas antes de uma única resposta inimiga. A casa compartilhada por linhas cruzadas conta uma vez por runa. O escudo é consumido ou descartado após a próxima resposta. Se restarem menos de três trocas ou menos de dois tipos combináveis, um novo tabuleiro é gerado sem penalidade adicional.

Após vitórias, a campanha concede XP e moedas, dá dois pontos de atributo por nível e mantém o progresso na sessão. HP e recompensas sobem a cada três vitórias; o ataque aumenta a cada nove. A região muda a cada cinco vitórias, mas ainda não possui regras ou encontros exclusivos. A cada transição há 30% de chance de mercador, sem visitas consecutivas. O mercador vende duas armas/ferramentas e uma relíquia aleatórias; o custo é descontado imediatamente e duplicatas não podem ser compradas.

O catálogo tem 20 variações de arma/ferramenta por classe (1.000 no total), com modificadores numéricos, e 50 relíquias com efeitos para ataque, HP, escudo, cura, mana, defesa, dano especial ou moedas. As variações ainda derivam do equipamento inicial, não de 20 categorias independentes. Uma relíquia fica equipada por vez. Cada classe tem 15 habilidades desbloqueadas por nível; seus efeitos podem causar dano, curar, conceder escudo, foco ou esquiva, e enfraquecer ou atordoar o inimigo. Chefes podem aparecer a partir da quinta vitória. As 150 criaturas e 50 chefes têm fichas geradas com atributos, região, recompensas e um de seis comportamentos (ataque direto ou cinco efeitos especiais), não mecânicas exclusivas por indivíduo.

É conteúdo experimental local, separado do tutorial estático. Nomes, descrições e fichas são em parte derivados dos catálogos e de modelos compartilhados; as criaturas não têm 200 comportamentos exclusivos, e as habilidades ainda não são todas escritas individualmente para cada classe.

## Música

A página `musica.html` oferece um player HTML nativo com controles e repetição (`loop`). A reprodução começa somente por ação do jogador e termina ao navegar para outra página; HTML estático não mantém áudio entre documentos.

## 5. Conteúdo ativo e catálogos

O tutorial estático continua usando as seis páginas pré-calculadas e o inimigo Rato de Cinzas. Seu bestiário, mercador, relíquias, qualidades de arma e habilidades são demonstrações estáticas; não alteram inventário nem persistem progresso. Golpe de Mana é a única habilidade acionável no tutorial e exige mana cheia.

Na campanha experimental, os catálogos são usados para gerar encontros, equipamentos, habilidades e fichas de combate. Os dados mecânicos funcionam, mas conteúdo e comportamento ainda dependem de fórmulas e arquétipos compartilhados, e as regiões são progressão visual, não mapas com regras próprias.

## 6. Progressão

A curva de XP catalogada é `XP(L) = 5 x (L - 1) x (L + 2)`. Os níveis de referência para habilidades são 1, 2, 4, 6, 8, 10, 13, 16, 20, 24, 28, 32, 36, 40 e 45. Na campanha dinâmica, XP, nível, pontos de atributo e moedas são mantidos apenas durante a sessão do processo.

## 7. Limites de publicação e teste

O tutorial publicado é HTML estático gerado com Python; não contém JavaScript e não executa Python no navegador. GitHub Pages não hospeda o servidor da campanha. O serviço WSGI/Waitress está implantado no Render, cujo painel informa estado Live, em https://rpg-das-runas-taistaispersinato28-max.onrender.com. O plano gratuito pode suspender o processo após inatividade; sessões ficam apenas na memória, expiram após 30 minutos e são perdidas quando o processo reinicia.

O workflow do Pages usa essa URL HTTPS por padrão; `GAME_URL` pode substituí-la se o endereço do serviço mudar. A checagem pública de `/health` não pôde ser concluída deste ambiente por falha de resolução DNS. A compatibilidade visual foi pensada para HTML e formulários nativos, mas o teste no aparelho-clone/B40 e a validação em Android ainda estão pendentes.
