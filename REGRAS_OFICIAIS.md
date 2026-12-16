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

### Experimento local separado

O servidor experimental opcional inicia uma batalha com tabuleiro gerado sem trios prontos e com ao menos três trocas possíveis. Após uma troca válida, resolve todas as combinações, faz as peças caírem, repõe os espaços e resolve cascatas antes de uma resposta inimiga. Em cada cascata, cada runa aplica seu efeito básico multiplicado pela quantidade de casas combinadas e dividido por três, com divisão inteira; uma casa compartilhada por linhas cruzadas é contada uma vez para aquela runa. O escudo é consumido ou descartado após a próxima resposta. Se não restar nenhuma troca válida, um novo tabuleiro é gerado.

Após uma vitória, o experimento concede XP e moedas, dois pontos por nível e permite iniciar outra batalha com o estado mantido. Três criaturas participam; após cada três vitórias o HP e as recompensas sobem, e o ataque aumenta a cada nove vitórias. A região mostrada muda a cada cinco vitórias, sem ainda alterar as regras do encontro. Cada transição oferece 30% de chance de uma visita de mercador, impedindo visitas em batalhas consecutivas. O mercador vende duas armas aleatórias do catálogo de 150 armas (três níveis para cada arma inicial de classe) e uma relíquia aleatória das 50 disponíveis. Armas de outras classes podem ser compradas e guardadas, mas não equipadas. O custo é descontado imediatamente e itens duplicados não podem ser comprados.

As 50 relíquias recebem efeitos simples definidos pelos dados do projeto: ataque, HP máximo, escudo, cura, carga, redução de dano, moedas de vitória ou dano especial. Equipar uma relíquia altera os cálculos da batalha; somente uma fica equipada por vez. Ainda não há 20 equipamentos independentes por classe, armaduras, habilidades próprias por classe ou chefes ativos. A habilidade é o Golpe de Mana genérico e o coringa não está ativo. Esta versão é um teste local e não altera o tutorial estático publicado.

## Música

A página `musica.html` oferece um player HTML nativo com controles e repetição (`loop`). A reprodução começa somente por ação do jogador e termina ao navegar para outra página; HTML estático não mantém áudio entre documentos.

## 5. Conteúdo ativo e catálogos

O bestiário contém 150 nomes de criaturas e 50 nomes de chefes. Somente o Rato de Cinzas participa do tutorial; os outros 149 monstros e os 50 chefes ainda não possuem encontros jogáveis. O Rato não tem ficha individual: seu HP inicial é o dano A mais o dano de Golpe de Mana do personagem; seu ataque é `2 + (índice da classe módulo 3)`. Região, defesa e comportamento individuais não estão implementados.

O mercador é uma vitrine demonstrativa fixa com quatro ofertas por classe. Não há encontro aleatório, transação, desconto de moedas ou atualização de inventário. As 50 relíquias e 20 qualidades de arma são catálogos, sem compra ou equipamento funcional. A arma-base de cada classe é usada no cálculo de dano do tutorial; não há troca de arma.

Há 15 modelos genéricos de habilidades e 15 níveis de referência. Eles não representam 15 habilidades funcionais por classe: somente Golpe de Mana é uma ação do tutorial. A vitória exibe XP e recompensa demonstrativos, sem persistência entre páginas.

## 6. Progressão catalogada

O tutorial mostra uma recompensa demonstrativa de 20 XP, nível 2 e 2 pontos de atributo. Essa recompensa não é salva nem persiste entre páginas. A curva de XP catalogada é `XP(L) = 5 x (L - 1) x (L + 2)`.

Os níveis de referência são 1, 2, 4, 6, 8, 10, 13, 16, 20, 24, 28, 32, 36, 40 e 45. A lista contém 15 modelos genéricos de habilidade, não 15 habilidades funcionais por classe. Somente Golpe de Mana funciona no tutorial.

## 7. Limites estáticos

GitHub Pages não executa Python no navegador e não possui JavaScript neste jogo. Não há save, sorteio real, inventário persistente, cascata física ou campanha infinita. Estados publicados são pré-calculados com Python no build. Golpe de Mana é a única habilidade ligada ao tutorial e precisa ser ativada após carregar 100% de mana.
