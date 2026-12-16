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

## Experimento local: batalha com estado

Uma versão experimental separada usa Python no computador e apenas formulários HTML no navegador:

```bash
python -m unittest -v test_jogo
python servidor.py
```

Abra `http://127.0.0.1:8000/` no mesmo computador. É possível escolher qualquer classe, distribuir seus pontos e enfrentar três inimigos com HP e ataque diferentes. Após vencer, o jogador recebe XP e moedas, pode gastar pontos de atributo ganhos por nível e escolher a próxima batalha sem perder o estado. A cada transição há 30% de chance de aparecer um mercador, nunca em duas visitas consecutivas. Ele oferece duas armas e uma relíquia aleatórias; a compra desconta o saldo, verifica duplicatas e mantém o item no inventário. Há três níveis de arma inicial por classe (150 itens no total); armas de outra classe podem ser guardadas, mas não equipadas. As 50 relíquias têm efeitos numéricos funcionais. Dano, HP, escudo, cura, carga, defesa, Golpe de Mana e moedas de vitória consideram os efeitos equipados. Os encontros escalam em HP, ataque e recompensa após cada grupo de três vitórias; a região exibida avança a cada cinco. O tabuleiro oferece pelo menos três trocas iniciais, com pelo menos dois tipos de runa combináveis; jogadas válidas removem runas, aplicam gravidade, reposição e cascatas antes de um único contra-ataque. O escudo dura apenas até a próxima resposta inimiga; sequências com quatro ou mais runas ampliam o efeito proporcionalmente, e cruzamentos não contam a mesma casa duas vezes. Se faltar uma jogada, um novo tabuleiro é gerado.

A partida existe apenas na memória do processo, expira após 30 minutos de inatividade e desaparece quando o servidor para. Fechar o navegador não encerra imediatamente a sessão. A revisão de cada formulário impede que uma página antiga repita uma ação já processada. O servidor usa `127.0.0.1` por padrão (o endereço e a porta podem ser configurados por `HOST` e `PORT`), mas não tem persistência nem configuração de produção e **não está pronto para hospedagem pública**.

Esse experimento não substitui nem altera o tutorial estático do GitHub Pages. Para disponibilizar uma versão dinâmica aos jogadores será necessário um serviço Python próprio, com revisão de segurança, sessões temporárias e configuração de hospedagem; o GitHub Pages não executa Python. Não há servidor dinâmico publicado nem alteração no endereço existente.

**Ainda não implementados no experimento:** os demais 147 inimigos e os chefes, 20 equipamentos por classe (há somente três níveis da arma inicial), armaduras, habilidades próprias por classe, coringa, tabuleiros 5x5/6x6, encontros temáticos por região e áudio integrado. Os nomes de região são apenas progressão visual, não mapas com regras próprias. A compatibilidade com Android e com o B40/clone real ainda não foi testada.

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
