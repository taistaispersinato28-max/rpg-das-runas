import http.client
from html import escape
from io import BytesIO
import os
import random
import re
import threading
import unittest
from http.server import HTTPServer
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from unittest.mock import patch

import game_data
import game_rules as rules
import gerar
import servidor
import verificar
import verificar_publico


def session_token_from(html):
    match = re.search(
        r'href="/(?:b40|board)\?token=([A-Za-z0-9_-]{43})&amp;revision=',
        html,
    )
    if not match:
        raise AssertionError("A página não contém um link de sessão GET.")
    return match.group(1)


class PredictableRng:
    def __init__(self, seed=3, chance=0.9):
        self.rng = random.Random(seed)
        self.chance = chance

    def random(self):
        return self.chance

    def choice(self, values):
        return self.rng.choice(values)

    def sample(self, values, count):
        return self.rng.sample(values, count)


class Match3Tests(unittest.TestCase):
    def test_new_boards_have_varied_moves_without_initial_matches(self):
        rng = random.Random(145)
        for _ in range(100):
            board = rules.make_playable_board(rng)
            moves = rules.matching_moves(board)
            self.assertFalse(rules.match_groups(board))
            self.assertEqual(set(board), set(rules.SYMBOLS))
            self.assertGreaterEqual(len(moves), 3)
            self.assertGreaterEqual(len({g[0] for move in moves for g in move[3]}), 2)

    def test_100_boards_at_each_campaign_size_with_wildcards(self):
        for size in (4, 5, 6):
            rng = random.Random(140 + size)
            for attempt in range(100):
                with_wildcard = attempt % 2 == 0
                board = rules.make_playable_board(
                    rng, size=size, with_wildcard=with_wildcard
                )
                self.assertEqual(len(board), size * size)
                self.assertTrue(set(rules.SYMBOLS) <= set(board))
                self.assertEqual("*" in board, with_wildcard)
                self.assertFalse(rules.match_groups(board))
                self.assertGreaterEqual(len(rules.matching_moves(board)), 3)

    def test_every_position_has_only_orthogonal_neighbors_at_each_size(self):
        for size in (4, 5, 6):
            for position in range(size * size):
                row, col = divmod(position, size)
                neighbors = [
                    rules.adjacent_position(position, direction, size)
                    for direction in rules.MOVE_DELTAS
                ]
                active = [neighbor for neighbor in neighbors if neighbor is not None]
                self.assertEqual(len(active), 4 - (row in (0, size - 1)) - (col in (0, size - 1)))
                self.assertTrue(all(abs(neighbor - position) in (1, size) for neighbor in active))

    def test_wildcard_requires_choice_and_joins_selected_rune(self):
        board = (
            "A", "A", "D", "*",
            "D", "V", "M", "A",
            "M", "D", "V", "A",
            "V", "M", "D", "V",
        )
        self.assertFalse(rules.match_groups(board))
        invalid, groups = rules.attempt_move(board, 3, "left")
        self.assertEqual(invalid, board)
        self.assertFalse(groups)
        swapped, groups = rules.attempt_move(board, 3, "left", "A")
        self.assertNotEqual(swapped, board)
        self.assertEqual(groups[0][0], "A")
        self.assertEqual(len(groups[0][1]), 3)

    def test_wildcard_can_join_an_automatic_cascade_deterministically(self):
        board = (
            "A", "A", "*", "D",
            "D", "V", "M", "A",
            "M", "D", "V", "A",
            "V", "M", "D", "V",
        )
        self.assertFalse(rules.match_groups(board))
        groups = rules.cascade_groups(board)
        self.assertEqual(groups[0], ("A", [0, 1, 2]))

    def test_wildcard_match_resolves_before_single_enemy_response(self):
        board = (
            "A", "A", "D", "*",
            "D", "V", "M", "A",
            "M", "D", "V", "A",
            "V", "M", "D", "V",
        )
        values = rules.calculate_stats(game_data.CLASSES[0][3], (6, 0, 0, 0, 0))
        state = rules.BattleState(board, 26, 26, 100, 100, 0, 0)
        rng = random.Random(21)
        cascades = ((("A", (0, 1, 2)),),)
        with patch.object(rules, "resolve_board_move", return_value=(board, cascades)) as resolve:
            result, applied = rules.play_battle_move(
                state, 3, "left", values, 2, rng, wildcard_choice="A"
            )
        resolve.assert_called_once_with(board, 3, "left", rng, "A")
        self.assertEqual(applied, cascades)
        self.assertEqual(result.turn, 1)
        self.assertEqual(result.hp, 24)
        self.assertEqual(result.enemy_hp, 100 - values["attack"])

    def test_invalid_moves_leave_board_and_combat_unchanged(self):
        board, _, _, _, _ = rules.make_board("M", 5)
        state = rules.BattleState(board, 20, 26, 15, 15, 0, 0)
        values = rules.calculate_stats(game_data.CLASSES[0][3], (6, 0, 0, 0, 0))
        for position in range(16):
            for direction in rules.MOVE_DELTAS:
                neighbor = rules.adjacent_position(position, direction)
                expected_neighbors = sum(
                    rules.adjacent_position(position, d) is not None for d in rules.MOVE_DELTAS
                )
                row, col = divmod(position, 4)
                self.assertEqual(expected_neighbors, 4 - (row in (0, 3)) - (col in (0, 3)))
                if neighbor is None:
                    continue
                _, groups = rules.attempt_move(board, position, direction)
                if not groups:
                    result, cascades = rules.play_battle_move(
                        state, position, direction, values, 2, random.Random(0)
                    )
                    self.assertIs(result, state)
                    self.assertFalse(cascades)
                    self.assertEqual(board, state.board)

    def test_resolution_gravity_and_cascades_are_deterministic(self):
        board, left, right, _, _ = rules.make_board("M", 5)
        direction = "right" if right == left + 1 else "down"
        found_cascade = False
        for seed in range(30):
            result, cascades = rules.resolve_board_move(board, left, direction, random.Random(seed))
            self.assertEqual(len(result), 16)
            self.assertFalse(rules.match_groups(result))
            self.assertEqual(
                (result, cascades),
                rules.resolve_board_move(board, left, direction, random.Random(seed)),
            )
            swapped, groups = rules.attempt_move(board, left, direction)
            self.assertEqual(cascades[0], tuple((rune, tuple(pos)) for rune, pos in groups))
            self.assertNotEqual(swapped, board)
            if len(cascades) == 1:
                removed = {pos for _, positions in cascades[0] for pos in positions}
                for col in range(4):
                    remaining = [
                        swapped[row * 4 + col] for row in range(4)
                        if row * 4 + col not in removed
                    ]
                    self.assertEqual(
                        [result[row * 4 + col] for row in range(4)][4 - len(remaining):],
                        remaining,
                    )
            found_cascade |= len(cascades) > 1
        self.assertTrue(found_cascade)

    def test_valid_move_has_one_enemy_response_and_skill_requires_mana(self):
        board, left, right, _, _ = rules.make_board("M", 5)
        direction = "right" if right == left + 1 else "down"
        values = rules.calculate_stats(game_data.CLASSES[0][3], (6, 0, 0, 0, 0))
        state = rules.BattleState(board, 26, 26, 100, 100, 0, 0)
        result, cascades = rules.play_battle_move(state, left, direction, values, 2, random.Random(1))
        self.assertTrue(cascades)
        self.assertEqual(result.turn, 1)
        self.assertGreaterEqual(result.hp, state.hp - 2)
        self.assertLessEqual(result.hp, state.hp_max)
        with self.assertRaises(ValueError):
            rules.use_mana_skill(state, values)
        charged = rules.replace(state, mana=100)
        used = rules.use_mana_skill(charged, values)
        self.assertEqual(used.mana, 0)
        self.assertEqual(used.enemy_hp, 100 - values["special_damage"])
        self.assertEqual(used.turn, state.turn)

    def test_board_with_fewer_than_three_moves_is_renewed_without_extra_attack(self):
        board = rules.make_playable_board(random.Random(11), with_wildcard=True)
        limited = rules.make_board("M", 5)[0]
        replacement = rules.make_playable_board(random.Random(12), with_wildcard=False)
        values = rules.calculate_stats(game_data.CLASSES[0][3], (6, 0, 0, 0, 0))
        state = rules.BattleState(board, 26, 26, 100, 100, 0, 0)
        cascades = ((("M", (0, 1, 2)),),)
        with patch.object(rules, "resolve_board_move", return_value=(limited, cascades)):
            with patch.object(rules, "make_playable_board", return_value=replacement) as generate:
                result, _ = rules.play_battle_move(state, 0, "right", values, 2, random.Random(1))
        generate.assert_called_once()
        self.assertEqual(result.board, replacement)
        self.assertTrue(result.board_refreshed)
        self.assertEqual(result.turn, 1)
        self.assertEqual(result.hp, 24)
        self.assertEqual(result.mana, values["mana_per_match"])

    def test_defense_healing_mana_and_victory_order(self):
        board = rules.make_playable_board(random.Random(9))
        values = rules.calculate_stats(game_data.CLASSES[0][3], (6, 0, 0, 0, 0))
        state = rules.BattleState(board, 10, 26, 5, 5, 0, 90)
        cascades = (
            (("D", (0, 1, 2)), ("V", (4, 5, 6)), ("M", (8, 9, 10))),
            (("A", (0, 1, 2)),),
        )
        with patch.object(rules, "resolve_board_move", return_value=(board, cascades)):
            result, _ = rules.play_battle_move(state, 0, "right", values, 100, random.Random(1))
        self.assertEqual(result.enemy_hp, 0)
        self.assertEqual(result.hp, min(26, 10 + values["healing"]))
        self.assertEqual(result.mana, 100)
        self.assertEqual(result.shield, 0)

    def test_shield_absorbs_only_one_response(self):
        board = rules.make_playable_board(random.Random(19))
        values = rules.calculate_stats(game_data.CLASSES[0][3], (6, 0, 0, 0, 0))
        state = rules.BattleState(board, 26, 26, 100, 100, 0, 0)
        cascades = ((("D", (0, 1, 2)),),)
        with patch.object(rules, "resolve_board_move", return_value=(board, cascades)):
            result, _ = rules.play_battle_move(state, 0, "right", values, 10, random.Random(1))
        self.assertEqual(result.hp, 26 - max(0, 10 - values["stats"][1] // 7 - values["shield_power"]))
        self.assertEqual(result.shield, 0)

    def test_relic_defense_reduces_enemy_damage(self):
        board = rules.make_playable_board(random.Random(27))
        values = rules.calculate_stats(
            game_data.CLASSES[0][3], (6, 0, 0, 0, 0), relic_effect={"defense": 2}
        )
        state = rules.BattleState(board, 26, 26, 100, 100, 0, 0)
        cascades = ((("M", (0, 1, 2)),),)
        with patch.object(rules, "resolve_board_move", return_value=(board, cascades)):
            result, _ = rules.play_battle_move(state, 0, "right", values, 10, random.Random(1))
        self.assertEqual(result.hp, 26 - max(0, 10 - values["stats"][1] // 7 - 2))


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), servidor.Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def setUp(self):
        servidor.SESSIONS.clear()
        self.conn = http.client.HTTPConnection(*self.server.server_address, timeout=10)
        self.content_type = "application/x-www-form-urlencoded"

    def tearDown(self):
        self.conn.close()

    def post(self, data):
        headers = {} if self.content_type is None else {"Content-Type": self.content_type}
        if self.content_type and self.content_type.split(";", 1)[0].strip().lower() == "text/plain":
            body = "\r\n".join(f"{key}={value}" for key, value in data.items()) + "\r\n"
        else:
            body = urlencode(data)
        self.conn.request("POST", "/", body, headers)
        response = self.conn.getresponse()
        return response.status, response.read().decode()

    def play_rune_match(self, session, token, rune, seed_start):
        chosen = None
        for seed in range(seed_start, seed_start + 100):
            board = rules.make_playable_board(random.Random(seed), with_wildcard=False)
            for position in range(len(board)):
                for direction in rules.MOVE_DELTAS:
                    swapped, groups = rules.attempt_move(board, position, direction)
                    if groups and any(symbol == rune for symbol, _ in groups):
                        chosen = board, position, direction
                        break
                if chosen:
                    break
            if chosen:
                break
        self.assertIsNotNone(chosen, f"No legal {rune} move found in 100 generated boards")
        board, position, direction = chosen
        session.battle = rules.replace(session.battle, board=board)
        status, _ = self.post({
            "action": "select", "position": position,
            "token": token, "revision": session.revision,
        })
        self.assertEqual(status, 200)
        status, html = self.post({
            "action": "move", "direction": direction,
            "token": token, "revision": session.revision,
        })
        self.assertEqual(status, 200)
        self.assertIn("Combinação válida", html)
        return html

    def get(self, path):
        self.conn.request("GET", path)
        response = self.conn.getresponse()
        return response.status, response.getheader("Content-Type"), response.read()

    def campaign_token(self, session=None):
        session = session or servidor.new_session(0, (6, 0, 0, 0, 0))
        token = "T" * 43
        servidor.SESSIONS[token] = session
        return token, session

    def campaign_link(self, path, token, session, **values):
        query = urlencode({
            "token": token,
            "revision": session.revision,
            **values,
        })
        return f"{path}?{query}"

    def wsgi_request(self, method, path, data=None, raw=None):
        raw = urlencode(data or {}).encode("utf-8") if raw is None else raw
        parsed_path = urlsplit(path)
        environ = {
            "REQUEST_METHOD": method,
            "PATH_INFO": parsed_path.path,
            "QUERY_STRING": parsed_path.query,
            "CONTENT_TYPE": self.content_type or "",
            "CONTENT_LENGTH": str(len(raw)),
            "wsgi.input": BytesIO(raw),
        }
        response = {}

        def start_response(status, headers):
            response["status"] = int(status.split(" ", 1)[0])
            response["headers"] = dict(headers)

        body = b"".join(servidor.application(environ, start_response))
        return response["status"], response["headers"], body.decode("utf-8")

    def test_static_menu_only_uses_a_configured_https_campaign_url(self):
        with patch.dict(os.environ, {"GAME_URL": ""}):
            links = gerar.game_entry_links()
        self.assertIn("JOGAR (TUTORIAL ESTÁTICO)", links)
        self.assertIn("aguarda publicação", links)

        with patch.dict(os.environ, {"GAME_URL": "https://game.example/"}):
            links = gerar.game_entry_links()
        self.assertIn("JOGAR (CAMPANHA DINÂMICA)", links)
        self.assertIn("https://game.example/", links)
        self.assertIn("TUTORIAL ESTÁTICO", links)

        for invalid in ("http://game.example", "https://user:pass@game.example",
                        "https://game.example:99999", "https://localhost", "https://bad host",
                        "https://game.example/play", "https://game.example/?path=extra",
                        "https://game.example/#fragment"):
            with self.subTest(invalid=invalid), patch.dict(os.environ, {"GAME_URL": invalid}):
                self.assertIn("JOGAR (TUTORIAL ESTÁTICO)", gerar.game_entry_links())

    def test_index_verification_checks_campaign_and_separate_tutorial(self):
        url = "https://game.example/"
        with patch.dict(os.environ, {"GAME_URL": url}):
            links = gerar.game_entry_links()
        verificar.verify_index_menu(links, url)
        with self.assertRaises(ValueError):
            verificar.verify_index_menu(links.replace(url, "classes.html"), url)
        with self.assertRaises(ValueError):
            verificar.verify_index_menu(links.replace("TUTORIAL ESTÁTICO", "OUTRO"), url)

    def test_public_http_errors_report_requested_and_final_route(self):
        error = HTTPError(
            "https://game.example/tutorial?position=0",
            404,
            "Not Found",
            {},
            BytesIO(),
        )
        with patch.object(verificar_publico, "urlopen", side_effect=error):
            with self.assertRaisesRegex(
                ValueError,
                r"HTTP 404 requested=.* final=.* host=game\.example path=/tutorial",
            ):
                verificar_publico.request("https://game.example/tutorial?position=0")

    def test_public_check_can_read_expected_validation_status(self):
        error = HTTPError(
            "https://game.example/start?class=0&FOR=1",
            400,
            "Bad Request",
            {},
            BytesIO(b"Distribuicao incompleta"),
        )
        with patch.object(verificar_publico, "urlopen", side_effect=error):
            body = verificar_publico.request(
                "https://game.example/start?class=0&FOR=1",
                allow_status=(400,),
            )
        self.assertEqual(body, "Distribuicao incompleta")

    def test_tutorial_selection_route_shows_only_selected_pad_and_validates_moves(self):
        base = {
            "class": "0", "FOR": "6", "AGI": "0", "VIG": "0",
            "INT": "0", "ESP": "0", "stage": "1",
        }
        for position in (0, 3, 12, 15, 5):
            status, html, _ = servidor.get_response(
                "/tutorial?" + urlencode({**base, "position": position})
            )
            self.assertEqual(status, 200)
            self.assertIn(f"<td><a class=\"selected\"", html)
            self.assertIn("directions-pad", html)
        status, corner, _ = servidor.get_response(
            "/tutorial?" + urlencode({**base, "position": "0"})
        )
        self.assertIn('<span class="direction-disabled">-</span>', corner)
        status, initial_html, _ = servidor.get_response(
            "/tutorial?" + urlencode({**base, "position": "0"})
        )
        self.assertEqual(status, 200)
        board = tuple(re.findall(r'<td><a[^>]*>([ADVM])</a></td>', initial_html))
        self.assertEqual(len(board), 16)
        invalid_found = False
        valid_found = False
        for position in range(16):
            for direction in rules.MOVE_DELTAS:
                neighbor = rules.adjacent_position(position, direction)
                if neighbor is None:
                    continue
                _, groups = rules.attempt_move(board, position, direction)
                query = {**base, "position": str(position), "direction": direction}
                status, html, _ = servidor.get_response(
                    "/tutorial?" + urlencode(query)
                )
                self.assertEqual(status, 200)
                if groups:
                    if "Combinação válida" in html and "Etapa 2/6" in html:
                        valid_found = True
                elif "Combinação inválida" in html and "Etapa 1/6" in html:
                    invalid_found = True
                if invalid_found and valid_found:
                    break
            if invalid_found and valid_found:
                break
        self.assertTrue(invalid_found)
        self.assertTrue(valid_found)

    def test_public_check_follows_static_links_and_tutorial_arrows(self):
        portal = "https://portal.example/"
        campaign = "https://game.example/"
        with patch.dict(os.environ, {"GAME_URL": campaign}):
            menu = gerar.game_entry_links()

        def local_request(
            url, data=None, legacy=False, content_type=None, raw=None, allow_status=(),
        ):
            if url == portal:
                return menu
            if url == portal + "classes.html":
                return (
                    '<h1>Escolha uma classe</h1>'
                    '<a href="classes/agricultor.html">Selecionar Agricultor</a>'
                )
            if url == portal + "classes/agricultor.html":
                return '<a href="../fichas/agricultor/d-0-0-0-0-0.html">CONFIRMAR CLASSE</a>'
            if url.startswith(portal + "fichas/agricultor/"):
                distribution = re.search(r"d-([0-9-]+)\.html$", url).group(1)
                used = sum(int(value) for value in distribution.split("-"))
                if used < 6:
                    return f'<a href="d-{used + 1}-0-0-0-0.html">+</a>'
                return (
                    '<a href="../../batalhas/agricultor/d-6-0-0-0-0.html">'
                    'COMEÇAR A AVENTURA</a>'
                )
            if url == portal + "batalhas/agricultor/d-6-0-0-0-0.html":
                board = rules.make_board("A", 1)[0]
                pieces = []
                for position, symbol in enumerate(board):
                    query = urlencode({
                        "class": 0, "FOR": 6, "AGI": 0, "VIG": 0,
                        "INT": 0, "ESP": 0, "stage": 1, "position": position,
                    })
                    pieces.append(
                        f'<a href="https://game.example/tutorial?{query}">{symbol}</a>'
                    )
                return "".join(pieces)
            self.assertTrue(url.startswith(campaign))
            if data is not None:
                previous_content_type = self.content_type
                try:
                    if legacy:
                        self.content_type = None
                    status, html = self.post(data)
                finally:
                    self.content_type = previous_content_type
            elif raw is not None:
                status, body, _ = servidor.post_response(
                    "/", content_type or "", str(len(raw)), raw,
                )
                html = body
            else:
                status, _, body = self.get("/" + url[len(campaign):])
                html = body.decode("utf-8")
            if "/start?" in url and "FOR=1" in url:
                self.assertEqual(status, 400)
            else:
                self.assertEqual(status, 200)
            return html

        with patch.object(verificar_publico, "request", side_effect=local_request):
            verificar_publico.check(portal, campaign)
        self.assertEqual(len(servidor.SESSIONS), 1)
        session = next(iter(servidor.SESSIONS.values()))
        self.assertEqual(session.battle.turn, 1)
        self.assertEqual(session.attribute_points, 0)
        self.assertEqual(session.distribution, (6, 0, 0, 0, 0))

    def test_non_wildcard_move_works_when_wildcard_is_another_neighbor(self):
        board = tuple("MMAVMMVMV*DVDAVD")
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        session.battle = rules.replace(session.battle, board=board, enemy_hp=100, enemy_max=100)
        token = "test-token"
        servidor.SESSIONS[token] = session
        status, html = self.post({
            "action": "select", "position": 10, "token": token, "revision": 0,
        })
        self.assertEqual(status, 200)
        self.assertIn("wildcard_choice=", html)
        status, html = self.post({
            "action": "move", "direction": "right", "wildcard_choice": "A",
            "token": token, "revision": 1,
        })
        self.assertEqual(status, 200)
        self.assertIn("Combinação válida", html)
        self.assertEqual(session.battle.turn, 1)

    def test_wsgi_app_serves_routes_and_keeps_players_in_separate_sessions(self):
        status, headers, body = self.wsgi_request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("script-src 'none'", headers["Content-Security-Policy"])
        self.assertIn('href="/new-game">JOGAR', body)
        self.assertNotIn("<script", body)

        sessions = []
        for class_index, points in ((0, 6), (1, 5)):
            status, _, body = self.wsgi_request("POST", "/", {
                "action": "start",
                "class": str(class_index),
                "FOR": str(points),
                "AGI": "0",
                "VIG": "0",
                "INT": "0",
                "ESP": "0",
            })
            self.assertEqual(status, 200)
            token = session_token_from(body)
            sessions.append((token, servidor.SESSIONS[token]))

        (first_token, first), (second_token, second) = sessions
        self.assertNotEqual(first_token, second_token)
        self.assertIsNot(first, second)
        self.assertEqual((first.class_index, second.class_index), (0, 1))

        status, _, _ = self.wsgi_request("POST", "/", {
            "action": "select", "position": "0",
            "token": first_token, "revision": "0",
        })
        self.assertEqual(status, 200)
        self.assertEqual(first.selected, 0)
        self.assertIsNone(second.selected)
        self.assertEqual(second.revision, 0)

        status, _, body = self.wsgi_request("GET", "/health")
        self.assertEqual((status, body), (200, "ok"))
        status, _, _ = self.wsgi_request("PUT", "/")
        self.assertEqual(status, 405)

    def test_http_campaign_journey_from_class_creation_to_equipment_and_next_enemy(self):
        self.campaign_journey()

    def test_legacy_http_campaign_journey(self):
        for content_type in (None, "text/plain; charset=ISO-8859-1"):
            with self.subTest(content_type=content_type):
                servidor.SESSIONS.clear()
                self.content_type = content_type
                self.campaign_journey()

    def campaign_journey(self):
        status, _, start = self.get("/new-game")
        self.assertEqual(status, 200)
        status, class_page = self.post({"action": "choose", "class": "0"})
        self.assertEqual(status, 200)
        self.assertIn("Classe selecionada: Agricultor", class_page)
        distribution = dict.fromkeys(("FOR", "AGI", "VIG", "INT", "ESP"), 0)
        for _ in range(6):
            status, _ = self.post({
                "action": "adjust_initial", "class": "0", **distribution, "change": "FOR:1",
            })
            self.assertEqual(status, 200)
            distribution["FOR"] += 1
        initial_board = rules.make_playable_board(random.Random(180), with_wildcard=False)
        with patch.object(rules, "make_playable_board", return_value=initial_board):
            status, _, html = self.get(
                "/start?class=0&FOR=6&AGI=0&VIG=0&INT=0&ESP=0"
            )
        self.assertEqual(status, 200)
        html = html.decode("utf-8")
        token = session_token_from(html)
        session = servidor.SESSIONS[token]
        session.battle = rules.replace(session.battle, enemy_hp=500, enemy_max=500)

        invalid = next(
            (position, direction)
            for position in range(len(initial_board))
            for direction in rules.MOVE_DELTAS
            if rules.adjacent_position(position, direction) is not None
            and not rules.attempt_move(initial_board, position, direction)[1]
        )
        status, _ = self.post({
            "action": "select", "position": invalid[0],
            "token": token, "revision": session.revision,
        })
        self.assertEqual(status, 200)
        before_invalid = session.battle
        status, html = self.post({
            "action": "move", "direction": invalid[1],
            "token": token, "revision": session.revision,
        })
        self.assertEqual(status, 200)
        self.assertIn("Combinação inválida", html)
        self.assertEqual(session.battle, before_invalid)

        for seed in range(190, 210):
            if session.battle.mana >= 100:
                break
            self.play_rune_match(session, token, "M", seed)
        self.assertEqual(session.battle.mana, 100)
        enemy_before_skill = session.battle.enemy_hp
        status, html = self.post({
            "action": "skill", "token": token, "revision": session.revision,
        })
        self.assertEqual(status, 200)
        self.assertIn("Raízes Fortes usada", html)
        self.assertEqual(session.battle.mana, 0)
        self.assertEqual(session.battle.enemy_hp, enemy_before_skill)

        session.battle = rules.replace(session.battle, enemy_hp=1, enemy_max=500)
        session.xp = 10
        self.play_rune_match(session, token, "A", 220)
        self.assertEqual(session.battle.enemy_hp, 0)
        self.assertEqual(session.victories, 1)
        self.assertEqual(session.level, 2)
        self.assertEqual(session.attribute_points, 2)
        status, _ = self.post({
            "action": "allocate", "stat": "0", "token": token, "revision": session.revision,
        })
        self.assertEqual(status, 200)
        self.assertEqual(session.attribute_points, 1)

        status, skills = self.post({
            "action": "skills", "token": token, "revision": session.revision,
        })
        self.assertEqual(status, 200)
        self.assertIn("Ação Precisa de Agricultor", skills)
        status, _ = self.post({
            "action": "return", "token": token, "revision": session.revision,
        })
        self.assertEqual(status, 200)

        session.coins = 200
        with patch.object(servidor, "RNG", PredictableRng(12, chance=0.1)):
            status, merchant = self.post({
                "action": "next", "token": token, "revision": session.revision,
            })
        self.assertEqual(status, 200)
        self.assertIn("Mercador itinerante", merchant)
        previous_enemy = session.enemy_index
        session.shop_offers = ("weapon:0:1", "relic:0", "weapon:1:0")
        status, _ = self.post({
            "action": "buy", "item": "weapon:0:1",
            "token": token, "revision": session.revision,
        })
        self.assertEqual(status, 200)
        self.assertIn("weapon:0:1", session.inventory_weapons)
        status, _ = self.post({
            "action": "buy", "item": "relic:0",
            "token": token, "revision": session.revision,
        })
        self.assertEqual(status, 200)
        self.assertEqual(self.post({
            "action": "inventory", "token": token, "revision": session.revision,
        })[0], 200)
        old_weapon = session.weapon_id
        old_attack = servidor.current_values(session)["attack"]
        status, _ = self.post({
            "action": "equip_weapon", "item": "weapon:0:1",
            "token": token, "revision": session.revision,
        })
        self.assertEqual(status, 200)
        self.assertEqual(session.weapon_id, "weapon:0:1")
        self.assertIn(old_weapon, session.inventory_weapons)
        self.assertGreater(servidor.current_values(session)["attack"], old_attack)
        status, _ = self.post({
            "action": "equip_relic", "item": "relic:0",
            "token": token, "revision": session.revision,
        })
        self.assertEqual(status, 200)
        self.assertEqual(session.relic_id, "relic:0")
        status, _ = self.post({
            "action": "return", "token": token, "revision": session.revision,
        })
        self.assertEqual(status, 200)
        with patch.object(servidor, "RNG", PredictableRng(13)):
            status, next_battle = self.post({
                "action": "continue", "token": token, "revision": session.revision,
            })
        self.assertEqual(status, 200)
        self.assertIn("Novo encontro", next_battle)
        self.assertNotEqual(session.enemy_index, previous_enemy)
        self.assertEqual(session.screen, "battle")

    def test_menu_settings_music_and_local_audio_routes(self):
        status, content_type, body = self.get("/")
        self.assertEqual(status, 200)
        self.assertTrue(content_type.startswith("text/html"))
        html = body.decode()
        self.assertIn('href="/new-game">JOGAR', html)
        self.assertIn('href="/settings">CONFIGURAÇÕES', html)
        self.assertIn('href="/music">MÚSICA', html)
        self.assertNotIn("<script", html)
        status, _, settings = self.get("/settings")
        self.assertEqual(status, 200)
        self.assertIn(b'<audio controls loop preload="none"', settings)
        self.assertIn(b'/assets/tema-rpg.mp3', settings)
        self.assertIn(b'/assets/tema-rpg.wav', settings)
        self.assertIn(b'href="/">Voltar ao jogo', settings)
        self.assertNotIn(b"autoplay", settings)
        status, _, music = self.get("/music")
        self.assertEqual(status, 200)
        self.assertIn(b'controls loop preload="none"', music)
        self.assertNotIn(b"autoplay", music)
        media = (
            ("/assets/tema-rpg.mp3", "audio/mpeg", b"ID3"),
            ("/assets/tema-rpg.wav", "audio/wav", b"RIFF"),
            ("/assets/acampamento.gif", "image/gif", b"GIF89"),
            ("/assets/acampamento.png", "image/png", b"\x89PNG"),
        )
        for path, expected_type, signature in media:
            with self.subTest(path=path):
                status, content_type, content = self.get(path)
                self.assertEqual(status, 200)
                self.assertEqual(content_type, expected_type)
                self.assertTrue(content.startswith(signature))

    def test_health_endpoint(self):
        self.conn.request("GET", "/health")
        response = self.conn.getresponse()
        self.assertEqual(response.status, 200)
        self.assertEqual(response.read(), b"ok")

    def test_session_and_stale_submission(self):
        board = rules.make_board("M", 5)[0]
        with patch.object(rules, "make_playable_board", return_value=board):
            status, html = self.post({
                "action": "start", "class": "0", "FOR": "6", "AGI": "0",
                "VIG": "0", "INT": "0", "ESP": "0",
            })
        self.assertEqual(status, 200)
        self.assertNotIn("<script", html)
        token = session_token_from(html)
        session = servidor.SESSIONS[token]
        before = session.battle
        position, direction = next(
            (position, direction) for position in range(16) for direction in rules.MOVE_DELTAS
            if rules.adjacent_position(position, direction) is not None
            and not rules.attempt_move(before.board, position, direction)[1]
        )
        status, _ = self.post({"action": "select", "position": position, "token": token, "revision": 0})
        self.assertEqual(status, 200)
        self.assertEqual(session.battle, before)
        status, _ = self.post({"action": "select", "position": 1, "token": token, "revision": 0})
        self.assertEqual(status, 409)
        self.assertEqual(session.selected, position)
        self.assertEqual(session.battle, before)
        status, html = self.post({
            "action": "move", "direction": direction, "token": token, "revision": 1,
        })
        self.assertEqual(status, 200)
        self.assertIn("Combinação inválida. Nenhuma peça foi movida. Tente outra peça ou direção.", html)
        self.assertEqual(session.battle, before)
        session.touched -= servidor.SESSION_SECONDS + 1
        status, _ = self.post({
            "action": "select", "position": 1, "token": token, "revision": session.revision
        })
        self.assertEqual(status, 410)

    def test_invalid_allocation_is_rejected(self):
        for content_type in ("application/x-www-form-urlencoded", None, "text/plain"):
            self.content_type = content_type
            for value in ("5", "7", "-1", "abc"):
                with self.subTest(content_type=content_type, value=value):
                    status, html = self.post({
                        "action": "start", "class": "0", "FOR": value, "AGI": "0",
                        "VIG": "0", "INT": "0", "ESP": "0",
                    })
                    self.assertEqual(status, 200)
                    self.assertIn("Classe selecionada: Agricultor", html)
                    self.assertFalse(servidor.SESSIONS)

    def test_incomplete_start_preserves_distribution_and_requires_explicit_save(self):
        status, html = self.post({
            "action": "start", "class": "0", "FOR": "2", "AGI": "1",
            "VIG": "0", "INT": "0", "ESP": "0",
        })
        self.assertEqual(status, 200)
        self.assertIn("<td>FOR</td><td>6</td><td>8</td>", html)
        self.assertIn("<td>AGI</td><td>5</td><td>6</td>", html)
        self.assertIn("Faltam 3 pontos", html)
        self.assertNotIn("COMEÇAR A AVENTURA", html)
        self.assertNotIn("GUARDAR PONTOS", html)
        self.assertFalse(servidor.SESSIONS)

        complete = dict.fromkeys(("FOR", "AGI", "VIG", "INT", "ESP"), 0)
        complete["FOR"] = 6
        status, battle, _ = servidor.get_response(
            "/start?" + urlencode({"class": 0, **complete})
        )
        self.assertEqual(status, 200)
        self.assertIn("Combate - Agricultor", battle)
        token = session_token_from(battle)
        session = servidor.SESSIONS[token]
        self.assertEqual(session.distribution, (6, 0, 0, 0, 0))
        self.assertEqual(session.attribute_points, 0)

    def test_start_reports_missing_empty_invalid_and_excessive_values_without_session(self):
        cases = (
            (
                {"action": "start", "class": "0", "FOR": "2"},
                "Faltam 4 pontos", "<td>FOR</td><td>6</td><td>8</td>",
            ),
            (
                {"action": "start", "class": "0", "FOR": "2", "AGI": ""},
                "Faltam 4 pontos", "<td>FOR</td><td>6</td><td>8</td>",
            ),
            (
                {"action": "start", "class": "0", "FOR": "7"},
                "excede os pontos disponíveis", "<td>FOR</td><td>6</td><td>13</td>",
            ),
            (
                {"action": "start", "class": "0", "FOR": "abc", "AGI": "2"},
                "valor de atributo era inválido", "<td>AGI</td><td>5</td><td>7</td>",
            ),
        )
        for form, message, preserved in cases:
            with self.subTest(form=form):
                status, html = self.post(form)
                self.assertEqual(status, 200)
                self.assertIn("Classe selecionada: Agricultor", html)
                self.assertIn(message, html)
                self.assertIn(preserved, html)
                self.assertFalse(servidor.SESSIONS)

    def test_complete_distribution_starts_every_class_by_get_only(self):
        for class_index, entry in enumerate(game_data.CLASSES):
            with self.subTest(class_name=entry[0]):
                points = gerar.class_points(entry[0])
                status, html, _ = servidor.get_response(
                    "/start?" + urlencode({
                        "class": class_index,
                        "FOR": points, "AGI": "0", "VIG": "0",
                        "INT": "0", "ESP": "0",
                    })
                )
                self.assertEqual(status, 200)
                token = session_token_from(html)
                session = servidor.SESSIONS[token]
                self.assertEqual(session.distribution, (points, 0, 0, 0, 0))
                self.assertEqual(session.attribute_points, 0)
                self.assertNotIn("GUARDAR PONTOS", html)
                servidor.SESSIONS.clear()

    def test_form_content_types_http_and_wsgi(self):
        for content_type in (
            "application/x-www-form-urlencoded",
            "Application/X-Www-Form-Urlencoded; charset=UTF-8",
        ):
            with self.subTest(content_type=content_type):
                self.content_type = content_type
                status, html = self.post({"action": "choose", "class": "0"})
                self.assertEqual(status, 200)
                self.assertIn("Classe selecionada: Agricultor", html)
        for content_type, raw in (
            (None, b"action=choose&class=0"),
            ("text/plain; charset=windows-1252", b"action=choose\r\nclass=0\r\n"),
            ("text/plain", b"class=0\naction=choose\n"),
            ("application/x-www-form-urlencoded", b"class=0&action=choose&"),
            ("", b"\r\naction=choose&class=0\r\n"),
        ):
            with self.subTest(content_type=content_type, raw=raw):
                status, html, _ = servidor.post_response(
                    "/", content_type or "", str(len(raw)), raw,
                )
                self.assertEqual(status, 200)
                self.assertIn("Classe selecionada: Agricultor", html)
        self.content_type = "text/plain"
        status, _, html = self.wsgi_request(
            "POST", "/", raw=b"action=choose\r\nclass=0\r\n",
        )
        self.assertEqual(status, 200)
        self.assertIn("Classe selecionada: Agricultor", html)
        for class_index in (0, len(game_data.CLASSES) // 2, len(game_data.CLASSES) - 1):
            raw = f"action=choose&class={class_index}".encode()
            status, html, _ = servidor.post_response("/", "", str(len(raw)), raw)
            self.assertEqual(status, 200)
            self.assertIn(
                f'Classe selecionada: {game_data.CLASSES[class_index][0]}', html,
            )
            status, _, html = self.wsgi_request("GET", f"/choose?class={class_index}")
            self.assertEqual(status, 200)
            self.assertIn(
                f'Classe selecionada: {game_data.CLASSES[class_index][0]}', html,
            )
            status, _, html = self.get(f"/choose?class={class_index}")
            self.assertEqual(status, 200)
            self.assertIn(
                f'Classe selecionada: {game_data.CLASSES[class_index][0]}', html.decode(),
            )
            status, html, content_type = servidor.get_response(f"/choose?class={class_index}")
            self.assertEqual((status, content_type), (200, "text/html; charset=utf-8"))
            self.assertIn(
                f'Classe selecionada: {game_data.CLASSES[class_index][0]}', html,
            )
        self.assertIn(
            '<form method="get" action="/choose">',
            servidor.start_page(),
        )
        self.assertFalse(servidor.SESSIONS)

    def test_bad_class_and_invalid_request_sizes_are_friendly(self):
        for value in ("-1", str(len(game_data.CLASSES)), "x"):
            raw = f"action=choose&class={value}".encode()
            status, html, _ = servidor.post_response("/", "", str(len(raw)), raw)
            self.assertEqual(status, 400)
            self.assertNotIn("Traceback", html)
        raw = b"action=choose\r\nclass=1\r\nextra"
        with self.assertLogs("servidor", level="WARNING") as logs:
            status, html, _ = servidor.post_response(
                "/", "text/plain", str(len(raw)), raw, "Legacy-Browser/1.0",
            )
        self.assertEqual(status, 400)
        self.assertIn('option value="1" selected', html)
        self.assertIn("Content-Length=", logs.output[0])
        self.assertIn("User-Agent=Legacy-Browser/1.0", logs.output[0])
        for length, raw in (("0", b""), ("10", b"action=choose")):
            status, html, _ = servidor.post_response("/", "", length, raw)
            self.assertEqual(status, 400)
            self.assertIn("formulário em um formato diferente", html)
        for path in ("/choose", "/choose?class=-1", "/choose?class=50", "/choose?class=x",
                     "/choose?class=0&class=1"):
            status, html, _ = servidor.get_response(path)
            self.assertEqual(status, 400)
            self.assertIn("Classe inválida", html)

    def test_legacy_parser_rejects_duplicate_or_malformed_text_fields(self):
        cases = (
            ("text/plain", b"action=choose\nclass=0\nclass=1"),
            ("text/plain", b"action=choose\nclass"),
            ("text/plain", b"action=choose\nclass=0\nunknown=1"),
            ("", b"action=choose&class=0&class=1"),
        )
        for content_type, raw in cases:
            with self.subTest(content_type=content_type, raw=raw):
                status, _, _ = servidor.post_response(
                    "/", content_type, str(len(raw)), raw,
                )
                self.assertEqual(status, 400)

    def test_rejects_malformed_legacy_forms_and_unsupported_types(self):
        cases = (
            ("multipart/form-data; boundary=example", b"--boundary\r\n"),
            ("application/json", b'{"action":"choose","class":"0"}'),
            ("text/plain", b"texto qualquer"),
            ("text/plain", b"action=choose&class=0&unknown=x"),
            ("text/plain", b"action=choose&class=0&class=1"),
            ("text/plain", b"action=choose&class=%ZZ"),
            ("text/plain", b"action=choose&class=%FF"),
            ("text/plain", b"action=choose&class=0\x00"),
            ("text/plain", b"action=choose&class=0&bad"),
            ("text/plain", b"action=choose"),
            ("text/plain", b"action=choose&class=0&" + b"x=1&" * 17),
            ("", b"action=choose&class=0&" + b"x" * servidor.MAX_BODY),
        )
        for content_type, raw in cases:
            with self.subTest(content_type=content_type, raw=raw[:60]):
                status, _, _ = servidor.post_response("/", content_type, str(len(raw)), raw)
                self.assertEqual(status, 400)
                self.assertFalse(servidor.SESSIONS)

    def test_legacy_rejection_does_not_change_session_or_log_sensitive_fields(self):
        status, html = self.post({
            "action": "start", "class": "0", "FOR": "6", "AGI": "0",
            "VIG": "0", "INT": "0", "ESP": "0",
        })
        self.assertEqual(status, 200)
        token = session_token_from(html)
        session = servidor.SESSIONS[token]
        body = urlencode({
            "action": "select", "position": "0", "token": token,
            "revision": "0", "unexpected": "private",
        }).encode()
        with self.assertLogs("servidor", level="WARNING") as logs:
            status, _, _ = servidor.post_response("/", "text/plain; charset=UTF-8", str(len(body)), body)
        self.assertEqual(status, 400)
        self.assertEqual((session.revision, session.selected), (0, None))
        self.assertIn("POST rejeitado: rota=/ Content-Type=text/plain", logs.output[0])
        self.assertNotIn(token, logs.output[0])
        self.assertNotIn("private", logs.output[0])
        self.content_type = None
        status, _ = self.post({
            "action": "select", "position": "0", "token": token, "revision": "0",
        })
        self.assertEqual(status, 200)
        status, _ = self.post({
            "action": "select", "position": "1", "token": token, "revision": "0",
        })
        self.assertEqual(status, 409)
        self.assertEqual((session.revision, session.selected), (1, 0))

    def test_selecting_class_displays_its_details_before_start(self):
        status, html = self.post({"action": "choose", "class": "0"})
        self.assertEqual(status, 200)
        self.assertIn("Classe selecionada: Agricultor", html)
        self.assertIn("Enxada de Carvalho", html)
        self.assertIn("<th>Atributo</th><th>Base</th><th>Total</th><th>Livres</th>", html)
        self.assertIn("<td>FOR</td><td>6</td><td>6</td>", html)
        self.assertIn("Pontos livres:</b> 6 de 6", html)
        self.assertIn('href="/adjust-initial?', html)
        self.assertIn('stat=FOR&amp;delta=1', html)
        self.assertIn('attribute-disabled" aria-disabled="true">-</span>', html)
        self.assertFalse(servidor.SESSIONS)

    def test_legacy_adjust_initial_accepts_colon_and_text_serializations(self):
        stats = ("FOR", "AGI", "VIG", "INT", "ESP")
        base_fields = {"action": "adjust_initial", "class": "0"}
        base_fields.update(dict.fromkeys(stats, "0"))
        base_fields["change"] = "FOR:1"
        query_body = urlencode(base_fields).replace("%3A", ":").encode()
        line_crlf = "\r\n".join(f"{key}={value}" for key, value in base_fields.items()).encode()
        line_lf = "\n".join(f"{key}={value}" for key, value in base_fields.items()).encode()
        cases = (
            ("application/x-www-form-urlencoded", urlencode(base_fields).encode()),
            ("text/plain", query_body),
            ("text/plain", line_crlf),
            ("text/plain", line_lf),
            ("", query_body),
        )
        for content_type, raw in cases:
            with self.subTest(content_type=content_type, raw=raw[:45]):
                status, html, _ = servidor.post_response(
                    "/", content_type, str(len(raw)), raw,
                )
                self.assertEqual(status, 200)
                self.assertIn("<td>FOR</td><td>6</td><td>7</td>", html)
                for stat, base in zip(stats[1:], (5, 7, 3, 5)):
                    self.assertIn(f"<td>{stat}</td><td>{base}</td><td>{base}</td>", html)
        self.assertFalse(servidor.SESSIONS)

    def test_get_attribute_links_cover_each_stat_and_class_with_limits(self):
        stats = ("FOR", "AGI", "VIG", "INT", "ESP")
        for class_index, class_entry in enumerate(game_data.CLASSES):
            points = gerar.class_points(class_entry[0])
            distribution = dict.fromkeys(stats, 0)
            for stat in stats:
                params = {
                    "class": class_index, **distribution, "stat": stat, "delta": 1,
                }
                status, html, _ = servidor.get_response(
                    "/adjust-initial?" + urlencode(params),
                )
                self.assertEqual(status, 200, (class_index, stat, "+"))
                distribution[stat] += 1
                self.assertIn(f"<td>{stat}</td>", html)
                params.update(distribution)
                params["delta"] = -1
                status, html, _ = servidor.get_response(
                    "/adjust-initial?" + urlencode(params),
                )
                self.assertEqual(status, 200, (class_index, stat, "-"))
                distribution[stat] -= 1
                self.assertIn("Pontos livres:", html)
            self.assertEqual(sum(distribution.values()), 0)
            self.assertEqual(points, gerar.class_points(class_entry[0]))

            full = dict.fromkeys(stats, 0)
            full[stats[0]] = points
            query = urlencode({
                "class": class_index, **full, "stat": stats[1], "delta": 1,
            })
            status, html, _ = servidor.get_response("/adjust-initial?" + query)
            self.assertEqual(status, 400)
            self.assertIn("seus pontos foram preservados", html)
        zero_stat = dict.fromkeys(stats, 0)
        status, _, _ = servidor.get_response(
            "/adjust-initial?" + urlencode({
                "class": 0, **zero_stat, "stat": "FOR", "delta": -1,
            }),
        )
        self.assertEqual(status, 400)
        self.assertFalse(servidor.SESSIONS)

    def test_get_adjusted_attributes_are_used_when_campaign_starts(self):
        class_index = 1
        distribution = dict.fromkeys(("FOR", "AGI", "VIG", "INT", "ESP"), 0)
        html = servidor.get_response(f"/choose?class={class_index}")[1]
        self.assertFalse(servidor.SESSIONS)
        for stat in distribution:
            params = {
                "class": class_index, **distribution, "stat": stat, "delta": 1,
            }
            html = servidor.get_response(
                "/adjust-initial?" + urlencode(params),
            )[1]
            distribution[stat] += 1
        self.assertEqual(sum(distribution.values()), gerar.class_points(
            game_data.CLASSES[class_index][0],
        ))
        self.assertFalse(servidor.SESSIONS)
        status, battle_html, _ = servidor.get_response(
            "/start?" + urlencode({
                "class": class_index,
                **dict(zip(("FOR", "AGI", "VIG", "INT", "ESP"),
                           tuple(distribution[stat] for stat in ("FOR", "AGI", "VIG", "INT", "ESP")))),
            })
        )
        self.assertEqual(status, 200)
        token = session_token_from(battle_html)
        session = servidor.SESSIONS[token]
        expected = tuple(distribution[stat] for stat in ("FOR", "AGI", "VIG", "INT", "ESP"))
        self.assertEqual(session.distribution, expected)
        base = game_data.CLASSES[class_index][3]
        self.assertEqual(
            servidor.current_values(session)["stats"],
            rules.calculate_stats(base, expected)["stats"],
        )

    def test_initial_attribute_plus_minus_controls_enforce_point_limits(self):
        status, _ = self.post({"action": "choose", "class": "0"})
        self.assertEqual(status, 200)
        distribution = {"FOR": 0, "AGI": 0, "VIG": 0, "INT": 0, "ESP": 0}
        for points_used in range(1, 7):
            status, html = self.post({
                "action": "adjust_initial",
                "class": "0",
                **distribution,
                "change": "FOR:1",
            })
            self.assertEqual(status, 200)
            distribution["FOR"] += 1
            self.assertIn(f"<td>FOR</td><td>6</td><td>{6 + points_used}</td>", html)
        self.assertIn("Pontos livres:</b> 0 de 6", html)
        self.assertIn("COMEÇAR A AVENTURA", html)
        self.assertEqual(self.post({
            "action": "adjust_initial", "class": "0", **distribution,
            "change": "AGI:1",
        })[0], 400)
        self.assertEqual(self.post({
            "action": "adjust_initial", "class": "0",
            "FOR": "0", "AGI": "0", "VIG": "0", "INT": "0", "ESP": "0",
            "change": "FOR:-1",
        })[0], 400)
        status, _ = self.post({"action": "start", "class": "0", **distribution})
        self.assertEqual(status, 200)
        self.assertEqual(len(servidor.SESSIONS), 1)

    def test_equipment_and_relic_catalogs_have_live_effects(self):
        self.assertEqual(len(servidor.WEAPONS), 1000)
        self.assertEqual(len(servidor.RELICS), 50)
        for class_index in range(50):
            items = [
                item for item in servidor.WEAPONS.values()
                if item["class_index"] == class_index
            ]
            self.assertEqual(len(items), 20)
            self.assertEqual(len({item["name"] for item in items}), 20)
            self.assertEqual(len({item["id"] for item in items}), 20)
            self.assertEqual(len({tuple(item["effect"].items()) for item in items}), 20)
            self.assertTrue(all(item["description"] for item in items))
        self.assertEqual(len(game_data.SKILLS), 750)
        for class_index in range(50):
            skills = [
                skill for skill in game_data.SKILLS
                if skill["class_index"] == class_index
            ]
            self.assertEqual(len(skills), 15)
            self.assertEqual(len({skill["name"] for skill in skills}), 15)
            self.assertEqual(
                {skill["kind"] for skill in skills},
                {effect[0] for effect in game_data.SKILL_EFFECTS},
            )
        effect_types = {next(iter(item["effect"])) for item in servidor.RELICS.values()}
        self.assertEqual(
            effect_types,
            {"attack", "hp", "shield", "healing", "mana", "defense", "coins", "special"},
        )
        self.assertTrue(all(len(item["effect"]) == 1 for item in servidor.RELICS.values()))
        self.assertEqual(
            len({tuple(item["effect"].items()) for item in servidor.RELICS.values()}), 50
        )

    def test_equipping_health_weapon_updates_current_and_max_hp(self):
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        token = "hp-weapon-test"
        servidor.SESSIONS[token] = session
        base_hp_max = session.battle.hp_max
        session.battle = rules.replace(session.battle, hp=base_hp_max - 5)
        health_weapon = "weapon:0:3"
        session.inventory_weapons.append(health_weapon)

        status, _ = self.post({
            "action": "equip_weapon", "item": health_weapon,
            "token": token, "revision": session.revision,
        })

        self.assertEqual(status, 200)
        self.assertEqual(session.battle.hp_max, base_hp_max + 2)
        self.assertEqual(session.battle.hp, base_hp_max - 3)

        status, _ = self.post({
            "action": "equip_weapon", "item": "weapon:0:0",
            "token": token, "revision": session.revision,
        })

        self.assertEqual(status, 200)
        self.assertEqual(session.battle.hp_max, base_hp_max)
        self.assertEqual(session.battle.hp, base_hp_max - 5)

    def test_all_class_skill_effects_spend_mana_and_change_combat(self):
        values = rules.calculate_stats(game_data.CLASSES[0][3], (6, 0, 0, 0, 0))
        state = rules.BattleState(
            rules.make_playable_board(random.Random(321)), 5, 26, 100, 100, 0, 100
        )
        for kind, _ in game_data.SKILL_EFFECTS:
            skill = {"kind": kind, "potency": 1}
            result, applied = rules.use_class_skill(state, values, skill, enemy_defense=2)
            with self.subTest(kind=kind):
                self.assertEqual(applied, kind)
                self.assertEqual(result.mana, 0)
                self.assertTrue(
                    result.enemy_hp < state.enemy_hp or result.hp > state.hp
                    or result.shield > state.shield or result.statuses
                )

    def test_skills_unlock_by_level_and_equipped_skill_changes_effect(self):
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        self.assertEqual(len(servidor.available_skills(session)), 1)
        token = "test-token"
        servidor.SESSIONS[token] = session
        session.level = 2
        status, html = self.post({
            "action": "skills", "token": token, "revision": 0,
        })
        self.assertEqual(status, 200)
        self.assertIn("Ação Precisa de Agricultor", html)
        self.assertIn("EQUIPAR", html)
        status, html = self.post({
            "action": "equip_skill", "skill": "skill:0:1",
            "token": token, "revision": 1,
        })
        self.assertEqual(status, 200)
        self.assertEqual(session.skill_id, "skill:0:1")
        self.assertIn("Ação Precisa de Agricultor equipada", html)
        self.assertEqual(servidor.current_skill(session)["id"], "skill:0:1")
        status, _ = self.post({
            "action": "return", "token": token, "revision": 2,
        })
        self.assertEqual(status, 200)
        session.battle = rules.replace(
            session.battle, hp=5, mana=100, enemy_hp=100, enemy_max=100
        )
        status, html = self.post({
            "action": "skill", "token": token, "revision": 3,
        })
        self.assertEqual(status, 200)
        self.assertIn("Ação Precisa de Agricultor usada", html)
        self.assertEqual(session.battle.mana, 0)
        self.assertLess(session.battle.enemy_hp, 100)
        self.assertEqual(self.post({
            "action": "equip_skill", "skill": "skill:1:0",
            "token": token, "revision": 4,
        })[0], 400)

    def test_skill_get_flow_explains_equipping_and_using_at_full_mana(self):
        token, session = self.campaign_token()
        session.level = 2
        initial_html = servidor.battle_page(token, session)
        equipped_name = servidor.current_skill(session)["name"]
        self.assertIn(f"Habilidade equipada: {equipped_name}", initial_html)
        self.assertIn("Combine runas M", initial_html)
        self.assertNotIn("USAR HABILIDADE:", initial_html)

        status, skills_html, _ = servidor.get_response(
            self.campaign_link("/b40", token, session, action="skills"),
        )
        self.assertEqual(status, 200)
        self.assertIn("EQUIPAR", skills_html)
        self.assertIn("isso só a seleciona, não ativa o efeito", skills_html)
        self.assertIn("toque em EQUIPAR", skills_html)
        self.assertIn("EQUIPADA — pronta", skills_html)

        equip_url = self.campaign_link(
            "/b40", token, session, action="equip_skill", skill="skill:0:1",
        )
        status, skills_html, _ = servidor.get_response(equip_url)
        self.assertEqual(status, 200)
        self.assertEqual(session.skill_id, "skill:0:1")
        self.assertIn("Ação Precisa de Agricultor equipada", skills_html)
        self.assertEqual(servidor.get_response(equip_url)[0], 409)

        status, battle_html, _ = servidor.get_response(
            self.campaign_link("/b40", token, session, action="return"),
        )
        self.assertEqual(status, 200)
        self.assertIn("Habilidade equipada: Ação Precisa de Agricultor", battle_html)
        self.assertNotIn("USAR HABILIDADE:", battle_html)
        session.battle = rules.replace(
            session.battle, mana=100, enemy_hp=100, enemy_max=100,
        )
        battle_html = servidor.battle_page(token, session)
        self.assertIn(
            "USAR HABILIDADE: Ação Precisa de Agricultor (mana 100%)",
            battle_html,
        )

        use_url = self.campaign_link("/b40", token, session, action="skill")
        status, battle_html, _ = servidor.get_response(use_url)
        self.assertEqual(status, 200)
        self.assertIn("Ação Precisa de Agricultor usada", battle_html)
        self.assertEqual(session.battle.mana, 0)
        self.assertNotIn("USAR HABILIDADE:", battle_html)
        self.assertEqual(servidor.get_response(use_url)[0], 409)
        unchanged = session.battle
        status, battle_html, _ = servidor.get_response(
            self.campaign_link("/b40", token, session, action="skill"),
        )
        self.assertEqual(status, 400)
        self.assertEqual(session.battle, unchanged)
        self.assertIn("Habilidade indisponível.", battle_html)

        session.battle = rules.replace(session.battle, enemy_hp=0)
        finished_html = servidor.battle_page(token, session)
        self.assertNotIn("USAR HABILIDADE:", finished_html)
        status, _, _ = servidor.get_response(
            self.campaign_link("/b40", token, session, action="skill"),
        )
        self.assertEqual(status, 400)

    def test_encounters_scale_rewards_and_regions_over_time(self):
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        first = servidor.encounter_stats(session)
        session.victories = 3
        after_three = servidor.encounter_stats(session)
        self.assertEqual(after_three["hp"], first["hp"] + 3)
        self.assertEqual(after_three["xp"], first["xp"] + 2)
        session.victories = 5
        after_five = servidor.encounter_stats(session)
        self.assertNotEqual(after_five["region"], first["region"])
        session.victories = 9
        after_nine = servidor.encounter_stats(session)
        self.assertEqual(after_nine["attack"], first["attack"] + 1)

    def test_every_catalog_creature_and_boss_has_a_combat_profile(self):
        encounters = game_data.DYNAMIC_ENCOUNTERS
        self.assertEqual(len(game_data.CREATURES), 150)
        self.assertEqual(len(game_data.BOSSES), 50)
        self.assertEqual(len(encounters), 200)
        for index, enemy in enumerate(encounters):
            with self.subTest(enemy=enemy["name"]):
                self.assertEqual(enemy["is_boss"], index >= len(game_data.CREATURES))
                self.assertGreater(enemy["hp"], 0)
                self.assertGreater(enemy["attack"], 0)
                self.assertGreaterEqual(enemy["defense"], 0)
                self.assertGreater(enemy["xp"], 0)
                self.assertGreater(enemy["coins"], 0)
                self.assertIn(enemy["region"], game_data.REGIONS)
                self.assertIn(enemy["ability"], {item[0] for item in game_data.ENEMY_ABILITIES})

    def test_board_expands_at_campaign_milestones_and_shows_joker_choice(self):
        self.assertEqual(
            [servidor.board_size_for_victories(n) for n in (0, 14, 15, 34, 35)],
            [4, 4, 5, 5, 6],
        )
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        token = "test-token"
        for wins, size in ((14, 4), (15, 5), (35, 6)):
            with self.subTest(wins=wins):
                board = rules.make_playable_board(
                    random.Random(wins), size=size, with_wildcard=True
                )
                session.victories = wins
                session.battle = rules.replace(
                    session.battle, board=board, enemy_hp=20, enemy_max=20
                )
                session.selected = board.index(rules.SPECIAL_RUNE)
                html = servidor.battle_page(token, session)
                self.assertIn(f"Tabuleiro {size}x{size}", html)
                self.assertIn("CORINGA (*): escolha qual runa", html)
                self.assertIn("wildcard_choice=", html)
                board_html = re.search(
                    r'<table class="tabuleiro".*?</table>', html, re.DOTALL,
                ).group(0)
                self.assertEqual(board_html.count("<tr>"), size)
                self.assertEqual(len(re.findall(r"<td\b", board_html)), size * size)
                self.assertEqual(len(re.findall(r"<a\b", board_html)), size * size)
                self.assertNotIn("<button", board_html)

    def test_campaign_navigation_uses_get_by_default_and_preserves_session(self):
        token, session = self.campaign_token()
        before = (
            session.class_index, session.distribution, session.battle,
            session.xp, session.level, session.coins, session.weapon_id,
            session.relic_id, session.skill_id, session.victories,
        )
        html = servidor.battle_page(token, session)
        self.assertIn(
            f'href="{escape(self.campaign_link("/b40", token, session, action="inventory"))}"',
            html,
        )
        self.assertIn(
            f'href="{escape(self.campaign_link("/b40", token, session, action="skills"))}"',
            html,
        )
        self.assertNotIn("<form", html)

        inventory_url = self.campaign_link(
            "/b40", token, session, action="inventory",
        )
        status, html, _ = servidor.get_response(inventory_url)
        self.assertEqual(status, 200)
        self.assertIn("<h1>Inventário", html)
        self.assertIn(
            f'href="{escape(self.campaign_link("/b40", token, session, action="return"))}"',
            html,
        )
        self.assertNotIn("<form", html)
        self.assertEqual(session.battle, before[2])

        return_url = self.campaign_link(
            "/b40", token, session, action="return",
        )
        status, html, _ = servidor.get_response(return_url)
        self.assertEqual(status, 200)
        self.assertIn("<h1>Combate", html)

        skills_url = self.campaign_link(
            "/b40", token, session, action="skills",
        )
        status, html, _ = servidor.get_response(skills_url)
        self.assertEqual(status, 200)
        self.assertIn("<h1>Habilidades", html)
        self.assertNotIn("<form", html)
        self.assertEqual(session.battle, before[2])

        return_url = self.campaign_link(
            "/b40", token, session, action="return",
        )
        status, html, _ = servidor.get_response(return_url)
        self.assertEqual(status, 200)
        self.assertIn("<h1>Combate", html)
        self.assertEqual(before, (
            session.class_index, session.distribution, session.battle,
            session.xp, session.level, session.coins, session.weapon_id,
            session.relic_id, session.skill_id, session.victories,
        ))

    def test_b40_action_rejects_old_revision_and_legacy_item(self):
        token, session = self.campaign_token()
        old_url = self.campaign_link(
            "/b40", token, session, action="inventory",
        )
        status, _, _ = servidor.get_response(old_url)
        self.assertEqual(status, 200)
        replay = servidor.get_response(old_url)
        self.assertEqual(replay[0], 409)
        self.assertIn("já mudou", replay[1])

        status, _, _ = servidor.get_response(
            f"/b40?token={token}&revision={session.revision}"
            "&action=buy&item=not-an-item"
        )
        self.assertEqual(status, 400)

    def test_b40_get_purchase_equipment_skill_and_merchant_transitions(self):
        token, session = self.campaign_token()
        session.coins = 1000
        session.screen = "merchant"
        session.shop_offers = ("weapon:0:1", "relic:0")
        original_coins = session.coins

        buy_url = self.campaign_link(
            "/b40", token, session, action="buy", item="weapon:0:1",
        )
        status, html, _ = servidor.get_response(buy_url)
        self.assertEqual(status, 200)
        self.assertEqual(session.coins, original_coins - servidor.WEAPONS["weapon:0:1"]["price"])
        self.assertIn("weapon:0:1", session.inventory_weapons)
        spent = session.coins
        self.assertEqual(servidor.get_response(buy_url)[0], 409)
        self.assertEqual(session.coins, spent)
        self.assertEqual(session.inventory_weapons.count("weapon:0:1"), 1)

        status, html, _ = servidor.get_response(
            self.campaign_link("/b40", token, session, action="inventory"),
        )
        self.assertEqual(status, 200)
        self.assertIn("<h1>Inventário", html)
        self.assertNotIn("<form", html)
        equip_url = self.campaign_link(
            "/b40", token, session, action="equip_weapon", item="weapon:0:1",
        )
        status, _, _ = servidor.get_response(equip_url)
        self.assertEqual(status, 200)
        self.assertEqual(session.weapon_id, "weapon:0:1")
        status, _, _ = servidor.get_response(
            self.campaign_link("/b40", token, session, action="return"),
        )
        self.assertEqual(status, 200)
        buy_relic_url = self.campaign_link(
            "/b40", token, session, action="buy", item="relic:0",
        )
        status, _, _ = servidor.get_response(buy_relic_url)
        self.assertEqual(status, 200)
        status, _, _ = servidor.get_response(
            self.campaign_link("/b40", token, session, action="inventory"),
        )
        self.assertEqual(status, 200)
        equip_relic_url = self.campaign_link(
            "/b40", token, session, action="equip_relic", item="relic:0",
        )
        status, _, _ = servidor.get_response(equip_relic_url)
        self.assertEqual(status, 200)
        self.assertEqual(session.relic_id, "relic:0")
        status, _, _ = servidor.get_response(
            self.campaign_link("/b40", token, session, action="return"),
        )
        self.assertEqual(status, 200)

        session.level = 2
        skills_url = self.campaign_link(
            "/b40", token, session, action="skills",
        )
        status, html, _ = servidor.get_response(skills_url)
        self.assertEqual(status, 200)
        self.assertIn('href="/b40?', html)
        equip_skill_url = self.campaign_link(
            "/b40", token, session, action="equip_skill", skill="skill:0:1",
        )
        status, _, _ = servidor.get_response(equip_skill_url)
        self.assertEqual(status, 200)
        self.assertEqual(session.skill_id, "skill:0:1")

        return_url = self.campaign_link(
            "/b40", token, session, action="return",
        )
        status, html, _ = servidor.get_response(return_url)
        self.assertEqual(status, 200)
        self.assertIn("<h1>Mercador itinerante", html)
        continue_url = self.campaign_link(
            "/b40", token, session, action="continue",
        )
        status, html, _ = servidor.get_response(continue_url)
        self.assertEqual(status, 200)
        self.assertEqual(session.screen, "battle")
        self.assertIn("<h1>Combate", html)

    def test_b40_status_reports_automatic_get_navigation(self):
        status, html, _ = servidor.get_response("/")
        self.assertEqual(status, 200)
        self.assertIn("VERSÃO B40 / NAVEGADOR ANTIGO", html)
        status, html, _ = servidor.get_response("/b40-status")
        self.assertEqual(status, 200)
        self.assertIn("Diagnóstico de compatibilidade B40", html)
        self.assertIn("usam links GET simples em todas as telas", html)

    def test_campaign_victory_and_merchant_pages_render_only_get_controls(self):
        token, session = self.campaign_token()
        session.battle = rules.replace(
            session.battle, enemy_hp=0,
        )
        session.attribute_points = 1
        victory_html = servidor.battle_page(token, session)
        self.assertNotIn("<form", victory_html)
        self.assertIn('action=allocate&amp;stat=0', victory_html)
        self.assertIn('action=next', victory_html)

        session.screen = "merchant"
        session.coins = 1000
        session.shop_offers = ("weapon:0:1", "relic:0")
        merchant_html = servidor.merchant_page(token, session)
        self.assertNotIn("<form", merchant_html)
        self.assertIn('action=buy&amp;item=weapon%3A0%3A1', merchant_html)
        self.assertIn('action=continue', merchant_html)
        self.assertIn('action=inventory', merchant_html)

    def test_campaign_session_action_pages_never_render_post_forms(self):
        token, session = self.campaign_token()
        for screen, renderer in (
            ("battle", servidor.battle_page),
            ("inventory", servidor.inventory_page),
            ("skills", servidor.skill_page),
            ("merchant", servidor.merchant_page),
        ):
            with self.subTest(screen=screen):
                session.screen = screen
                if screen == "battle":
                    session.battle = rules.replace(session.battle, mana=100)
                elif screen == "inventory":
                    session.inventory_weapons.append("weapon:0:1")
                    session.inventory_relics.append("relic:0")
                elif screen == "skills":
                    session.level = 2
                elif screen == "merchant":
                    session.coins = 1000
                    session.shop_offers = ("weapon:0:1", "relic:0")
                html = renderer(token, session)
                self.assertNotIn("<form", html)
                self.assertNotIn("<button", html)
                self.assertIn("/b40?", html)

    def test_campaign_board_selection_uses_a_grid_and_does_not_change_game_state(self):
        token, session = self.campaign_token()
        for size in (4, 5, 6):
            board = rules.make_playable_board(
                random.Random(size), size=size, with_wildcard=True,
            )
            session.battle = rules.replace(session.battle, board=board)
            session.revision = 0
            for position in range(size * size):
                row, col = divmod(position, size)
                disabled_count = int(row == 0) + int(row == size - 1)
                disabled_count += int(col == 0) + int(col == size - 1)
                with self.subTest(size=size, position=position):
                    before = session.battle
                    progress = (
                        session.class_index, session.distribution, session.xp,
                        session.level, session.coins, session.attribute_points,
                        session.weapon_id, session.relic_id, session.skill_id,
                        session.victories, tuple(session.inventory_weapons),
                        tuple(session.inventory_relics), session.enemy_index,
                    )
                    status, html, _ = servidor.get_response(
                        self.campaign_link(
                            "/board", token, session, position=position,
                        ),
                    )
                    self.assertEqual(status, 200)
                    board_html = re.search(
                        r'<table class="tabuleiro".*?</table>', html, re.DOTALL,
                    ).group(0)
                    self.assertEqual(board_html.count("<tr>"), size)
                    self.assertEqual(len(re.findall(r"<td\b", board_html)), size * size)
                    self.assertEqual(len(re.findall(r"<a\b", board_html)), size * size)
                    self.assertIn('border="1"', board_html)
                    self.assertEqual(board_html.count("<b>"), 1)
                    self.assertEqual(html.count('class="direction-disabled"'), disabled_count)
                    directions_html = re.search(
                        r'<table class="directions-pad".*?</table>', html, re.DOTALL,
                    ).group(0)
                    self.assertEqual(directions_html.count("<tr>"), 3)
                    self.assertEqual(directions_html.count("<td"), 9)
                    self.assertIn('href="/move?', html)
                    self.assertNotIn('name="position"', html)
                    self.assertNotIn("<button", board_html)
                    self.assertEqual(session.battle, before)
                    self.assertEqual(session.revision, 0)
                    self.assertEqual(session.selected, position)
                    self.assertEqual(progress, (
                        session.class_index, session.distribution, session.xp,
                        session.level, session.coins, session.attribute_points,
                        session.weapon_id, session.relic_id, session.skill_id,
                        session.victories, tuple(session.inventory_weapons),
                        tuple(session.inventory_relics), session.enemy_index,
                    ))
                    self.assertIn("HP:", html)
                    self.assertIn("INIMIGO:", html)
                    self.assertIn("PERSONAGEM:", html)
                    status, headers, body = self.wsgi_request(
                        "GET",
                        self.campaign_link(
                            "/board", token, session, position=position,
                        ),
                    )
                    self.assertEqual(status, 200)
                    self.assertIn("no-store", headers["Cache-Control"])
                    self.assertIn("no-cache", headers["Cache-Control"])
                    self.assertEqual(headers["Pragma"], "no-cache")
                    self.assertEqual(headers["Referrer-Policy"], "no-referrer")
                    self.assertIn("directions-pad", body)
        status, invalid_html, _ = servidor.get_response(
            self.campaign_link("/board", token, session, position=99),
        )
        self.assertEqual(status, 400)
        self.assertIn("Seleção inválida.", invalid_html)

    def test_campaign_get_moves_preserve_invalid_state_and_reject_replays(self):
        board, left, right, _, _ = rules.make_board("M", 5)
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        session.battle = rules.replace(
            session.battle, board=board, enemy_hp=100, enemy_max=100,
        )
        token, session = self.campaign_token(session)
        invalid = next(
            (position, direction)
            for position in range(len(board))
            for direction in rules.MOVE_DELTAS
            if rules.adjacent_position(position, direction) is not None
            and not rules.attempt_move(board, position, direction)[1]
        )
        before = session.battle
        progress = (
            session.class_index, session.distribution, session.xp, session.level,
            session.coins, session.attribute_points, session.weapon_id,
            session.relic_id, session.skill_id, session.victories,
            tuple(session.inventory_weapons), tuple(session.inventory_relics),
            session.enemy_index,
        )
        selected_url = self.campaign_link(
            "/board", token, session, position=invalid[0],
        )
        status, selected_html, _ = servidor.get_response(selected_url)
        self.assertEqual(status, 200)
        self.assertIn("directions-pad", selected_html)
        self.assertEqual(session.battle, before)
        self.assertEqual(session.revision, 0)
        self.assertEqual(session.selected, invalid[0])

        invalid_url = self.campaign_link(
            "/move", token, session, position=invalid[0], direction=invalid[1],
        )
        status, html, _ = servidor.get_response(invalid_url)
        self.assertEqual(status, 200)
        self.assertIn("Combinação inválida. Nenhuma peça foi movida.", html)
        self.assertEqual(session.battle, before)
        self.assertEqual(session.revision, 1)
        self.assertEqual(progress, (
            session.class_index, session.distribution, session.xp, session.level,
            session.coins, session.attribute_points, session.weapon_id,
            session.relic_id, session.skill_id, session.victories,
            tuple(session.inventory_weapons), tuple(session.inventory_relics),
            session.enemy_index,
        ))
        status, _, _ = servidor.get_response(invalid_url)
        self.assertEqual(status, 409)
        self.assertEqual(session.battle, before)
        self.assertEqual(session.revision, 1)
        status, _, _ = servidor.get_response(
            self.campaign_link(
                "/board", token, session, position=(invalid[0] + 1) % len(board),
            ),
        )
        self.assertEqual(status, 200)
        status, _, _ = servidor.get_response(invalid_url)
        self.assertEqual(status, 409)

        valid_direction = "right" if right == left + 1 else "down"
        valid_url = self.campaign_link(
            "/move", token, session, position=left, direction=valid_direction,
        )
        status, selected_html, _ = servidor.get_response(
            self.campaign_link("/board", token, session, position=left),
        )
        self.assertEqual(status, 200)
        self.assertIn(
            valid_url.split("?", 1)[1].replace("&", "&amp;"),
            selected_html,
        )
        before_valid = session.battle
        with patch.object(servidor, "RNG", random.Random(2)):
            status, html, _ = servidor.get_response(valid_url)
        self.assertEqual(status, 200)
        self.assertIn("Combinação válida", html)
        self.assertEqual(session.battle.turn, before_valid.turn + 1)
        self.assertNotEqual(session.battle.board, before_valid.board)
        after_valid = session.battle
        status, _, _ = servidor.get_response(valid_url)
        self.assertEqual(status, 409)
        self.assertEqual(session.battle, after_valid)

    def test_campaign_wildcard_links_offer_only_valid_choices(self):
        candidate = None
        for seed in range(100):
            board = rules.make_playable_board(
                random.Random(seed), with_wildcard=True,
            )
            for position in range(len(board)):
                for direction in rules.MOVE_DELTAS:
                    neighbor = rules.adjacent_position(position, direction)
                    if neighbor is None or rules.SPECIAL_RUNE not in (
                        board[position], board[neighbor],
                    ):
                        continue
                    for rune in rules.SYMBOLS:
                        if rules.attempt_move(board, position, direction, rune)[1]:
                            candidate = board, position, direction, rune
                            break
                    if candidate:
                        break
                if candidate:
                    break
            if candidate:
                break
        self.assertIsNotNone(candidate)
        board, position, direction, rune = candidate
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        session.battle = rules.replace(
            session.battle, board=board, enemy_hp=100, enemy_max=100,
        )
        token, session = self.campaign_token(session)
        status, html, _ = servidor.get_response(
            self.campaign_link("/board", token, session, position=position),
        )
        self.assertEqual(status, 200)
        self.assertIn("CORINGA (*): escolha qual runa", html)
        self.assertIn("A = ataque | D = defesa | V = cura | M = mana", html)
        for choice in rules.SYMBOLS:
            self.assertIn(
                f"direction={direction}&amp;wildcard_choice={choice}", html,
            )
        self.assertIn('wildcard_choice=A', html)
        self.assertIn('wildcard_choice=D', html)
        self.assertIn('wildcard_choice=V', html)
        self.assertIn('wildcard_choice=M', html)
        self.assertNotIn('<select name="wildcard_choice"', html)
        before = session.battle
        status, html, _ = servidor.get_response(
            self.campaign_link(
                "/move", token, session, position=position, direction=direction,
            ),
        )
        self.assertEqual(status, 400)
        self.assertIn("Escolha a runa que o * representa", html)
        self.assertEqual(session.battle, before)
        self.assertEqual(session.revision, 0)
        with patch.object(servidor, "RNG", random.Random(5)):
            status, html, _ = servidor.get_response(
                self.campaign_link(
                    "/move", token, session, position=position, direction=direction,
                    wildcard_choice=rune,
                ),
            )
        self.assertEqual(status, 200)
        self.assertIn("Combinação válida", html)
        self.assertEqual(session.battle.turn, 1)

        normal_position = next(
            pos for pos, rune_at_pos in enumerate(board)
            if rune_at_pos != rules.SPECIAL_RUNE
            and all(
                (neighbor := rules.adjacent_position(pos, candidate_direction)) is None
                or board[neighbor] != rules.SPECIAL_RUNE
                for candidate_direction in rules.MOVE_DELTAS
            )
        )
        session.battle = rules.replace(session.battle, board=board)
        status, normal_html, _ = servidor.get_response(
            self.campaign_link(
                "/board", token, session, position=normal_position,
            ),
        )
        self.assertEqual(status, 200)
        self.assertNotIn("CORINGA (*):", normal_html)
        self.assertNotIn("wildcard_choice=", normal_html)

    def test_campaign_rune_colors_only_style_the_letters_and_keep_labels(self):
        token, session = self.campaign_token()
        html = servidor.battle_page(token, session)
        for rune, color in servidor.RUNE_COLORS.items():
            with self.subTest(rune=rune):
                self.assertIn(
                    f'<span style="color:{color}">{rune}</span>',
                    html,
                )
        board_html = re.search(
            r'<table class="tabuleiro".*?</table>', html, re.DOTALL,
        ).group(0)
        self.assertEqual(board_html.count("<td"), 16)
        for rune in set(session.battle.board):
            self.assertIn(
                f'<span style="color:{servidor.RUNE_COLORS[rune]}">{rune}</span>',
                board_html,
            )
        self.assertNotIn("bgcolor", board_html)

    def test_campaign_get_access_logs_redact_session_token(self):
        token, session = self.campaign_token()
        path = self.campaign_link("/board", token, session, position=0)
        with self.assertLogs("servidor", level="INFO") as logs:
            status, _, body = self.get(path)
        self.assertEqual(status, 200)
        self.assertIn(b"directions-pad", body)
        self.assertNotIn(token, "\n".join(logs.output))
        self.assertIn("[query redacted]", "\n".join(logs.output))
        self.assertIn("rota=/board método=GET", "\n".join(logs.output))
        self.assertIn("ação=select status=200", "\n".join(logs.output))

    def test_battle_displays_ascii_scene_for_every_region(self):
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        for index, region in enumerate(game_data.REGIONS):
            with self.subTest(region=region):
                session.enemy_index = index
                session.victories = index * 5
                html = servidor.battle_page("test-token", session)
                self.assertIn(f"Região: {region}", html)
                self.assertIn(servidor.REGION_SCENES[region][0], html)
                self.assertIn(f"<pre>{servidor.REGION_SCENES[region][1]}</pre>", html)
                self.assertIn("Turno 0", html)
                self.assertNotIn("<script", html)

    def test_battle_player_portraits_are_distinct_ascii_and_selector_is_unchanged(self):
        portraits = [
            gerar.ascii_player(index, character[0])
            for index, character in enumerate(game_data.CLASSES)
        ]
        self.assertEqual(len(set(portraits)), len(game_data.CLASSES))
        for index, character in enumerate(game_data.CLASSES):
            with self.subTest(character=character[0]):
                art = re.search(r"<pre>(.*?)</pre>", portraits[index], re.DOTALL).group(1)
                drawing = art.splitlines()[:-1]
                self.assertTrue("".join(drawing).isascii())
                self.assertLessEqual(max(map(len, drawing)), 40)

        selector = servidor.start_page()
        options = re.findall(r'<option value="\d+">([^<]+)</option>', selector)
        self.assertEqual(
            options,
            [f'{item[0]} ({gerar.class_points(item[0])} pontos)' for item in game_data.CLASSES],
        )
        self.assertNotIn("<pre>", selector)

        for index, character in enumerate(game_data.CLASSES):
            points = gerar.class_points(character[0])
            session = servidor.new_session(index, (points, 0, 0, 0, 0))
            html = servidor.battle_page("test-token", session)
            with self.subTest(character=character[0]):
                self.assertIn(f'<h2>PERSONAGEM: {character[0]} Nv. 1</h2>', html)
                self.assertIn(portraits[index], html)
                self.assertNotIn(gerar.battle_player_art(index), html)
                self.assertLess(html.index("INIMIGO:"), html.index("PERSONAGEM:"))
                self.assertLess(html.index("PERSONAGEM:"), html.index("Selecione uma peça"))
                self.assertNotIn("<script", html)

    def test_battle_enemy_portraits_cover_every_catalog_entry_in_ascii(self):
        portraits = [
            gerar.battle_enemy_art(index, enemy["name"])
            for index, enemy in enumerate(game_data.DYNAMIC_ENCOUNTERS)
        ]
        category_examples = (
            ("Elemental de Poeira", ".-*-."), ("Serpe do Brejo", "/~~~"),
            ("A Fênix de Inverno", "/\\_v"), ("O Leviatã Submerso", ".-<o>"),
            ("Vespa Rubra", "(o o)"), ("Golem de Cascalho", "+----+"),
            ("Fantasma do Moinho", ".----"),
            ("Mãe-Raiz, Senhora do Bosque", "(o_o)"), ("Orc Batedor", "/(O)\\"),
            ("Rato de Cinzas", "(o.o )"),
        )
        for name, signature in category_examples:
            index = next(
                i for i, enemy in enumerate(game_data.DYNAMIC_ENCOUNTERS)
                if name.casefold() == enemy["name"].casefold()
            )
            self.assertIn(signature, portraits[index])
        for index, (enemy, art) in enumerate(zip(game_data.DYNAMIC_ENCOUNTERS, portraits)):
            with self.subTest(enemy=enemy["name"]):
                self.assertTrue(art.strip())
                self.assertTrue(art.isascii())
                self.assertLessEqual(max(map(len, art.splitlines())), 14)
                self.assertIsNone(re.search(r"\b[CB]\d{3}\b", art))
                self.assertEqual(art.startswith("   ^^^\n"), enemy["is_boss"])

    def test_selected_player_stays_the_same_when_a_boss_replaces_the_enemy(self):
        index = 19
        session = servidor.new_session(index, (gerar.class_points("Guerreiro"), 0, 0, 0, 0))
        initial_page = servidor.battle_page("test-token", session)
        player_portrait = re.search(
            r'<h2>PERSONAGEM:.*?</h2><pre>(.*?)</pre>', initial_page, re.DOTALL
        ).group(1)
        self.assertIn("PERSONAGEM: Guerreiro", initial_page)
        initial_enemy = servidor.encounter_stats(session)["name"]
        self.assertIn(
            f'<pre>{escape(gerar.battle_enemy_art(session.enemy_index, initial_enemy))}</pre>',
            initial_page,
        )

        session.victories = 5
        session.level = 8
        with patch.object(servidor, "RNG", PredictableRng(7, chance=0.01)):
            servidor.start_next_battle(session)

        enemy = servidor.encounter_stats(session)
        next_page = servidor.battle_page("test-token", session)
        next_player_portrait = re.search(
            r'<h2>PERSONAGEM:.*?</h2><pre>(.*?)</pre>', next_page, re.DOTALL
        ).group(1)
        self.assertTrue(enemy["is_boss"])
        self.assertNotEqual(enemy["name"], initial_enemy)
        self.assertEqual(next_player_portrait, player_portrait)
        self.assertIn(f'INIMIGO: CHEFE: {enemy["name"]} Nv.', next_page)
        self.assertIn(
            f'<pre>{escape(gerar.battle_enemy_art(session.enemy_index, enemy["name"]))}</pre>',
            next_page,
        )
        self.assertIn("Selecione uma peça", next_page)

    def test_boss_can_be_selected_as_a_distinct_campaign_encounter(self):
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        session.victories = 5
        session.level = 8
        with patch.object(servidor, "RNG", PredictableRng(7, chance=0.01)):
            servidor.start_next_battle(session)
        enemy = servidor.encounter_stats(session)
        self.assertTrue(enemy["is_boss"])
        self.assertIn("CHEFE:", servidor.battle_page("test-token", session))

    def test_move_updates_session_and_old_form_cannot_repeat_it(self):
        board, left, right, _, _ = rules.make_board("M", 5)
        with patch.object(rules, "make_playable_board", return_value=board):
            status, html = self.post({
                "action": "start", "class": "0", "FOR": "6", "AGI": "0",
                "VIG": "0", "INT": "0", "ESP": "0",
            })
        self.assertEqual(status, 200)
        token = session_token_from(html)
        status, _ = self.post({"action": "select", "position": left, "token": token, "revision": 0})
        self.assertEqual(status, 200)
        action = {
            "action": "move", "direction": "right" if right == left + 1 else "down",
            "token": token, "revision": 1,
        }
        with patch.object(servidor, "RNG", random.Random(2)):
            status, html = self.post(action)
        self.assertEqual(status, 200)
        self.assertIn("Combinação válida", html)
        session = servidor.SESSIONS[token]
        after = session.battle
        self.assertEqual(after.turn, 1)
        self.assertNotEqual(after.board, board)
        status, _ = self.post(action)
        self.assertEqual(status, 409)
        self.assertEqual(session.battle, after)

    def test_victory_rewards_once_and_next_battle_keeps_progress(self):
        board, left, right, _, _ = rules.make_board("A", 2)
        with patch.object(rules, "make_playable_board", return_value=board):
            status, html = self.post({
                "action": "start", "class": "0", "FOR": "6", "AGI": "0",
                "VIG": "0", "INT": "0", "ESP": "0",
            })
        self.assertEqual(status, 200)
        token = session_token_from(html)
        session = servidor.SESSIONS[token]
        session.battle = rules.replace(session.battle, enemy_hp=1)
        session.xp = 10
        self.assertEqual(
            self.post({"action": "select", "position": left, "token": token, "revision": 0})[0], 200
        )
        action = {
            "action": "move", "direction": "right" if right == left + 1 else "down",
            "token": token, "revision": 1,
        }
        with patch.object(servidor, "RNG", random.Random(2)):
            status, html = self.post(action)
        self.assertEqual(status, 200)
        self.assertIn("VITÓRIA", html)
        self.assertEqual((session.xp, session.coins, session.level, session.attribute_points), (20, 4, 2, 2))
        self.assertEqual(self.post(action)[0], 409)
        self.assertEqual((session.xp, session.coins, session.victories), (20, 4, 1))
        old_hp = session.battle.hp
        status, _ = self.post({"action": "allocate", "stat": "2", "token": token, "revision": 2})
        self.assertEqual(status, 200)
        self.assertEqual(session.attribute_points, 1)
        self.assertEqual(session.battle.hp, old_hp + 2)
        with patch.object(servidor, "RNG", PredictableRng(3)):
            status, html = self.post({"action": "next", "token": token, "revision": 3})
        self.assertEqual(status, 200)
        self.assertIn("Novo encontro", html)
        self.assertNotEqual(session.enemy_index, 0)
        self.assertEqual((session.xp, session.coins, session.level, session.attribute_points), (20, 4, 2, 1))
        self.assertEqual(session.battle.hp, old_hp + 2)
        self.assertGreater(session.battle.enemy_hp, 0)

    def test_merchant_purchase_inventory_and_real_equipment_effects(self):
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        token = "test-token"
        session.coins = 200
        session.screen = "merchant"
        session.shop_offers = ("weapon:1:0", "relic:0", "weapon:0:1")
        servidor.SESSIONS[token] = session
        weapon_price = servidor.WEAPONS["weapon:1:0"]["price"]
        relic_price = servidor.RELICS["relic:0"]["price"]
        status, _ = self.post({
            "action": "buy", "item": "weapon:1:0", "token": token, "revision": 0,
        })
        self.assertEqual(status, 200)
        self.assertIn("weapon:1:0", session.inventory_weapons)
        self.assertEqual(session.coins, 200 - weapon_price)
        status, html = self.post({
            "action": "equip_weapon", "item": "weapon:1:0", "token": token, "revision": 1,
        })
        self.assertEqual(status, 400)
        self.assertIn("não é compatível", html)
        self.assertEqual(session.weapon_id, "weapon:0:0")
        status, _ = self.post({
            "action": "buy", "item": "relic:0", "token": token, "revision": 1,
        })
        self.assertEqual(status, 200)
        self.assertIn("relic:0", session.inventory_relics)
        self.assertEqual(session.coins, 200 - weapon_price - relic_price)
        before_attack = servidor.current_values(session)["attack"]
        before_hp_max = session.battle.hp_max
        status, html = self.post({
            "action": "equip_relic", "item": "relic:0", "token": token, "revision": 2,
        })
        self.assertEqual(status, 200)
        self.assertEqual(servidor.current_values(session)["attack"], before_attack + 1)
        self.assertEqual(session.battle.hp_max, before_hp_max)
        self.assertEqual(session.relic_id, "relic:0")
        self.assertIn("Anel da Brasa", html)
        weapon_upgrade = "weapon:0:1"
        upgrade_price = servidor.WEAPONS[weapon_upgrade]["price"]
        status, _ = self.post({
            "action": "buy", "item": weapon_upgrade, "token": token, "revision": 3,
        })
        self.assertEqual(status, 200)
        attack_before_weapon = servidor.current_values(session)["attack"]
        status, html = self.post({
            "action": "equip_weapon", "item": weapon_upgrade, "token": token, "revision": 4,
        })
        self.assertEqual(status, 200)
        self.assertEqual(servidor.current_values(session)["attack"], attack_before_weapon + 1)
        self.assertEqual(session.weapon_id, weapon_upgrade)
        self.assertIn("Reforçada", html)
        self.assertEqual(session.coins, 200 - weapon_price - relic_price - upgrade_price)
        self.assertEqual(self.post({
            "action": "buy", "item": "relic:0", "token": token, "revision": 4,
        })[0], 409)

    def test_merchant_appears_at_most_once_in_a_row_and_offers_real_items(self):
        session = servidor.new_session(0, (6, 0, 0, 0, 0))
        session.battle = rules.replace(session.battle, enemy_hp=0)
        token = "test-token"
        servidor.SESSIONS[token] = session
        with patch.object(servidor, "RNG", PredictableRng(2, chance=0.1)):
            status, html = self.post({"action": "next", "token": token, "revision": 0})
        self.assertEqual(status, 200)
        self.assertIn("Mercador itinerante", html)
        self.assertEqual(len(session.shop_offers), 3)
        self.assertTrue(set(session.shop_offers) <= set(servidor.WEAPONS) | set(servidor.RELICS))
        self.assertEqual(sum(item.startswith("weapon:") for item in session.shop_offers), 2)
        self.assertEqual(sum(item.startswith("relic:") for item in session.shop_offers), 1)
        status, _ = self.post({"action": "continue", "token": token, "revision": 1})
        self.assertEqual(status, 200)
        self.assertEqual(session.screen, "battle")
        self.assertTrue(session.last_was_merchant)


if __name__ == "__main__":
    unittest.main()
