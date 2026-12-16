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

- HP máximo = 12 + (2 × VIG).
- Poder da arma inicial = 1 + (FOR-base // 4).
- Dano A = 2 + (FOR // 4) + poder da arma.
- Escudo D = 2 + (VIG // 3).
- Cura H = 2 + (ESP // 3).
- Mana M = +34 pontos percentuais por trio, limitada a 100%.
- Golpe de Mana = dano A + 1 + (INT // 5).
- Dano bruto = máximo entre 1 e (ataque inimigo − AGI // 7).

HP, escudo e mana respeitam os limites definidos.

## 4. Tabuleiro

O tutorial usa tabuleiro 4×4 com runas A, D, H e M. Cada peça é selecionada antes da direção. A troca só pode ser feita com vizinho horizontal ou vertical. Uma combinação válida contém pelo menos três símbolos iguais. Trocas inválidas são desfeitas sem turno, dano ou contra-ataque.

As seis formações são A, D, H, M, M e M. Após cada trio válido, o inimigo contra-ataca enquanto estiver vivo.

## 5. Níveis

A vitória concede 20 XP e leva ao nível 2. O nível concede 2 pontos de atributo. A curva cumulativa usa `XP(L) = 5 × (L − 1) × (L + 2)`.

Cada classe possui 15 habilidades nos níveis 1, 2, 4, 6, 8, 10, 13, 16, 20, 24, 28, 32, 36, 40 e 45. Somente uma habilidade fica ativa.

## 6. Limites estáticos

GitHub Pages não executa Python no navegador e não possui JavaScript neste jogo. Não há save, sorteio real, inventário persistente, cascata física ou campanha infinita. Estados publicados são pré-calculados com Python no build. Golpe de Mana é a única habilidade ligada ao tutorial.
