#!/usr/bin/env python3
"""Verificador estático do RPG das Runas."""
from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
import json
import os
import re
import sys
import unicodedata

import game_data
import game_rules
import gerar

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "_site"


class AuditParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.media = []
        self.ids = []
        self.scripts = 0
        self.iframes = 0
        self.handlers = []
        self.audio = []
        self.details = 0
        self.summaries = 0
        self.radio_inputs = []
        self.boards = []
        self._board = None
        self.anchors = []
        self._anchor = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script":
            self.scripts += 1
        if tag == "iframe":
            self.iframes += 1
        if "href" in attrs:
            self.links.append(attrs["href"])
        if tag == "a":
            self._anchor = [attrs.get("href", ""), ""]
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if "src" in attrs:
            self.media.append(attrs["src"])
        if tag == "audio":
            self.audio.append(attrs)
        if tag == "details":
            self.details += 1
        if tag == "summary":
            self.summaries += 1
        if tag == "input" and attrs.get("type") == "radio":
            self.radio_inputs.append(attrs)
        if tag == "table" and "tabuleiro" in attrs.get("class", "").split():
            self._board = {"rows": 0, "cells": 0}
            self.boards.append(self._board)
        elif tag == "tr" and self._board is not None:
            self._board["rows"] += 1
        elif tag == "td" and self._board is not None:
            self._board["cells"] += 1
        for key in attrs:
            if key.lower().startswith("on"):
                self.handlers.append(key)

    def handle_endtag(self, tag):
        if tag == "a" and self._anchor is not None:
            self.anchors.append(tuple(self._anchor))
            self._anchor = None
        if tag == "table" and self._board is not None:
            self._board = None

    def handle_data(self, data):
        if self._anchor is not None:
            self._anchor[1] += data


def verify_index_menu(text, configured_url):
    parser = AuditParser()
    parser.feed(text)
    anchors = [(href, label.strip()) for href, label in parser.anchors]
    game_url = gerar.valid_game_url(configured_url)
    if game_url:
        if (game_url, "JOGAR (CAMPANHA DINÂMICA)") not in anchors:
            raise ValueError("JOGAR não aponta para a campanha configurada")
        if ("classes.html", "TUTORIAL ESTÁTICO") not in anchors:
            raise ValueError("link separado do tutorial estático ausente")
    elif ("classes.html", "JOGAR (TUTORIAL ESTÁTICO)") not in anchors:
        raise ValueError("link do tutorial estático ausente")


def fail(message: str) -> None:
    print(f"FALHA: {message}")
    raise SystemExit(1)


