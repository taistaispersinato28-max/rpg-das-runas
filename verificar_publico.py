#!/usr/bin/env python3
"""Verifica o portal e uma jogada real na campanha publicada."""
from html.parser import HTMLParser
from html import escape
import re
import sys
import time
from urllib.error import URLError
from urllib.parse import urlencode, urljoin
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


def request(url, data=None, legacy=False, content_type=None, raw=None):
    body = raw if raw is not None else (None if data is None else urlencode(data).encode("utf-8"))
    headers = {"User-Agent": "RPG-das-Runas-verificacao/1.0"}
    if legacy:
        headers["Content-Type"] = ""
    elif content_type is not None:
        headers["Content-Type"] = content_type
    req = Request(url, data=body, headers=headers)
    with urlopen(req, timeout=90) as response:
        return response.read().decode("utf-8")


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
    pieces = re.findall(r'name="position" value="(\d+)"[^>]*aria-label="Runa ([ADVM*]),', html)
    if len(pieces) not in (16, 25, 36):
        raise ValueError("Tabuleiro da campanha não encontrado.")
    if [int(pos) for pos, _ in pieces] != list(range(len(pieces))):
        raise ValueError("Posições do tabuleiro público estão inconsistentes.")
    return tuple(symbol for _, symbol in pieces)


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
    html = request(root, {"action": "start", "class": "0", "FOR": "1"})
    if "Faltam 5 pontos" not in html or "COMEÇAR E GUARDAR PONTOS RESTANTES" not in html:
        raise ValueError("A ficha pública não preservou uma distribuição incompleta.")
    saved_start = form_for(html, "start", "save_remaining")
    html = request(root, saved_start)
    if "Pontos de atributo guardados: 5" not in html:
        raise ValueError("A campanha pública não guardou os pontos restantes.")
    board = board_from(html)
    if len(board) != 16:
        raise ValueError("Tabuleiro inicial não encontrado.")
    if game_rules.match_groups(board) or not game_rules.has_playable_moves(board):
        raise ValueError("Tabuleiro inicial não é jogável.")
    if "INIMIGO: Rato de Cinzas Nv. 1" not in html:
        raise ValueError("Nome e nível do inimigo não aparecem na batalha pública.")
    if "PERSONAGEM: Agricultor Nv. 1" not in html:
        raise ValueError("Classe e nível do jogador não aparecem na batalha pública.")
    for portrait in (gerar.battle_enemy_art(0, "Rato de Cinzas"), gerar.battle_player_art(0)):
        if f"<pre>{escape(portrait)}</pre>" not in html:
            raise ValueError("Retrato ASCII do jogador ou do inimigo não aparece no combate público.")
    if "<script" in html.lower():
        raise ValueError("A página pública de combate contém JavaScript.")

    before_invalid = battle_snapshot(html)
    invalid_move = next(
        (
            (position, direction)
            for position in range(len(board))
            for direction in game_rules.MOVE_DELTAS
            if board[position] != game_rules.SPECIAL_RUNE
            and (neighbor := game_rules.adjacent_position(position, direction)) is not None
            and board[neighbor] != game_rules.SPECIAL_RUNE
            and not game_rules.attempt_move(board, position, direction)[1]
        ),
        None,
    )
    if invalid_move is None:
        raise ValueError("Não foi encontrada troca inválida para testar.")
    position, direction = invalid_move
    html = request(root, {**form_for(html, "select"), "position": str(position)})
    move = form_for(html, "move")
    move["direction"] = direction
    html = request(root, move)
    if "Combinação inválida. Nenhuma peça foi movida." not in html:
        raise ValueError("A troca inválida pública não foi rejeitada.")
    if battle_snapshot(html) != before_invalid:
        raise ValueError("A troca inválida pública alterou o tabuleiro ou o combate.")

    left, right, _, _ = game_rules.matching_moves(board)[0]
    html = request(root, {**form_for(html, "select"), "position": str(left)})
    move = form_for(html, "move")
    move["direction"] = "right" if right == left + 1 else "down"
    if game_rules.SPECIAL_RUNE in (board[left], board[right]):
        move["wildcard_choice"] = next(
            rune for rune in game_rules.SYMBOLS
            if game_rules.attempt_move(board, left, move["direction"], rune)[1]
        )
    elif 'name="wildcard_choice"' in html:
        move["wildcard_choice"] = "A"
    html = request(root, move)
    if "Combinação válida" not in html:
        raise ValueError("A jogada pública não foi aceita.")


def main():
    if len(sys.argv) != 3:
        raise SystemExit("Uso: python verificar_publico.py URL_DO_PORTAL URL_DA_CAMPANHA")
    for attempt in range(6):
        try:
            check(sys.argv[1], sys.argv[2])
            print("Portal, tutorial, /health, formulário legado, ficha, retratos, troca inválida sem penalidade e jogada válida: OK")
            return
        except (URLError, TimeoutError, ValueError, StopIteration) as error:
            if attempt == 5:
                raise SystemExit(f"Verificação pública falhou: {type(error).__name__}: {error}")
            print(f"Tentativa {attempt + 1} sem sucesso; aguardando disponibilidade.")
            time.sleep(15)


if __name__ == "__main__":
    main()
