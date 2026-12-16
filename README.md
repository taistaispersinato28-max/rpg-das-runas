# RPG das Runas

RPG textual Match-3 sem Java ou JavaScript no navegador. O projeto gera HTML estático e links que podem ser publicados pelo GitHub Pages.

## Publicar

1. Envie todos os arquivos para a raiz de um repositório GitHub.
2. Use a branch `main`.
3. Em **Settings > Pages**, escolha **GitHub Actions** como fonte.
4. O fluxo `.github/workflows/deploy.yml` executa `python gerar.py`, `python verificar.py` e publica `_site`.

## Testar localmente

```bash
python gerar.py
python verificar.py
```

O conteúdo publicado não usa JavaScript, cookies, armazenamento local ou recursos externos.

## Conteúdo

- 50 classes;
- 5.110 batalhas correspondentes às distribuições iniciais legais;
- 40.880 páginas de estado de combate; mensagens de troca inválida ficam no próprio turno;
- tabuleiro tutorial 4x4;
- runas A, D, V e M;
- 150 criaturas e 50 chefes cadastrados no bestiário; somente o Rato de Cinzas luta no tutorial;
- 50 relíquias catalogadas, sem efeitos ativos;
- 15 modelos genéricos de habilidade e 20 qualidades de arma catalogadas;
- vitrines demonstrativas do mercador por classe;
- música MP3/WAV e cenário GIF/PNG locais.

O tutorial é pré-calculado e mostra um tabuleiro por página. Selecione uma casa com o teclado ou navegador para abrir somente os controles daquela peça. O compasso mantém as posições `^`, `<`, `>` e `v`; direções fora do tabuleiro aparecem desativadas, sem link. Cada direção ativa troca somente com a casa vizinha. A seleção usa rádios HTML nativos com CSS `:checked`, sem `<details>` nem JavaScript. Resultados válidos aparecem no próximo estado; movimentos inválidos mostram uma mensagem junto ao tabuleiro e apontam de volta ao mesmo estado, sem alterar peças ou atributos de combate. Depois de carregar 100% de mana, é necessário escolher **USAR GOLPE DE MANA** para vencer. A navegação não conserva moedas, XP, inventário ou progresso entre páginas.

Os desenhos de personagens e inimigos usam ASCII, com iniciais e silhuetas variadas por classe. O layout prioriza telas estreitas e foi conferido a 240x320 em navegador moderno; o navegador e o firmware do aparelho-clone ainda precisam de teste no próprio aparelho. Um navegador sem suporte ao seletor CSS `:checked` também precisa ser validado no dispositivo.

**Limites atuais do conteúdo:** só o Rato de Cinzas participa do combate tutorial, com valores simplificados pré-calculados; os outros 149 monstros e os 50 chefes são apenas nomes e desenhos no catálogo. O mercador é uma página demonstrativa com quatro ofertas fixas por classe: não aparece aleatoriamente, não processa compras e não muda saldo ou inventário. A arma-base da classe afeta o cálculo de dano; as 20 qualidades cadastradas não são equipáveis. As relíquias não são equipáveis e seus efeitos não são aplicados. Há 15 modelos genéricos de habilidade, mas somente Golpe de Mana funciona no tutorial. XP e recompensa são demonstrativos e não ficam salvos.

A trilha está disponível na página `musica.html` em um player nativo com repetição contínua. O áudio só começa quando o jogador aciona o controle e para ao navegar para outra página.

A runa `*` continua planejada e não é usada no combate ativo desta edição.
