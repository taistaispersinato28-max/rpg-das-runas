# RPG das Runas

RPG textual Match-3 sem Java ou JavaScript no navegador. O projeto gera HTML estático e links que podem ser publicados pelo GitHub Pages.

## Publicar o tutorial estático

1. Envie todos os arquivos para a raiz de um repositório GitHub.
2. Use a branch `main`.
3. Em **Settings > Pages**, escolha **GitHub Actions** como fonte.
4. O fluxo `.github/workflows/deploy.yml` executa `python gerar.py`, `python verificar.py` e publica `_site`.
5. O workflow fornece ao gerador a URL HTTPS atual da campanha Render. Se o serviço mudar de endereço, defina a variável de repositório `GAME_URL` para substituir esse padrão e execute novamente o workflow do Pages. O menu só aponta para a campanha dinâmica quando recebe uma URL HTTPS válida.

## Testar localmente

```bash
python gerar.py
python verificar.py
python -m unittest -v test_jogo
python -m pip install -r requirements.txt
python servidor.py
```

O conteúdo publicado não usa JavaScript, cookies, armazenamento local ou recursos externos.

## Campanha dinâmica no Render

**Campanha:** https://rpg-das-runas-taistaispersinato28-max.onrender.com

O serviço `rpg-das-runas-taistaispersinato28-max`, definido em `render.yaml`, foi criado no Render e o painel informa estado **Live**. A aplicação usa Waitress como servidor WSGI, lê a porta fornecida pelo ambiente e expõe `/health` para a verificação de saúde. O navegador continua usando somente formulários HTML; Python processa as ações no servidor.

O plano gratuito do Render, conforme a documentação consultada em 16/12/2026, não exige cartão, oferece 750 horas de instância por workspace/mês e suspende o serviço após 15 minutos sem tráfego. Isso pode mudar conforme os termos do provedor. Quando a instância suspende, reinicia ou perde seu processo, as partidas em memória são perdidas; não há disco persistente nem save permanente. Um plano pago pode ser necessário para disponibilidade contínua.

O workflow do Pages usa a URL acima por padrão e aceita `GAME_URL` como substituição caso o serviço mude. Uma URL ausente ou inválida mantém apenas o tutorial, com aviso. O verificador confere o destino do botão e o tutorial separado; após o deploy, um teste público tenta abrir o portal e `/health`, selecionar uma classe com `Content-Type` vazio, criar uma ficha, confirmar os retratos de batalha e fazer jogadas válida e inválida. Consulte o resultado do trabalho `public-check` no Actions: uma publicação bem-sucedida, por si só, não confirma que a campanha respondeu.

Para executar localmente, instale os requisitos e abra `http://127.0.0.1:8000/`. A página **Configurações** traz o player de música nativo, sem autoplay; a partida também oferece um link direto para a trilha. É possível escolher uma das 50 classes, distribuir todos os pontos e iniciar uma sessão temporária. Nas batalhas dinâmicas, a classe escolhida mantém seu retrato ASCII durante a sessão, separado do retrato correspondente à criatura ou chefe atual. As primeiras batalhas começam em 4x4; o tabuleiro passa a 5x5 após 15 vitórias e 6x6 após 35. Cada tabuleiro começa sem trios e oferece pelo menos três trocas possíveis de dois tipos; se após uma jogada não houver essa variedade, ele é renovado sem ataque adicional. A runa `*` pode ser associada a A, D, V ou M ao ser trocada; combinações, gravidade, reposição e cascatas são resolvidas antes de uma única resposta inimiga. Cada região também exibe uma breve descrição e uma cena ASCII.

O catálogo dinâmico gera fichas de combate para as 150 criaturas e 50 chefes, com região, nível, HP, ataque, defesa, recompensa e um de seis comportamentos inimigos (ataque direto ou cinco efeitos especiais). Chefes podem aparecer a partir da quinta vitória. O mercador aparece com 30% de chance entre batalhas, sem visitas seguidas, e oferece duas armas/ferramentas e uma relíquia aleatórias. Há 20 variações de arma/ferramenta por classe (1.000 no total), com efeitos numéricos distintos, e 50 relíquias com efeitos funcionais; armas de outras classes podem ser compradas, mas não equipadas. As variações ainda derivam de um único equipamento inicial por classe, não são 20 categorias de equipamento independentes. Cada classe tem 15 habilidades desbloqueadas por nível, com efeitos de combate como dano, cura, escudo, foco, enfraquecimento, atordoamento, esquiva e bônus de moedas. XP, níveis, pontos de atributo, moedas, equipamento e habilidade equipada alteram a sessão.