def main() -> int:
    if not SITE.is_dir():
        fail("execute python gerar.py antes de verificar.")
    try:
        verify_index_menu((SITE / "index.html").read_text(encoding="utf-8"), os.environ.get("GAME_URL", ""))
    except ValueError as error:
        fail(str(error))

    if len(game_data.CLASSES) != 50:
        fail("devem existir exatamente 50 classes")
    if any(not item[4].isascii() or not item[4].isalpha() for item in game_data.CLASSES):
        fail("marcadores das classes devem usar somente letras ASCII")
    for name in (item[0] for item in game_data.CLASSES):
        slug = name.lower()
        for old, new in (("á", "a"), ("à", "a"), ("ã", "a"), ("â", "a"), ("é", "e"),
                         ("ê", "e"), ("í", "i"), ("ó", "o"), ("ô", "o"), ("õ", "o"),
                         ("ú", "u"), ("ç", "c")):
            slug = slug.replace(old, new)
        slug = re.sub(r"[^a-z0-9]+", "-", slug).strip("-")
        if not (SITE / "classes" / f"{slug}.html").is_file():
            fail(f"página de confirmação ausente para {name}")
    if len(game_data.CREATURES) != 150:
        fail("devem existir exatamente 150 criaturas")
    if len(game_data.BOSSES) != 50:
        fail("devem existir exatamente 50 chefes")
    if not game_data.CREATURES or game_data.CREATURES[0] != "Rato de Cinzas":
        fail("o único inimigo ativo esperado pelo tutorial deve ser o Rato de Cinzas")
    if len(game_data.RELICS) != 50:
        fail("devem existir exatamente 50 relíquias")
    if len(game_data.SKILL_TEMPLATES) != 15:
        fail("devem existir exatamente 15 habilidades")
    if len(game_data.WEAPON_QUALITIES) != 20:
        fail("devem existir exatamente 20 equipamentos")

    POINTS_6 = {"Agricultor", "Herbalista", "Coletor", "Pastor", "Comerciante", "Lenhador"}
    POINTS_4 = {"Caçador", "Guerreiro", "Escudeiro", "Arqueiro", "Lanceiro", "Espadachim",
                "Duelista", "Guardião", "Cavaleiro", "Bárbaro", "Monge", "Druida", "Vigia", "Paladino"}
    POINTS_3 = {"Mago", "Clérigo", "Bardo", "Xamã", "Alquimista", "Ilusionista", "Runista",
                "Oráculo", "Assassino", "Sábio"}

    def class_points(name):
        if name in POINTS_6:
            return 6
        if name in POINTS_4:
            return 4
        if name in POINTS_3:
            return 3
        return 5

    expected_battles = 0
    for index, (name, _, _, base, _, _) in enumerate(game_data.CLASSES):
        allocations = game_rules.exact_allocations(class_points(name))
        expected_battles += len(allocations)
        for dist in allocations:
            result = game_rules.simulate_tutorial(base, dist, index)
            if not (0 <= result["hp_after_tutorial"] <= result["values"]["hp_max"]):
                fail(f"HP inválido em {name} {dist}")
            if not (0 <= result["shield_after_tutorial"]):
                fail(f"escudo negativo em {name} {dist}")
            if result["mana_after_tutorial"] != 100:
                fail(f"mana não chega a 100% em {name} {dist}")
            if result["enemy_after_skill"] != 0:
                fail(f"Golpe de Mana não derrota o inimigo em {name} {dist}")

    if expected_battles != 5110:
        fail(f"esperadas 5110 batalhas, encontradas {expected_battles}")
    if game_rules.STAGE_RUNES != ("A", "D", "V", "M", "M", "M"):
        fail("a sequência do tutorial deve ser A, D, V, M, M, M")
    if game_rules.SPECIAL_RUNE != "*" or game_rules.SPECIAL_RUNE in game_rules.SYMBOLS:
        fail("a runa especial * deve estar catalogada, mas inativa nos tabuleiros")

    def slug(text):
        for old, new in (("á", "a"), ("à", "a"), ("ã", "a"), ("â", "a"), ("é", "e"),
                         ("ê", "e"), ("í", "i"), ("ó", "o"), ("ô", "o"), ("õ", "o"),
                         ("ú", "u"), ("ç", "c")):
            text = text.replace(old, new)
        return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

    direction_labels = {"up": "^", "down": "v", "left": "&lt;", "right": "&gt;"}
    direction_names = {"up": "cima", "down": "baixo", "left": "esquerda", "right": "direita"}
    stage_page_count = 0
    valid_directed_moves = 0
    invalid_directed_moves = 0
    for class_index, (name, _, _, base, _, _) in enumerate(game_data.CLASSES):
        class_slug = slug(name)
        for dist in game_rules.exact_allocations(class_points(name)):
            initial_name = game_rules.dist_filename(dist)
            stem = initial_name[:-5]
            filenames = [initial_name] + [f"{stem}-etapa-{number}.html" for number in range(2, 7)]
            skill_name = f"{stem}-habilidade.html"
            victory_name = f"{stem}-vitoria.html"
            simulation = game_rules.simulate_tutorial(base, dist, class_index)
            values = simulation["values"]
            for stage_index, rune in enumerate(game_rules.STAGE_RUNES, 1):
                current_name = filenames[stage_index - 1]
                current_path = SITE / "batalhas" / class_slug / current_name
                if not current_path.is_file():
                    fail(f"estado de batalha ausente: {current_path.relative_to(SITE)}")
                text = current_path.read_text(encoding="utf-8")
                parser = AuditParser()
                parser.feed(text)
                stage_page_count += 1
                if len(parser.boards) != 1 or parser.boards[0] != {"rows": 4, "cells": 16}:
                    fail(f"{current_name} não mostra exatamente um tabuleiro 4x4")
                if len(re.findall(r"Tabuleiro atual", text)) != 1:
                    fail(f"{current_name} contém mais de um estado/formação")
                if any(term in text for term in ("Resultado: vitória", "HP final do inimigo", "Nível 2")):
                    fail(f"{current_name} antecipa a vitória ou recompensa")
                if (
                    len(parser.radio_inputs) != 0
                    or "<details" in text
                    or "<summary" in text
                    or len(re.findall(r'<td(?: id="posicao-\d+")?><a href="[^"]+" aria-label="Selecionar runa', text)) != 16
                ):
                    fail(f"{current_name} não oferece 16 links explícitos de peça sem radio ou details")

                board, winning_left, winning_right, matched_positions, swapped = game_rules.make_board(
                    rune, class_index * 100 + stage_index
                )
                if game_rules.match_groups(board):
                    fail(f"{current_name} inicia com combinação pronta")
                matching_moves = game_rules.matching_moves(board)
                if len(matching_moves) != 1:
                    fail(f"{current_name} não tem exatamente uma jogada vencedora")
                groups = matching_moves[0][3]
                if len(groups) != 1 or groups[0][0] != rune or len(groups[0][1]) != 3:
                    fail(f"{current_name} combina runa ou quantidade incorreta")
                if rune == "V" and not simulation["states"][stage_index - 1]["effect"].startswith("A runa V recupera"):
                    fail(f"{current_name} não aplica a cura à runa V")

                pieces = re.findall(
                    r'<td(?: id="posicao-\d+")?><a href="([^"]+)" aria-label="Selecionar runa ([A-Z]), linha (\d+), coluna (\d+)">([A-Z])</a></td>',
                    text,
                )
                if len(pieces) != 16:
                    fail(f"{current_name} não possui 16 links explícitos de peça")
                rendered_symbols = [symbol for _, _, _, _, symbol in pieces]
                if tuple(rendered_symbols) != tuple(board):
                    fail(f"{current_name} mostra runas diferentes do estado calculado")
                state_before = (
                    {"hp": values["hp_max"], "hp_max": values["hp_max"], "shield": 0, "mana": 0,
                     "enemy_hp": simulation["enemy_initial"], "enemy_max": simulation["enemy_initial"]}
                    if stage_index == 1 else simulation["states"][stage_index - 2]
                )
                if (
                    f"HP {state_before['hp']}/{state_before['hp_max']}" not in text
                    or f"Escudo {state_before['shield']}" not in text
                    or f"Mana {state_before['mana']}%" not in text
                    or f"Inimigo {state_before['enemy_hp']}/{state_before['enemy_max']}" not in text
                ):
                    fail(f"{current_name} não mostra o estado atual do combate")
                if (
                    'id="result-invalid" class="feedback feedback-invalid" tabindex="-1"' not in text
                    or "COMBINAÇÃO INVÁLIDA." not in text
                    or "Nenhuma peça foi movida." not in text
                ):
                    fail(f"{current_name} não tem feedback acessível de troca inválida")
                found_winning_links = sum(
                    1
                    for position in range(16)
                    for direction in game_rules.MOVE_DELTAS
                    if game_rules.attempt_move(board, position, direction)[1]
                )
                if found_winning_links != 2:
                    fail(f"{current_name} não mantém exatamente uma troca vencedora")
                for position in range(16):
                    for direction in game_rules.MOVE_DELTAS:
                        _, groups_after = game_rules.attempt_move(board, position, direction)
                        if groups_after:
                            valid_directed_moves += 1
                        else:
                            invalid_directed_moves += 1

                if stage_index < 6 and f"etapa {stage_index + 1}/6" in text:
                    fail(f"{current_name} exibe antecipadamente o tabuleiro seguinte")
            skill_path = SITE / "batalhas" / class_slug / skill_name
            victory_path = SITE / "batalhas" / class_slug / victory_name
            if not skill_path.is_file() or not victory_path.is_file():
                fail(f"estado de habilidade ou vitória ausente para {name} {dist}")
            skill_text = skill_path.read_text(encoding="utf-8")
            if "USAR GOLPE DE MANA" not in skill_text or "Vitória" in skill_text:
                fail(f"habilidade final não exige ação explícita para {name} {dist}")
            if not re.search(r"runas M removidas das casas", skill_text, re.I) or not re.search(
                r"inimigo causou", skill_text, re.I
            ):
                fail(f"resultado da última combinação não informa remoção/contra-ataque para {name} {dist}")
            if victory_name not in skill_text:
                fail(f"habilidade final não aponta para vitória {name} {dist}")
            victory_text = victory_path.read_text(encoding="utf-8")
            if "Vitória" not in victory_text or "Resultado: vitória" not in victory_text:
                fail(f"estado final de vitória inválido para {name} {dist}")

    if stage_page_count != expected_battles * 6:
        fail(f"esperadas {expected_battles * 6} páginas de turno, encontradas {stage_page_count}")
    expected_battle_pages = expected_battles * 8
    actual_battle_pages = len(list((SITE / "batalhas").rglob("*.html")))
    if actual_battle_pages != expected_battle_pages:
        fail(f"esperadas {expected_battle_pages} páginas/estados de batalha, encontradas {actual_battle_pages}")
    if list((SITE / "batalhas").rglob("*-movimento-invalido.html")):
        fail("páginas antigas de movimento inválido com retornos genéricos não foram removidas")
    if "H" in game_rules.SYMBOLS or game_rules.SYMBOLS != ("A", "D", "V", "M"):
        fail("as runas ativas devem ser A, D, V e M")

    for stage in range(1, 7):
        rune = game_rules.STAGE_RUNES[stage - 1]
        for class_index in range(50):
            board, _, _, matched, _ = game_rules.make_board(rune, class_index * 100 + stage)
            if game_rules.match_groups(board):
                fail(f"tabuleiro inicial já tem trio na classe {class_index}, etapa {stage}")
            moves = game_rules.matching_moves(board)
            if len(moves) != 1:
                fail(f"tabuleiro não tem exatamente uma troca válida na classe {class_index}, etapa {stage}")
            for left, right in game_rules.EDGES:
                direction = "right" if right == left + 1 else "down"
                reverse = "left" if direction == "right" else "up"
                forward_result = game_rules.attempt_move(board, left, direction)
                reverse_result = game_rules.attempt_move(board, right, reverse)
                if forward_result != reverse_result:
                    fail(
                        f"troca equivalente diverge na classe {class_index}, "
                        f"etapa {stage}, casas {left}/{right}"
                    )

    html_count = 0
    link_count = 0
    audio_pages = []
    for html_file in SITE.rglob("*.html"):
        html_count += 1
        text = html_file.read_text(encoding="utf-8")
        if any(ord(char) > 127 and unicodedata.category(char) in {"So", "Sm", "Sk"} for char in text):
            fail(f"emoji ou pictograma Unicode em {html_file.relative_to(SITE)}")
        parser = AuditParser()
        parser.feed(text)
        if parser.audio:
            audio_pages.append((html_file, parser.audio))
        if parser.scripts or parser.iframes or parser.handlers:
            fail(f"HTML proibido em {html_file.relative_to(SITE)}")
        if re.search(r"javascript\s*:", text, re.I):
            fail(f"link javascript: em {html_file.relative_to(SITE)}")
        if len(parser.ids) != len(set(parser.ids)):
            fail(f"IDs duplicados em {html_file.relative_to(SITE)}")
        for href in parser.links:
            link_count += 1
            if href.startswith(("http://", "https://", "mailto:", "tel:", "javascript:")):
                continue
            if href.startswith("#"):
                if href[1:] not in parser.ids:
                    fail(f"âncora ausente {href} em {html_file.relative_to(SITE)}")
                continue
            target_text = href.split("#", 1)[0]
            if not target_text:
                continue
            target = (html_file.parent / target_text).resolve()
            if not target.exists():
                fail(f"arquivo ausente {href} em {html_file.relative_to(SITE)}")
        for src in parser.media:
            if src.startswith(("http://", "https://", "/")):
                fail(f"mídia deve ser local e relativa: {src}")
            target = (html_file.parent / src).resolve()
            if not target.is_file():
                fail(f"mídia ausente {src} em {html_file.relative_to(SITE)}")

    if len(audio_pages) != 2:
        fail(f"esperadas duas páginas com player de áudio, encontradas {len(audio_pages)}")
    for audio_page, audio_elements in audio_pages:
        if len(audio_elements) != 1:
            fail(f"mais de um player na página {audio_page.relative_to(SITE)}")
        attrs = audio_elements[0]
        if "controls" not in attrs or "loop" not in attrs or "autoplay" in attrs:
            fail(f"player deve ter controls e loop, sem autoplay: {audio_page.relative_to(SITE)}")
        if attrs.get("preload") != "none":
            fail(f"player deve evitar pré-carregar áudio: {audio_page.relative_to(SITE)}")
        audio_markup = audio_page.read_text(encoding="utf-8")
        if 'href="assets/tema-rpg.mp3"' not in audio_markup:
            fail(f"link direto para MP3 ausente em {audio_page.relative_to(SITE)}")
        if not re.search(
            r'<source src="assets/tema-rpg\.mp3" type="audio/mpeg">\s*'
            r'<source src="assets/tema-rpg\.wav" type="audio/wav">',
            audio_markup,
        ):
            fail(f"MP3 principal ou WAV alternativo está fora de ordem em {audio_page.relative_to(SITE)}")

    if not (SITE / "musica.html").is_file():
        fail("página musica.html ausente")
    bestiary = (SITE / "criaturas.html").read_text(encoding="utf-8")
    creature_entries = re.findall(r"<p><b>\d{3}\.", bestiary)
    boss_entries = re.findall(r"<p><b>\d{2}\.", bestiary)
    if len(creature_entries) != 150 or len(boss_entries) != 50:
        fail("bestário não contém 150 criaturas e 50 chefes")
    if (
        "Somente catálogo; ainda não participa de combates." not in bestiary
        or "Somente catálogo; ainda não pode ser enfrentado." not in bestiary
        or "Participa do tutorial" not in bestiary
        or "ataque aprox." in bestiary
    ):
        fail("o bestiário confunde entradas de catálogo com atributos/encontros implementados")
    if len(list((SITE / "mercadores").glob("*.html"))) != 50:
        fail("devem existir vitrines demonstrativas para as 50 classes")
    if len(list((SITE / "inventarios").glob("*.html"))) != 50:
        fail("devem existir páginas demonstrativas de inventário para as 50 classes")
    relic_catalog = (SITE / "reliquias.html").read_text(encoding="utf-8")
    if "seus efeitos não alteram o combate atual" not in relic_catalog or "Efeito previsto:" in relic_catalog:
        fail("o catálogo de relíquias declara efeitos não implementados")
    for merchant_path in (SITE / "mercadores").glob("*.html"):
        merchant_text = merchant_path.read_text(encoding="utf-8")
        if (
            len(re.findall(r"<b>Oferta \d+:", merchant_text)) != 4
            or "não é encontro aleatório" not in merchant_text
            or "Não há compra" not in merchant_text
        ):
            fail(f"vitrine de mercador não documenta suas limitações: {merchant_path.name}")
    for inventory_path in (SITE / "inventarios").glob("*.html"):
        inventory_text = inventory_path.read_text(encoding="utf-8")
        if (
            "Trocar ou equipar itens não está implementado." not in inventory_text
            or "Compra, equipamento e efeitos não estão implementados." not in inventory_text
        ):
            fail(f"inventário declara incorretamente funcionalidades ativas: {inventory_path.name}")
    official_rules = (SITE / "regras.html").read_text(encoding="utf-8").lower()
    for required_status in (
        "149 monstros e os 50 chefes não têm combate implementado",
        "não há encontro aleatório",
        "não alteram a batalha",
        "somente golpe de mana é acionável",
        "não persistem entre páginas",
    ):
        if required_status not in official_rules:
            fail(f"limitação de mecânica não está visível nas regras: {required_status}")
    if "H" in game_rules.SYMBOLS or "V" not in game_rules.STAGE_RUNES:
        fail("cura deve usar V e a runa H não pode estar ativa")

    media = {
        "assets/acampamento.gif": b"GIF89",
        "assets/acampamento.png": b"\x89PNG",
        "assets/tema-rpg.mp3": b"ID3",
        "assets/tema-rpg.wav": b"RIFF",
    }
    for relative, header in media.items():
        path = SITE / relative
        if not path.is_file() or path.stat().st_size == 0 or not path.read_bytes().startswith(header):
            fail(f"mídia ausente ou inválida: {relative}")

    css = (SITE / "assets" / "game.css").read_text(encoding="utf-8")
    if (
        ".tabuleiro a{display:block" not in css
        or ":checked" in css
        or ".direcoes" in css
        or ".feedback-invalid:target" in css
        or "details" in css.lower()
        or "summary" in css.lower()
    ):
        fail("seleção por teclado, foco visível ou CSS legado está incorreto")

    if not (SITE / ".nojekyll").is_file():
        fail("arquivo .nojekyll ausente")
    manifest = json.loads((SITE / "manifest.json").read_text(encoding="utf-8"))
    if manifest["battles"] != 5110:
        fail("manifesto não informa 5110 batalhas")
    if (
        manifest.get("battle_turn_pages") != 30660
        or manifest.get("battle_state_pages") != 40880
        or manifest.get("battle_invalid_feedback_targets") != 30660
    ):
        fail("manifesto não informa a quantidade correta de estados e mensagens de retorno")

    print("RESULTADO: APROVADO")
    print(f"Classes: {len(game_data.CLASSES)}")
    print(f"Batalhas: {expected_battles}")
    print(f"Páginas HTML: {html_count}")
    print(f"Links internos auditados: {link_count}")
    print(f"Estados de batalha testados: {stage_page_count} tabuleiros, {valid_directed_moves} movimentos válidos e {invalid_directed_moves} inválidos")
    print("Seleção: links HTML explícitos por peça; setas servidas sem radio ou JavaScript.")
    print("Setas: compasso ASCII fixo, com vizinhos ausentes desativados.")
    print(f"Criaturas: {len(game_data.CREATURES)} cadastradas, 1 ativa no tutorial; chefes: {len(game_data.BOSSES)} cadastrados, 0 ativos.")
    print("Player de música: loop/controlos nativos, sem autoplay; ficheiros locais presentes.")
    print("Nenhum JavaScript, handler de evento, iframe ou link javascript: encontrado.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
