"""A made-up fleet for `--demo`, screenshots and tests. Nothing here talks to the internet."""
from datetime import UTC, datetime

from .esi import EsiError

PILOTS = ["Aiko Kanzaki", "Boris Renko", "Cael Lumen", "Dara Voss", "Eli Marrow", "Finn Tarsis",
          "Gala Hest", "Hale Norin", "Ira Oshen", "Juno Pell", "Kato Wren", "Lio Sandar",
          "Mira Tolk", "Nox Idris", "Orin Vale", "Pia Renn", "Quin Ardo", "Rhea Sol",
          "Sven Kael", "Tala Wynn"]
NAMES = {1000 + i: n for i, n in enumerate(PILOTS)} | {47466: "Vedmak", 33472: "Nestor", 30001381: "Kino"}


class FakeEsi:
    token_cost = 0

    def __init__(self, boss=1000, inside=12):
        self.boss = boss
        self.rows = [self._row(1000 + i) for i in range(inside)]
        self.wing_list = [{"id": 10, "name": "Wing 1", "squads": [{"id": 100, "name": "Squad 1"}]}]
        self.invites = []
        self.moves = []

    def _row(self, cid, wing=10, squad=100):
        return {"character_id": cid, "ship_type_id": 33472 if cid == 1003 else 47466, "join_time": "2026-01-01T00:00:00Z",
                "solar_system_id": 30001381, "role": "squad_member", "wing_id": wing, "squad_id": squad}

    def accept(self, cid):
        body = next(b for b in self.invites if b["character_id"] == cid)
        joined = datetime.now(UTC).isoformat()
        self.rows.append({**self._row(cid), "wing_id": -1, "squad_id": -1, "join_time": joined, **body})

    def refresh(self, client_id, refresh_token):
        return {"access_token": "tok-" + refresh_token, "refresh_token": refresh_token, "expires_in": 1200}

    def fleet_of(self, cid, token):
        if not any(r["character_id"] == cid for r in self.rows):
            return None
        return {"fleet_id": 77, "role": "squad_member", "wing_id": 10, "squad_id": 100}

    def members(self, fleet_id, token):
        if token != f"tok-{self.boss}":
            raise EsiError(404, "The fleet does not exist or you don't have access to it!")
        return [dict(r) for r in self.rows]

    def wings(self, fleet_id, token):
        return [dict(w, squads=list(w["squads"])) for w in self.wing_list]

    def create_wing(self, fleet_id, token):
        self.wing_list.append({"id": 10 + len(self.wing_list), "name": "Wing", "squads": []})
        return self.wing_list[-1]["id"]

    def create_squad(self, fleet_id, token, wing_id):
        squads = next(w for w in self.wing_list if w["id"] == wing_id)["squads"]
        squads.append({"id": wing_id * 10 + len(squads), "name": "Squad"})
        return squads[-1]["id"]

    def invite(self, fleet_id, token, body):
        if body["character_id"] == 1019:
            raise EsiError(422, "Character has a CSPA charge set")
        self.invites.append(body)

    def move(self, fleet_id, token, cid, body):
        self.moves.append(body)
        next(r for r in self.rows if r["character_id"] == cid).update({"wing_id": -1, "squad_id": -1, **body})

    def kick(self, fleet_id, token, cid):
        self.rows = [r for r in self.rows if r["character_id"] != cid]

    def ids(self, names):  # like ESI: any letter case, answered with the real spelling
        wanted = {n.lower() for n in names}
        return {n: i for i, n in NAMES.items() if n.lower() in wanted}

    def names(self, ids):
        return {i: NAMES[i] for i in ids if i in NAMES}


def demo_store(store):
    store.data["chars"] = {"1000": {"name": PILOTS[0], "refresh": store.protect("1000")}}
    store.data["groups"] = {"Out 8": list(range(1004, 1012))}
    store.data["settings"]["hotkey_group"] = "Out 8"
    store.data["settings"]["client_id"] = "demo"
    store.save = lambda: None
    return store
