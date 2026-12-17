#!/usr/bin/env python3
"""Verifica o portal e uma jogada real na campanha publicada."""
from html.parser import HTMLParser
from html import escape
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit
from urllib.request import Request, urlopen

import game_rules
import gerar
import verificar


class Forms(HTMLParser):
    def __init__(self):
        super().__init__()
        self.forms = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "form":
            self.current = {}
            self.forms.append(self.current)
        elif tag == "input" and self.current is not None and attrs.get("type") == "hidden":
            self.current[attrs["name"]] = attrs.get("value", "")

    def handle_endtag(self, tag):
        if tag == "form":
            self.current = None


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.current = [dict(attrs).get("href", ""), ""]

    def handle_data(self, data):
        if self.current is not None:
            self.current[1] += data

    def handle_endtag(self, tag):
        if tag == "a" and self.current is not None:
            self.links.append((self.current[0], self.current[1].strip()))
            self.current = None


def request(url, data=None, legacy=False, content_type=None, raw=None, allow_status=()):
    body = raw if raw is not None else (None if data is None else urlencode(data).encode("utf-8"))
    headers = {"User-Agent": "RPG-das-Runas-verificacao/1.0"}
    if legacy:
        headers["Content-Type"] = ""
    elif content_type is not None:
        headers["Content-Type"] = content_type
    req = Request(url, data=body, headers=headers)
    try:
        with urlopen(req, timeout=90) as response:
            return response.read().decode("utf-8")
    except HTTPError as error:
        if error.code in allow_status:
            return error.read().decode("utf-8")
        raise ValueError(
            f"HTTP {error.code} requested={url} final={error.geturl()} "
            f"host={urlsplit(error.geturl()).netloc} path={urlsplit(error.geturl()).path}"
        ) from error


def links_for(html):
    parser = Links()
    parser.feed(html)
    return parser.links


def link_by_text(html, text):
    return next(href for href, label in links_for(html) if label == text)


def tutorial_board(html):
    board = [None] * 16
    for href, symbol in links_for(html):
        query = parse_qs(urlsplit(href).query)
        if "position" not in query or len(symbol) != 1 or symbol not in "ADVM*":
            continue
        position = int(query["position"][0])
        if 0 <= position < len(board) and "direction" not in query:
            board[position] = symbol
    if any(symbol is None for symbol in board):
        raise ValueError("Tabuleiro do tutorial público não foi encontrado.")
    return tuple(board)


def form_for(html, action, required_field=None):
    parser = Forms()
    parser.feed(html)
    return next(
        form for form in parser.forms
        if form.get("action") == action and (
            required_field is None or required_field in form
        )
    ).copy()


def board_from(html):
    board = [None] * 36
    for href, symbol in links_for(html):
        parsed = urlsplit(href)
        query = parse_qs(parsed.query)
        symbol = symbol.strip("[]")
        if parsed.path != "/board" or len(symbol) != 1 or symbol not in "ADVM*":
            continue
        position = int(query.get("position", ["-1"])[0])
        if 0 <= position < len(board):
            board[position] = symbol
    populated = [symbol for symbol in board if symbol is not None]
    if len(populated) not in (16, 25, 36):
        raise ValueError("Tabuleiro da campanha não encontrado.")
    size = int(len(populated) ** 0.5)
    if size * size != len(populated) or any(
        symbol is None for symbol in board[:size * size]
    ):
        raise ValueError("Posições do tabuleiro público estão inconsistentes.")
    return tuple(board[:size * size])


def campaign_link(html, path, **expected):
    for href, _ in links_for(html):
        parsed = urlsplit(href)
        query = parse_qs(parsed.query)
        if parsed.path == path and all(query.get(key) == [str(value)] for key, value in expected.items()):
            return href
    raise ValueError(f"Link {path} não encontrado para {expected}.")


def battle_snapshot(html):
    state = re.search(r'<section class="notice">(.*?)</section>', html, re.DOTALL)
    turn = re.search(r"Turno (\d+)", html)
    if not state or not turn:
        raise ValueError("Estado da batalha não encontrado na página pública.")
    return board_from(html), state.group(1), turn.group(1)


