#!/usr/bin/env python3
"""Verifica o portal e uma jogada real na campanha publicada."""
from html.parser import HTMLParser
import re
import sys
import time
from urllib.error import URLError
from urllib.parse import urlencode, urljoin
from urllib.request import Request, urlopen

import game_rules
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


def request(url, data=None):
    body = None if data is None else urlencode(data).encode("utf-8")
    req = Request(url, data=body, headers={"User-Agent": "RPG-das-Runas-verificacao/1.0"})
    with urlopen(req, timeout=90) as response:
        return response.read().decode("utf-8")


def form_for(html, action):
    parser = Forms()
    parser.feed(html)
    return next(form for form in parser.forms if form.get("action") == action).copy()


def check(portal, campaign):
    html = request(portal)
    verificar.verify_index_menu(html, campaign)
    if "Escolha" not in request(urljoin(portal, "classes.html")):
        raise ValueError("Tutorial estático não respondeu como esperado.")
    if request(urljoin(campaign, "/health")).strip() != "ok":
        raise ValueError("A rota de saúde não respondeu ok.")
    if 'href="/new-game">JOGAR' not in request(campaign):
        raise ValueError("Menu da campanha não encontrado.")
    if "Agricultor" not in request(urljoin(campaign, "/new-game")):
        raise ValueError("Seleção de classe não encontrada.")

    root = urljoin(campaign, "/")
    html = request(root, {"action": "choose", "class": "0"})
    for _ in range(6):
        form = form_for(html, "adjust_initial")
        form["change"] = "FOR:1"
        html = request(root, form)
    html = request(root, form_for(html, "start"))
    pieces = re.findall(r'name="position" value="(\d+)"[^>]*aria-label="Runa ([ADVM*]),', html)
    if len(pieces) != 16 or [int(pos) for pos, _ in pieces] != list(range(16)):
        raise ValueError("Tabuleiro inicial não encontrado.")
    board = tuple(symbol for _, symbol in pieces)
    if game_rules.match_groups(board) or not game_rules.has_playable_moves(board):
        raise ValueError("Tabuleiro inicial não é jogável.")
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
            print("Portal, tutorial, /health, ficha e jogada pública: OK")
            return
        except (URLError, TimeoutError, ValueError, StopIteration) as error:
            if attempt == 5:
                raise SystemExit(f"Verificação pública falhou: {type(error).__name__}: {error}")
            print(f"Tentativa {attempt + 1} sem sucesso; aguardando disponibilidade.")
            time.sleep(15)


if __name__ == "__main__":
    main()
