# RPG das Runas

RPG textual Match-3 sem Java ou JavaScript no navegador. O projeto gera HTML estático e links que podem ser publicados pelo GitHub Pages.

## Publicar o tutorial estático

1. Envie todos os arquivos para a raiz de um repositório GitHub.
2. Use a branch `main`.
3. Em **Settings > Pages**, escolha **GitHub Actions** como fonte.
4. O fluxo `.github/workflows/deploy.yml` executa `python gerar.py`, `python verificar.py` e publica `_site`.
5. Até configurar `GAME_URL`, o botão principal identifica a experiência como tutorial estático. Depois de criar o servidor dinâmico, defina a variável de repositório `GAME_URL` com a URL HTTPS exata do serviço e execute novamente o workflow do Pages. O menu só aponta para a campanha dinâmica quando recebe uma URL HTTPS válida.

## Testar localmente

```bash
python gerar.py
python verificar.py
python -m unittest -v test_jogo
python -m pip install -r requirements.txt
python servidor.py
```

O conteúdo publicado não usa JavaScript, cookies, armazenamento local ou recursos externos.

## Publicar a campanha dinâmica no Render

[Preparar a campanha dinâmica no Render](https://render.com/deploy?repo=https://github.com/taistaispersinato28-max/rpg-das-runas)

O botão cria, na conta Render do usuário, o serviço definido em `render.yaml`. A aplicação usa Waitress como servidor WSGI, lê a porta fornecida pelo ambiente e expõe `/health` para a verificação de saúde. O navegador continua usando somente formulários HTML; Python processa as ações no servidor.

O plano gratuito do Render, conforme a documentação consultada em 16/12/2026, não exige cartão, oferece 750 horas de instância por workspace/mês e suspende o serviço após 15 minutos sem tráfego. Isso pode mudar conforme os termos do provedor. Quando a instância suspende, reinicia ou perde seu processo, as partidas em memória são perdidas; não há disco persistente nem save permanente. Um plano pago pode ser necessário para disponibilidade contínua.

**A criação do serviço exige que o proprietário entre no Render e aprove a implantação.** O endereço `*.onrender.com` só passa a existir depois dessa etapa; não invente nem use uma URL antes de o Render mostrá-la. Após a implantação, copie a URL HTTPS do serviço para **Settings > Secrets and variables > Actions > Variables**, com o nome `GAME_URL`, e execute o workflow `Build and deploy RPG das Runas`. A página inicial do Pages passará a abrir a campanha dinâmica e manterá uma opção separada para o tutorial. Sem essa variável, o site identifica honestamente o tutorial e não aponta para `localhost` ou para uma hospedagem inexistente.

Para executar localmente, instale os requisitos e abra `http://127.0.0.1:8000/`. O menu oferece a criação de ficha, configurações informativas e o player de música local. É possível escolher uma das 50 classes, distribuir todos os pontos e iniciar uma sessão temporária. As primeiras batalhas começam em 4x4; o tabuleiro passa a 5x5 após 15 vitórias e 6x6 após 35. Cada tabuleiro começa sem trios e oferece pelo menos três trocas possíveis. A runa `*` pode ser associada a A, D, V ou M ao ser trocada; combinações, gravidade, reposição e cascatas são resolvidas antes de uma única resposta inimiga.

O catálogo dinâmico gera fichas de combate para as 150 criaturas e 50 chefes, com região, nível, HP, ataque, defesa, recompensa e um de seis comportamentos inimigos (ataque direto ou cinco efeitos especiais). Chefes podem aparecer a partir da quinta vitória. O mercador aparece com 30% de chance entre batalhas, sem visitas seguidas, e oferece duas armas/ferramentas e uma relíquia aleatórias. Há 20 variações de arma/ferramenta por classe (1.000 no total), com efeitos numéricos distintos, e 50 relíquias com efeitos funcionais; armas de outras classes podem ser compradas, mas não equipadas. As variações ainda derivam de um único equipamento inicial por classe, não são 20 categorias de equipamento independentes. Cada classe tem 15 habilidades desbloqueadas por nível, com efeitos de combate como dano, cura, escudo, foco, enfraquecimento, atordoamento, esquiva e bônus de moedas. XP, níveis, pontos de atributo, moedas, equipamento e habilidade equipada alteram a sessão.

As fichas de criaturas, habilidades e equipamentos são geradas a partir dos catálogos existentes e de conjuntos de regras compartilhados; não são 1.200 fichas narrativas escritas individualmente. As habilidades têm 15 efeitos mecânicos distintos por classe, mas ainda usam nomes/descrições parcialmente derivados de modelos. Os inimigos usam cinco arquétipos de habilidade recorrentes, não 200 comportamentos exclusivos.

A partida existe apenas na memória do processo, expira após 30 minutos de inatividade e desaparece quando o servidor para. Fechar o navegador não encerra imediatamente a sessão. A revisão de cada formulário impede que uma página antiga repita uma ação já processada. O servidor local usa `127.0.0.1` por padrão; no Render, `HOST=0.0.0.0` e `PORT` são definidos pelo ambiente.

O tutorial do GitHub Pages e a campanha Python são aplicativos distintos. GitHub Pages não executa Python; o botão de implantação acima ainda exige autorização do proprietário no Render e o deploy do Pages pode exigir aprovação no GitHub Actions. Até essas etapas serem concluídas, não há URL pública confirmada para a campanha.

**Ainda pendente ou parcial no experimento:** fichas individuais e comportamento exclusivo para cada inimigo/chefe; habilidades narrativas totalmente próprias para cada classe; ajuste de dificuldade e balanceamento por região; configurações jogáveis; e revisão de segurança/configuração para hospedagem pública. Não há armaduras, como definido no relatório. A compatibilidade com Android e com o B40/clone real ainda não foi testada.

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