def check(portal, campaign):
    html = request(portal)
    verificar.verify_index_menu(html, campaign)
    if "Escolha" not in request(urljoin(portal, "classes.html")):
        raise ValueError("Tutorial estático não respondeu como esperado.")
    if request(urljoin(campaign, "/health")).strip() != "ok":
        raise ValueError("A rota de saúde não respondeu ok.")
    if 'href="/new-game">JOGAR' not in request(campaign):
        raise ValueError("Menu da campanha não encontrado.")
    menu_html = request(campaign)
    if (
        "VERSÃO B40 / NAVEGADOR ANTIGO" not in menu_html
        or 'href="/b40-status"' not in menu_html
    ):
        raise ValueError("O acesso ao diagnóstico B40 não existe no menu.")
    b40_status = request(urljoin(campaign, "/b40-status"))
    if "Diagnóstico de compatibilidade B40" not in b40_status:
        raise ValueError("A página de diagnóstico B40 não respondeu.")
    new_game = request(urljoin(campaign, "/new-game"))
    if "Agricultor" not in new_game:
        raise ValueError("Seleção de classe não encontrada.")
    if '<form method="get" action="/choose">' not in new_game:
        raise ValueError("O seletor não usa a rota de compatibilidade.")

    root = urljoin(campaign, "/")
    for form_body, content_type in (
        (b"action=choose&class=0", ""),
        (b"action=choose\r\nclass=0\r\n", "text/plain"),
    ):
        legacy_html = request(root, raw=form_body, content_type=content_type)
        if "Classe selecionada: Agricultor" not in legacy_html:
            raise ValueError("Seleção pública com formulário legado não foi aceita.")
    html = request(urljoin(campaign, "/start?" + urlencode({
        "class": "0", "FOR": "1", "AGI": "0", "VIG": "0", "INT": "0", "ESP": "0",
    })), allow_status=(400,))
    if "Faltam 5 pontos" not in html or "COMEÇAR A AVENTURA" in html:
        raise ValueError("A ficha pública não preservou uma distribuição incompleta.")
    complete = {"class": "0", "FOR": "6", "AGI": "0", "VIG": "0", "INT": "0", "ESP": "0"}
    html = request(urljoin(campaign, "/start?" + urlencode(complete)))
    board = board_from(html)
    if len(board) != 16:
        raise ValueError("Tabuleiro inicial não encontrado.")
    grid = re.search(
        r'<table class="tabuleiro".*?</table>', html, re.DOTALL,
    )
    if not grid:
        raise ValueError("A campanha não entregou uma tabela tabuleiro HTML.")
    if (
        grid.group(0).count("<tr>") != 4
        or len(re.findall(r"<td\b", grid.group(0))) != 16
        or len(re.findall(r"<a\b", grid.group(0))) != 16
        or "<button" in grid.group(0)
    ):
        raise ValueError("A grade 4x4 da campanha não tem linhas, células e links explícitos.")
    if gerar.ascii_player(0, "Agricultor") not in html:
        raise ValueError("O retrato do Agricultor não corresponde ao tutorial.")
    if "<form" in html or 'action=inventory' not in html or 'action=skills' not in html:
        raise ValueError("A batalha não oferece navegação GET automática para as telas.")
    if "Habilidade equipada:" not in html or "Combine runas M" not in html:
        raise ValueError("A batalha não explica como carregar e usar a habilidade.")
    inventory_url = urljoin(
        campaign,
        campaign_link(html, "/b40", action="inventory"),
    )
    inventory_html = request(inventory_url)
    if "<h1>Inventário" not in inventory_html or "<form" in inventory_html:
        raise ValueError("O Inventário não abriu pela navegação GET da campanha.")
    return_url = urljoin(
        campaign,
        campaign_link(inventory_html, "/b40", action="return"),
    )
    html = request(return_url)
    skills_url = urljoin(
        campaign,
        campaign_link(html, "/b40", action="skills"),
    )
    skills_html = request(skills_url)
    if "<h1>Habilidades" not in skills_html or "<form" in skills_html:
        raise ValueError("Habilidades não abriram pela navegação GET da campanha.")
    html = request(urljoin(
        campaign,
        campaign_link(skills_html, "/b40", action="return"),
    ))
    if game_rules.match_groups(board) or not game_rules.has_playable_moves(board):
        raise ValueError("Tabuleiro inicial não é jogável.")
    if "INIMIGO: Rato de Cinzas Nv. 1" not in html:
        raise ValueError("Nome e nível do inimigo não aparecem na batalha pública.")
    if "PERSONAGEM: Agricultor Nv. 1" not in html:
        raise ValueError("Classe e nível do jogador não aparecem na batalha pública.")
    portraits = (
        f"<pre>{escape(gerar.battle_enemy_art(0, 'Rato de Cinzas'))}</pre>",
        gerar.ascii_player(0, "Agricultor"),
    )
    if any(portrait not in html for portrait in portraits):
        raise ValueError("Retrato ASCII do jogador ou do inimigo não aparece no combate público.")
    enemy_portrait = gerar.battle_enemy_art(0, "Rato de Cinzas")
    if re.search(r"\b[CB]\d{3}\b", enemy_portrait):
        raise ValueError("O retrato do inimigo contém um código interno.")
    if "<script" in html.lower():
        raise ValueError("A página pública de combate contém JavaScript.")

    classes_url = urljoin(portal, "classes.html")
    classes_html = request(classes_url)
    class_url = urljoin(classes_url, link_by_text(classes_html, "Selecionar Agricultor"))
    class_html = request(class_url)
    fiche_url = urljoin(class_url, link_by_text(class_html, "CONFIRMAR CLASSE"))
    points = 0
    while points < 6:
        fiche_html = request(fiche_url)
        next_href = next(
            href for href, label in links_for(fiche_html)
            if label == "+" and f"d-{points + 1}-0-0-0-0.html" in href
        )
        fiche_url = urljoin(fiche_url, next_href)
        points += 1
    fiche_html = request(fiche_url)
    battle_url = urljoin(fiche_url, link_by_text(fiche_html, "COMEÇAR A AVENTURA"))
    battle_html = request(battle_url)
    piece_url = next(
        urljoin(battle_url, href)
        for href, _ in links_for(battle_html)
        if urlsplit(href).path == "/tutorial"
    )
    if (
        urlsplit(piece_url).scheme != urlsplit(campaign).scheme
        or urlsplit(piece_url).netloc != urlsplit(campaign).netloc
        or urlsplit(piece_url).path != "/tutorial"
    ):
        raise ValueError(
            f"Peça do tutorial aponta para host inesperado: {piece_url} "
            f"(campanha={campaign})"
        )
    tutorial_html = request(piece_url)
    if "directions-pad" not in tutorial_html or tutorial_html.count(
        'class="direction-disabled"'
    ) != 2:
        raise ValueError(f"Seleção de peça no canto não mostrou setas corretas: {piece_url}")
    tutorial_board_state = tutorial_board(tutorial_html)
    moves = []
    for position, symbol in enumerate(tutorial_board_state):
        if symbol == game_rules.SPECIAL_RUNE:
            continue
        for direction in game_rules.MOVE_DELTAS:
            neighbor = game_rules.adjacent_position(position, direction)
            if neighbor is None or tutorial_board_state[neighbor] == game_rules.SPECIAL_RUNE:
                continue
            valid = game_rules.attempt_move(tutorial_board_state, position, direction)[1]
            moves.append((position, direction, valid))
    valid_move = next((move for move in moves if move[2]), None)
    invalid_move = next((move for move in moves if not move[2]), None)
    if valid_move is None or invalid_move is None:
        raise ValueError(f"Tutorial público não oferece setas válidas e inválidas: {piece_url}")

    def direction_url(position, direction):
        selected_href = ""
        for href, symbol in links_for(tutorial_html):
            query = parse_qs(urlsplit(href).query)
            if (
                symbol in "ADVM*"
                and query.get("position") == [str(position)]
                and "direction" not in query
            ):
                selected_href = href
                break
        if not selected_href:
            raise ValueError(f"Peça não encontrada no tutorial público: posição {position}")
        selected_html = request(urljoin(campaign, selected_href))
        return urljoin(
            campaign,
            next(
                href for href, label in links_for(selected_html)
                if label in ("^", "v", "<", ">")
                and parse_qs(urlsplit(href).query).get("direction") == [direction]
            ),
        )

    position, direction, _ = invalid_move
    invalid_url = direction_url(position, direction)
    invalid_html = request(invalid_url)
    if "Combinação inválida" not in invalid_html or "Etapa 1/6" not in invalid_html:
        raise ValueError(f"Seta inválida do tutorial não respondeu como esperado: {invalid_url}")
    position, direction, _ = valid_move
    valid_url = direction_url(position, direction)
    valid_html = request(valid_url)
    if "Combinação válida" not in valid_html or "Etapa 2/6" not in valid_html:
        raise ValueError(f"Seta válida do tutorial não avançou: {valid_url}")

    initial_battle = battle_snapshot(html)
    invalid_move = None
    for position in range(len(board)):
        if board[position] == game_rules.SPECIAL_RUNE:
            continue
        for direction in game_rules.MOVE_DELTAS:
            neighbor = game_rules.adjacent_position(position, direction)
            if (
                neighbor is not None
                and board[neighbor] != game_rules.SPECIAL_RUNE
                and not game_rules.attempt_move(board, position, direction)[1]
            ):
                invalid_move = position, direction
                break
        if invalid_move:
            break
    if invalid_move is None:
        raise ValueError("Não foi encontrada troca inválida para testar.")
    position, direction = invalid_move
    select_url = urljoin(
        campaign, campaign_link(html, "/board", position=position),
    )
    if urlsplit(select_url).netloc != urlsplit(campaign).netloc:
        raise ValueError(f"Seleção de peça saiu do host da campanha: {select_url}")
    selected_html = request(select_url)
    plain_selection = f"<b>[{board[position]}]</b>" in selected_html
    colored_selection = re.search(
        rf'<b>\[<span style="color:#[0-9a-fA-F]{{6}}">'
        rf'{re.escape(board[position])}</span>\]</b>',
        selected_html,
    )
    if (
        not (plain_selection or colored_selection)
        or "directions-pad" not in selected_html
    ):
        raise ValueError(f"Seleção da peça não mostrou a posição e as setas: {select_url}")
    if battle_snapshot(selected_html) != initial_battle:
        raise ValueError("Selecionar uma peça alterou o estado da batalha.")
    invalid_url = urljoin(
        campaign,
        campaign_link(
            selected_html, "/move", position=position, direction=direction,
        ),
    )
    invalid_html = request(invalid_url)
    if "Combinação inválida. Nenhuma peça foi movida." not in invalid_html:
        raise ValueError(f"A seta inválida pública não foi rejeitada: {invalid_url}")
    if battle_snapshot(invalid_html) != initial_battle:
        raise ValueError("A troca inválida pública alterou o tabuleiro ou o combate.")

    valid_move = None
    for position in range(len(board)):
        for direction in game_rules.MOVE_DELTAS:
            neighbor = game_rules.adjacent_position(position, direction)
            if neighbor is None:
                continue
            choices = (
                game_rules.SYMBOLS
                if game_rules.SPECIAL_RUNE in (board[position], board[neighbor])
                else (None,)
            )
            for choice in choices:
                if game_rules.attempt_move(board, position, direction, choice)[1]:
                    valid_move = position, direction, choice
                    break
            if valid_move:
                break
        if valid_move:
            break
    if valid_move is None:
        raise ValueError("Não foi encontrada troca válida para testar.")
    position, direction, wildcard_choice = valid_move
    selected_html = request(urljoin(
        campaign, campaign_link(invalid_html, "/board", position=position),
    ))
    move_params = {"position": position, "direction": direction}
    if wildcard_choice is not None:
        move_params["wildcard_choice"] = wildcard_choice
    valid_url = urljoin(campaign, campaign_link(selected_html, "/move", **move_params))
    valid_html = request(valid_url)
    if "Combinação válida" not in valid_html:
        raise ValueError(f"A seta válida pública não foi aceita: {valid_url}")
    if int(re.search(r"Turno (\d+)", valid_html).group(1)) != int(initial_battle[2]) + 1:
        raise ValueError("A jogada válida não consumiu exatamente um turno.")


def main():
    if len(sys.argv) != 3:
        raise SystemExit("Uso: python verificar_publico.py URL_DO_PORTAL URL_DA_CAMPANHA")
    for attempt in range(6):
        try:
            check(sys.argv[1], sys.argv[2])
            print("Portal, tutorial, /health, navegação GET da campanha, inventário, habilidades, ficha, retratos, seleção GET sem custo, troca inválida sem penalidade e jogada válida: OK")
            return
        except (URLError, TimeoutError, ValueError, StopIteration) as error:
            if attempt == 5:
                raise SystemExit(f"Verificação pública falhou: {type(error).__name__}: {error}")
            print(f"Tentativa {attempt + 1} sem sucesso; aguardando disponibilidade.")
            time.sleep(15)


if __name__ == "__main__":
    main()