As fichas de criaturas, habilidades e equipamentos são geradas a partir dos catálogos existentes e de conjuntos de regras compartilhados; não são 1.200 fichas narrativas escritas individualmente. As habilidades têm 15 efeitos mecânicos distintos por classe, mas ainda usam nomes/descrições parcialmente derivados de modelos. Os inimigos usam cinco arquétipos de habilidade recorrentes, não 200 comportamentos exclusivos.

A partida existe apenas na memória do processo, expira após 30 minutos de inatividade e desaparece quando o servidor para. Fechar o navegador não encerra imediatamente a sessão. A revisão de cada formulário impede que uma página antiga repita uma ação já processada. O servidor local usa `127.0.0.1` por padrão; no Render, `HOST=0.0.0.0` e `PORT` são definidos pelo ambiente.

Para navegadores antigos, o seletor de classe mantém a mesma lista e botão, mas envia apenas o índice numérico por GET a `/choose`; os controles iniciais `+` e `-` também usam links GET para `/adjust-initial`, com valores e limites validados pelo servidor. Essas ações apenas exibem a ficha atualizada e não criam sessão. Ao iniciar, valores ausentes ou vazios contam como zero; erros mantêm a classe e os valores válidos visíveis, com mensagem sobre pontos faltantes ou excedidos. O jogador pode distribuir o saldo antes de começar ou escolher explicitamente **COMEÇAR E GUARDAR PONTOS RESTANTES**; os pontos guardados aparecem na batalha e podem ser gastos depois de uma vitória, conforme a regra atual de alocação. Os demais formulários de campanha continuam em POST. O servidor aceita POST URL-encoded (inclusive sem `Content-Type`) e `text/plain` com pares ou um campo por linha (LF/CRLF), usando parsers próprios e lista estrita de campos; multipart continua rejeitado. Em falhas, o log inclui método, rota, Content-Type, tamanho, User-Agent, tipo de corpo e motivo resumido, sem registrar corpo ou tokens. O Content-Type real enviado pelo B40 continua desconhecido.

O tutorial do GitHub Pages e a campanha Python são aplicativos distintos. GitHub Pages não executa Python; a campanha fica no Render e o portal estático aponta para a URL configurada no workflow. Nesta sessão, pushes automáticos do Pages podem exigir acionamento manual do workflow em **Actions**.

**Ainda pendente ou parcial no experimento:** fichas individuais e comportamento exclusivo para cada inimigo/chefe; habilidades narrativas totalmente próprias para cada classe; ajuste de dificuldade e balanceamento por região; opções de configuração além do player de música; e revisão de segurança/configuração para hospedagem pública. Não há armaduras, como definido no relatório. A compatibilidade com Android e com o B40/clone real ainda não foi testada.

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

Os desenhos de personagens e inimigos usam ASCII, com retratos distintos para as 50 classes e os 200 encontros dinâmicos. O seletor de classes permanece inalterado. A batalha foi conferida em viewport de 240x320 em navegador moderno, sem rolagem horizontal; o navegador e o firmware do aparelho-clone ainda precisam de teste no próprio aparelho. Um navegador sem suporte ao seletor CSS `:checked` também precisa ser validado no dispositivo.

**Limites atuais do conteúdo:** só o Rato de Cinzas participa do combate tutorial, com valores simplificados pré-calculados; os outros 149 monstros e os 50 chefes são apenas nomes e desenhos no catálogo. O mercador é uma página demonstrativa com quatro ofertas fixas por classe: não aparece aleatoriamente, não processa compras e não muda saldo ou inventário. A arma-base da classe afeta o cálculo de dano; as 20 qualidades cadastradas não são equipáveis. As relíquias não são equipáveis e seus efeitos não são aplicados. Há 15 modelos genéricos de habilidade, mas somente Golpe de Mana funciona no tutorial. XP e recompensa são demonstrativos e não ficam salvos.

A trilha está disponível na página `musica.html` em um player nativo com repetição contínua. O áudio só começa quando o jogador aciona o controle e para ao navegar para outra página.

A runa `*` continua planejada e não é usada no combate ativo desta edição.
