"""Test d'intégration des salons de jeu : trois postes QChat jouent une manche de Perudo.

Vérifie l'arbitrage par le host (dés tirés et transmis en privé), la propagation de l'état public,
et que rien n'apparaît dans l'historique des conversations (messages invisibles).

Lancement : python3 -m unittest tests.test_games -v
"""

import os
import socket
import tempfile
import time
import unittest

from qchat.core import Core


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for(cond, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


class Node:
    def __init__(self, name):
        self.tmp = tempfile.TemporaryDirectory()
        self.events = []
        self.core = Core(home=self.tmp.name, port=free_port(), discovery=False,
                         on_event=lambda n, d: self.events.append((n, d)))
        self.core.set_name(name)
        self.core.start()

    @property
    def vk(self):
        return self.core.identity.vk_hex

    def contact(self, other):
        return self.core.store.contact_by_vk(other.vk)

    def games(self, kind=None):
        out = [d for n, d in self.events if n == "game_event" and (kind is None or d.get("kind") == kind)]
        return out

    def last_game(self, kind):
        g = self.games(kind)
        return g[-1] if g else None

    def close(self):
        self.core.stop()
        self.tmp.cleanup()


class GamesTest(unittest.TestCase):
    def setUp(self):
        self.a, self.b, self.c = Node("Alice"), Node("Bob"), Node("Chloé")

    def tearDown(self):
        for n in (self.a, self.b, self.c):
            n.close()

    def add(self, src, dst):
        cid = src.core.add_contact(dst.core.name, [("127.0.0.1", dst.core.port)])
        self.assertTrue(wait_for(lambda: src.contact(dst) is not None), "clé non récupérée")
        return cid

    def test_full_perudo_round(self):
        cid_b = self.add(self.a, self.b)
        cid_c = self.add(self.a, self.c)
        gid = self.a.core.create_group("Perudo", [cid_b, cid_c])

        # Alice (host) lance la session depuis le groupe ; Bob et Chloé reçoivent l'invitation.
        rid = self.a.core.games.launch(f"g:{gid}", "perudo")
        self.assertTrue(wait_for(lambda: self.b.last_game("invite") and
                                 self.b.last_game("invite")["room"] == rid))
        self.assertTrue(wait_for(lambda: self.c.last_game("invite") is not None))

        # Rien dans l'historique : messages invisibles.
        self.assertEqual(self.b.core.store.messages(self.b.contact(self.a).conv), [])

        # Bob puis Chloé rejoignent (sérialisé : l'ordre de table est a, b, c de façon déterministe).
        self.b.core.games.join(rid)
        self.assertTrue(wait_for(lambda: self.a.core.games.rooms[rid].order[:2] == [self.a.vk, self.b.vk]))
        self.c.core.games.join(rid)
        self.assertTrue(wait_for(lambda: len(self.a.core.games.rooms[rid].order) == 3),
                        "le host ne voit pas les 3 joueurs")
        self.assertEqual(self.a.core.games.rooms[rid].order, [self.a.vk, self.b.vk, self.c.vk])

        # Alice démarre la partie.
        self.assertTrue(self.a.core.games.start(rid))
        for node in (self.a, self.b, self.c):
            self.assertTrue(wait_for(lambda n=node: n.last_game("state") is not None),
                            "état non reçu")

        # Chacun reçoit exactement sa main (5 dés), et l'état public annonce 3×5 dés.
        for node in (self.a, self.b, self.c):
            st = node.last_game("state")
            self.assertEqual(len(st["hand"]), 5)
            self.assertEqual(len(st["state"]["players"]), 3)
            self.assertTrue(all(p["dice"] == 5 for p in st["state"]["players"]))

        # Le host connaît les mains ; un joueur ne connaît que la sienne.
        host_room = self.a.core.games.rooms[rid]
        self.assertEqual(sum(len(host_room.engine.hand(vk)) for vk in host_room.order), 15)
        self.assertEqual(self.b.last_game("state")["hand"], host_room.engine.hand(self.b.vk))

        # Tour d'Alice (premier de table). Elle enchérit « deux 2 » (toujours légal en ouverture).
        self.assertEqual(self.a.last_game("state")["state"]["turn"], self.a.vk)
        self.a.core.games.act(rid, "bid", qty=2, face=2)
        for node in (self.a, self.b, self.c):
            self.assertTrue(wait_for(lambda n=node: n.last_game("state")["state"]["bid"] == [2, 2]))
            self.assertTrue(wait_for(lambda n=node: n.last_game("state")["state"]["turn"] == self.b.vk))

        # Bob doute (« Dudo ») : dénouement révélé à tous, un joueur perd un dé.
        self.b.core.games.act(rid, "dudo")
        self.assertTrue(wait_for(lambda: (self.a.last_game("state").get("last") or {}).get("kind")
                                 == "dudo"), "dénouement du Dudo non reçu")
        last = self.a.last_game("state")["last"]
        self.assertEqual(last["kind"], "dudo")
        self.assertIn("reveal", last)
        total = sum(p["dice"] for p in self.a.last_game("state")["state"]["players"])
        self.assertEqual(total, 14)      # 15 - 1 dé perdu

        # Toujours aucun message dans les conversations.
        self.assertEqual(self.b.core.store.messages(self.b.contact(self.a).conv), [])

    def _play(self, **cfg):
        """Monte un salon a(host)+b+c jusqu'au démarrage, avec la configuration donnée. Renvoie rid."""
        cid_b = self.add(self.a, self.b)
        cid_c = self.add(self.a, self.c)
        gid = self.a.core.create_group("Perudo", [cid_b, cid_c])
        rid = self.a.core.games.launch(f"g:{gid}", "perudo")
        self.assertTrue(wait_for(lambda: self.b.last_game("invite") is not None))
        self.assertTrue(wait_for(lambda: self.c.last_game("invite") is not None))
        self.b.core.games.join(rid)
        self.assertTrue(wait_for(lambda: self.a.core.games.rooms[rid].order[:2] == [self.a.vk, self.b.vk]))
        self.c.core.games.join(rid)
        self.assertTrue(wait_for(lambda: len(self.a.core.games.rooms[rid].order) == 3))
        self.assertTrue(self.a.core.games.start(rid, **cfg))
        for node in (self.a, self.b, self.c):
            self.assertTrue(wait_for(lambda n=node: n.last_game("state") is not None))
        return rid

    def test_lives_mode_config_propagates(self):
        rid = self._play(dice=3, mode="lives", lives=2)
        for node in (self.a, self.b, self.c):
            st = node.last_game("state")["state"]
            self.assertEqual(st["mode"], "lives")
            self.assertEqual(st["max_lives"], 2)
            self.assertEqual(len(node.last_game("state")["hand"]), 3)   # 3 dés par joueur
            self.assertTrue(all(p["lives"] == 2 and p["dice"] == 3 for p in st["players"]))

    def test_chat_reaches_everyone(self):
        rid = self._play()
        self.b.core.games.send_chat(rid, "vous allez perdre")
        for node in (self.a, self.b, self.c):
            self.assertTrue(wait_for(lambda n=node: any(
                c.get("text") == "vous allez perdre" for c in n.games("chat"))), "chat non reçu")
        # Le trash-talk ne devient jamais un message stocké dans une conversation.
        for node in (self.a, self.b, self.c):
            texts = [m.text for c in node.core.store.contacts()
                     for m in node.core.store.messages(c.conv)]
            texts += [m.text for g in node.core.store.groups()
                      for m in node.core.store.messages(g.conv)]
            self.assertNotIn("vous allez perdre", texts)

    def test_autoplay_bids_for_inactive_player(self):
        rid = self._play()
        before = self.a.last_game("state")["state"]
        self.assertIsNone(before["bid"])
        self.a.core.games.autoplay(rid)        # le host joue à la place du joueur actif
        self.assertTrue(wait_for(lambda: self.a.last_game("state")["state"]["bid"] is not None))


if __name__ == "__main__":
    unittest.main()
