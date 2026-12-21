"""Fleet logic: find the boss, list members, invite, kick, history. No I/O of its own."""
import threading
import time
from datetime import datetime

from .esi import DEFAULT_CLIENT_ID, EsiError

PENDING_SECONDS = 120
# ESI keeps the member list for 5 s, so a kicked pilot may still be listed for a moment.
KICKED_SECONDS = 10
LOG_SIZE = 100
# Fleet limits of the game: 256 pilots, 25 wings, 25 squads per wing (a squad may hold the whole fleet).
MAX_PILOTS, MAX_WINGS, MAX_SQUADS = 256, 25, 25
PLAIN = {"role": "squad_member"}


def joined_at(member):
    """ESI's join_time of a fleet member as a Unix time, or None."""
    try:
        return datetime.fromisoformat(member["join_time"]).timestamp()  # Python 3.11+ reads the Z
    except (KeyError, TypeError, ValueError):
        return None


def temporary(error):
    """No answer, too many requests or a server fault: worth trying again later, nothing is wrong with the fleet."""
    return error.status in (0, 420, 429) or error.status >= 500


class Desk:
    def __init__(self, esi, store, list_clients, now=time.time):
        self.esi = esi
        self.store = store
        self.d = store.data
        self.list_clients = list_clients
        self.now = now
        self.lock = threading.RLock()
        self.tokens = {}        # character id -> (access token, expiry time)
        self.expired = set()    # characters that have to log in again
        self.boss = None
        self.fleet_id = None
        self.status = "no_login"   # ok | no_login | no_fleet | not_boss
        self.members = []
        self.running = {}       # character id -> name, from running clients
        self.pending = {}       # character id -> time of the invite
        self.last_kicked = []
        self.kicked_at = {}     # character id -> time of the kick
        self.log = []
        self.next_poll = 0
        self.loaded_at = 0
        self.quiet_until = 0    # no fleet reads before this time: ESI did not answer or asked to slow down
        self.offline = False    # the last read of the known fleet got no answer
        self.watching = True    # is the window open and visible; the main loop keeps this up to date

    # --- helpers ---
    def client_id(self):
        return self.d["settings"]["client_id"] or DEFAULT_CLIENT_ID

    def name(self, some_id):
        return self.d["names"].get(str(some_id), f"#{some_id}")

    def say(self, key, **args):
        self.log.insert(0, {"t": self.now(), "key": key, "args": args})
        del self.log[LOG_SIZE:]

    def token(self, cid):
        cached = self.tokens.get(cid)
        if cached and cached[1] > self.now() + 30:
            return cached[0]
        char = self.d["chars"].get(str(cid))
        if not char:  # the login was removed
            raise EsiError(401, "this character is not logged in")
        try:
            saved = self.store.unprotect(char["refresh"])
        except (OSError, ValueError):  # saved on another PC or Windows account: DPAPI cannot open it
            self.expired.add(cid)
            raise EsiError(401, "the saved login cannot be read on this PC, log in again") from None
        try:
            got = self.esi.refresh(self.client_id(), saved)
        except EsiError as e:
            if e.status in (400, 401):
                self.expired.add(cid)
            raise
        self._keep(cid, got)
        return got["access_token"]

    def _keep(self, cid, got):
        self.d["chars"][str(cid)]["refresh"] = self.store.protect(got["refresh_token"])
        self.store.save()
        self.tokens[cid] = (got["access_token"], self.now() + got.get("expires_in", 1200))
        self.expired.discard(cid)

    def add_login(self, got):
        with self.lock:
            cid, name = self.esi.who(got["access_token"])
            self.d["chars"][str(cid)] = {"name": name, "refresh": ""}
            self.d["names"][str(cid)] = name
            self._keep(cid, got)
            self.say("login", name=name)
            self.refresh()

    def remove_login(self, cid):
        with self.lock:
            self.d["chars"].pop(str(cid), None)
            self.tokens.pop(cid, None)
            self.expired.discard(cid)
            if cid == self.boss:  # its fleet cannot be read any more, even if the refresh below finds nothing
                self.boss = self.fleet_id = None
                self.members = []
            self.store.save()
            self.refresh()

    def _learn_names(self, ids):
        missing = [i for i in ids if str(i) not in self.d["names"]]
        if not missing:
            return
        try:
            for some_id, name in self.esi.names(missing).items():
                self.d["names"][str(some_id)] = name
            self.store.save()
        except EsiError:
            pass

    def resolve(self, names, fresh=False):
        """Character names -> ids, through the cache. Unknown names are dropped.

        ESI matches names in any letter case and answers with the real spelling. `fresh` asks again
        for names cached as unknown: a name the user typed may have been wrong before."""
        with self.lock:  # changes the saved data, like every other writer
            return self._resolve(names, fresh)

    def _resolve(self, names, fresh):
        cache = self.d["ids"]
        missing = [n for n in names if n not in cache or (fresh and not cache[n])]
        if missing:
            try:
                found = self.esi.ids(missing)
            except EsiError:
                found = None
            if found is not None:
                found = {n.lower(): (n, i) for n, i in found.items()}
                for n in missing:
                    real, cache[n] = found.get(n.lower(), (n, 0))
                    if cache[n]:
                        self.d["names"][str(cache[n])] = real
                self.store.save()
        return {cache[n]: n for n in names if cache.get(n)}

    def set_folder(self, name, ids, old=""):
        """Save a folder of pilots under a name; `ids=None` deletes it. `old` is its name before a rename."""
        with self.lock:
            name = name.strip()[:40]
            folders = self.d["folders"]
            if ids is None or not name:
                folders.pop(name, None)
            else:
                if old in folders and old != name:  # a renamed folder keeps its place in the list
                    self.d["folders"] = folders = {(name if f == old else f): v for f, v in folders.items() if f != name}
                folders[name] = [int(i) for i in dict.fromkeys(ids)]
            self.store.save()

    def move_to_folder(self, cid, src, dst):
        """Take a pilot out of folder `src` and put it into folder `dst`; "" means no folder."""
        with self.lock:
            folders = self.d["folders"]
            # A pilot that comes from no folder (a seat of the layout, the "no folder" list) leaves every folder,
            # so it is never in two.
            for f in [src] if src in folders else list(folders):
                if f in folders:
                    folders[f] = [c for c in folders[f] if c != cid]
            if dst in folders and cid not in folders[dst]:
                folders[dst].append(cid)
            self.store.save()

    # --- reading the fleet ---
    def refresh(self):
        """Full check: running clients, which logged-in character is the boss, fleet members."""
        with self.lock:
            self.running = self.resolve(self.list_clients())
            chars = [int(c) for c in self.d["chars"]]
            status = "no_fleet" if chars else "no_login"
            offline = False
            for cid in sorted(chars, key=lambda c: c != self.boss):
                try:
                    token = self.token(cid)
                    fleet = self.esi.fleet_of(cid, token)
                    if not fleet:
                        continue
                    status = "not_boss"
                    if fleet.get("fleet_boss_id", cid) != cid:
                        continue
                    rows = self.esi.members(fleet["fleet_id"], token)  # only the boss may read this
                except EsiError as e:
                    offline = offline or temporary(e)
                    continue
                self._loaded(cid, fleet["fleet_id"], rows)
                return
            if offline:  # ESI did not answer: keep the fleet we know rather than call it gone
                if not self.boss:
                    self.status = "offline"
                return
            self.boss = self.fleet_id = None
            self.members = []
            self.status = status

    def poll(self):
        """Cheap periodic update: only the known boss is asked, and rarely while nobody is looking."""
        with self.lock:
            self.running = self.resolve(self.list_clients())
            if self.boss and self.now() >= self.next_poll:
                self._fetch()

    def _fetch(self):
        with self.lock:
            busy = self.watching or self.pending
            self.next_poll = self.now() + max(5 if busy else 30, self.esi.token_cost * 3)
            try:
                rows = self.esi.members(self.fleet_id, self.token(self.boss))
            except EsiError as e:
                if temporary(e):
                    # Wait before the next read: a minute when ESI asks to slow down, else 15 s. Every read
                    # that hangs holds the lock, and the window and the hotkeys wait for it.
                    self.quiet_until = self.now() + (60 if e.status in (420, 429) else 15)
                    self.next_poll = max(self.next_poll, self.quiet_until)
                    if not self.offline:
                        self.offline = True
                        self.say("offline_failed")
                    return
                self.refresh()
                return
            self._loaded(self.boss, self.fleet_id, rows)

    def _loaded(self, boss, fleet_id, rows):
        new_fleet = fleet_id != self.fleet_id
        if not new_fleet:  # a pilot kicked a moment ago may still be in ESI's cached list
            for cid, t in list(self.kicked_at.items()):
                if self.now() - t > KICKED_SECONDS:
                    del self.kicked_at[cid]
            rows = [m for m in rows if not self._kicked_still_listed(m)]
        before = set() if new_fleet else {m["character_id"] for m in self.members}
        ids = {m["character_id"] for m in rows}
        self._learn_names(ids | {m["ship_type_id"] for m in rows} | {m["solar_system_id"] for m in rows})
        self.boss, self.fleet_id, self.members, self.status = boss, fleet_id, rows, "ok"
        self.offline = False
        self.loaded_at = self.now()
        if new_fleet:
            self.say("boss_found", name=self.name(boss))
        for cid in ids - before:
            seen = self.d["history"].setdefault(str(cid), {"times": 0})
            # Finding the same fleet again (app start, after an error) is not a new join; a rejoin is.
            again = new_fleet and seen.get("fleet") == fleet_id
            seen.update(name=self.name(cid), last=self.now(), fleet=fleet_id, times=seen["times"] + (not again))
            if not new_fleet:
                self.say("joined", name=self.name(cid))
        for cid in before - ids:
            self.say("left", name=self.name(cid))
        if ids != before:
            self.store.save()
        for cid in list(self.pending):
            if cid in ids or self.now() - self.pending[cid] > PENDING_SECONDS:
                del self.pending[cid]

    def _kicked_still_listed(self, member):
        """True for an entry of a pilot kicked a moment ago that joined before the kick: an old cached copy.
        A pilot who accepted a new invite since then has a newer join time and counts as joined."""
        kicked = self.kicked_at.get(member["character_id"])
        if kicked is None:
            return False
        joined = joined_at(member)
        return joined is None or joined <= kicked

    # --- actions ---
    def _slot(self, token, move_boss=True):
        """Where invited pilots go: next to the boss, who becomes wing or squad commander.
        With `move_boss` False the boss keeps its seat (the active layout has one for it)."""
        mode = self.d["settings"]["boss_position"]
        me = next((m for m in self.members if m["character_id"] == self.boss), None)
        if mode == "none" or not me:
            return PLAIN
        try:
            wings = self.esi.wings(self.fleet_id, token)
        except EsiError:
            return PLAIN
        wing = next((w for w in wings if w["id"] == me["wing_id"]), wings[0] if wings else None)
        squads = wing["squads"] if wing else []
        squad = next((s for s in squads if s["id"] == me["squad_id"]), squads[0] if squads else None)
        if not squad:
            return PLAIN
        want = "wing_commander" if mode == "wing" else "squad_commander"
        if move_boss and me["role"] != want:
            body = {"role": want, "wing_id": wing["id"]}
            if mode == "squad":
                body["squad_id"] = squad["id"]
            try:
                self.esi.move(self.fleet_id, token, self.boss, body)
                me["role"] = want
                self.say("moved_boss", role=want)
            except EsiError as e:
                self.say("move_failed", error=e.message)
        return {"role": "squad_member", "wing_id": wing["id"], "squad_id": squad["id"]}

    def _wings(self, token):
        wings = sorted(self.esi.wings(self.fleet_id, token), key=lambda w: w["id"])
        for w in wings:
            w["squads"] = sorted(w["squads"], key=lambda s: s["id"])
        return wings

    def save_layout(self, name):
        """Remember where everyone sits now: wing and squad by their order, not by id."""
        with self.lock:
            if not self.boss or not name:
                return
            try:
                wings = self._wings(self.token(self.boss))
            except EsiError as e:
                self.say("action_failed", error=e.message)
                return
            wing_at = {w["id"]: i for i, w in enumerate(wings)}
            squad_at = {s["id"]: i for w in wings for i, s in enumerate(w["squads"])}
            self.d["layouts"][name] = {
                # Every wing keeps at least one squad and the layout at least one wing, as in the designer.
                "squads": [max(1, len(w["squads"])) for w in wings] or [1],
                "pilots": [{"id": m["character_id"], "role": m["role"],
                            "wing": wing_at.get(m["wing_id"], 0), "squad": squad_at.get(m["squad_id"], 0)}
                           for m in self.members],
            }
            self.store.save()
            self.say("layout_saved", name=name)

    def set_layout(self, name, squads, pilots):
        """Store a layout drawn in the designer. Seats that do not exist in it are dropped."""
        roles = ("fleet_commander", "wing_commander", "squad_commander", "squad_member")
        squads = [max(1, min(int(n), MAX_SQUADS)) for n in squads][:MAX_WINGS] or [1]
        kept = {}
        for p in pilots:
            wing, squad = int(p.get("wing", 0)), int(p.get("squad", 0))
            if p["role"] in roles and 0 <= wing < len(squads) and 0 <= squad < squads[wing] and len(kept) < MAX_PILOTS:
                kept[int(p["id"])] = {"id": int(p["id"]), "role": p["role"], "wing": wing, "squad": squad}
        with self.lock:
            if not name:
                return
            self._learn_names(kept)
            self.d["layouts"][name] = {"squads": squads, "pilots": list(kept.values())}
            self.store.save()
            self.say("layout_saved", name=name)

    def _positions(self, name, token):
        """Saved layout -> {character id: position for ESI}. Creates the wings and squads that are missing."""
        layout = self.d["layouts"].get(name)
        if not layout:
            return {}
        wings = self._wings(token)
        for i, squads in enumerate(layout["squads"]):
            if i >= len(wings):
                wings.append({"id": self.esi.create_wing(self.fleet_id, token), "squads": []})
            while len(wings[i]["squads"]) < squads:
                wings[i]["squads"].append({"id": self.esi.create_squad(self.fleet_id, token, wings[i]["id"])})
        positions = {}
        for p in layout["pilots"]:
            body = {"role": p["role"]}
            if p["role"] != "fleet_commander":
                body["wing_id"] = wings[p["wing"]]["id"]
                if p["role"] != "wing_commander":
                    body["squad_id"] = wings[p["wing"]]["squads"][p["squad"]]["id"]
            positions[p["id"]] = body
        return positions

    def apply_layout(self, name):
        """Move the pilots who are in the fleet to their saved seats and invite the rest straight into theirs."""
        with self.lock:
            if not self.boss or name not in self.d["layouts"]:
                return
            try:
                token = self.token(self.boss)
                positions = self._positions(name, token)
            except (EsiError, IndexError) as e:
                self.say("action_failed", error=getattr(e, "message", str(e)))
                return
            inside = {m["character_id"]: m for m in self.members}
            moves = [(cid, body) for cid, body in positions.items() if cid in inside and any(
                inside[cid][k] != body.get(k, -1) for k in ("role", "wing_id", "squad_id"))]
            moved = 0
            # Plain members first, so commander seats are free before the new commanders move in.
            for cid, body in sorted(moves, key=lambda m: m[1]["role"] != "squad_member"):
                seat = {"wing_id": -1, "squad_id": -1, **body}
                holder = next((other for other, _ in moves if other != cid and body["role"] != "squad_member"
                               and all(inside[other][k] == seat[k] for k in seat)), None)
                try:
                    if holder:  # two commanders change places: one waits as a plain member until its own move
                        wing = self._wings(token)[0]
                        wait = {"role": "squad_member", "wing_id": wing["id"], "squad_id": wing["squads"][0]["id"]}
                        self.esi.move(self.fleet_id, token, holder, wait)
                        inside[holder].update(wait)
                    self.esi.move(self.fleet_id, token, cid, body)
                    inside[cid].update(seat)
                    moved += 1
                except EsiError as e:
                    self.say("move_pilot_failed", name=self.name(cid), error=e.message)
            if moved:
                self.say("moved", n=moved)
            self.invite([cid for cid in positions if cid not in inside and cid not in self.pending], positions)

    def invite(self, ids, positions=None):
        with self.lock:
            if not self.boss:
                return
            inside = {m["character_id"] for m in self.members}
            ids = [c for c in dict.fromkeys(ids) if c not in inside]
            if not ids:
                return
            self._learn_names(ids)
            try:
                token = self.token(self.boss)
            except EsiError as e:
                self.say("action_failed", error=e.message)
                return
            layout = self.d["layouts"].get(self.d["settings"]["layout"], {"pilots": []})
            seated = {p["id"] for p in layout["pilots"]}
            if positions is None:
                positions = {}
                # The active layout gives seats; its wings and squads are made only when a pilot needs one.
                if seated & set(ids):
                    try:
                        positions = self._positions(self.d["settings"]["layout"], token)
                    except (EsiError, IndexError):
                        positions = {}
            # Pilots without a seat in the layout still go next to the boss, for the watch list. A boss
            # with its own seat in the layout stays there.
            slot = PLAIN
            if any(c not in positions for c in ids):
                slot = self._slot(token, move_boss=self.boss not in seated)
            sent = 0
            for cid in ids:
                body = dict(positions.get(cid, slot), character_id=cid)
                try:
                    try:
                        self.esi.invite(self.fleet_id, token, body)
                    except EsiError:
                        if body["role"] == "squad_member":
                            raise
                        # The commander seat from the layout is taken: invite as a plain member instead.
                        plain = {k: body[k] for k in ("wing_id", "squad_id")} if "squad_id" in body else {}
                        self.esi.invite(self.fleet_id, token, {**PLAIN, **plain, "character_id": cid})
                    self.pending[cid] = self.now()
                    sent += 1
                except EsiError as e:
                    self.say("invite_failed", name=self.name(cid), error=e.message)
            if sent:
                self.say("invited", n=sent)

    def kick(self, ids):
        with self.lock:
            if not self.boss:
                return
            inside = {m["character_id"] for m in self.members}
            ids = [c for c in dict.fromkeys(ids) if c in inside and c != self.boss]
            if not ids:
                return
            try:
                token = self.token(self.boss)
            except EsiError as e:
                self.say("action_failed", error=e.message)
                return
            done = []
            for cid in ids:
                try:
                    self.esi.kick(self.fleet_id, token, cid)
                    done.append(cid)
                    self.kicked_at[cid] = self.now()
                except EsiError as e:
                    self.say("kick_failed", name=self.name(cid), error=e.message)
            if done:
                self.last_kicked = done
                self.members = [m for m in self.members if m["character_id"] not in done]
                self.say("kicked", n=len(done))

    def suggested(self):
        inside = {m["character_id"] for m in self.members}
        ids = [c for c in {**self.running, **dict.fromkeys(self.pending)} if c not in inside]
        return [{"id": c, "name": self.name(c), "pending": c in self.pending, "running": c in self.running}
                for c in ids]

    def _back(self):
        """Who "invite back" brings in: the last kicked pilots still outside, else the hotkey group."""
        inside = {m["character_id"] for m in self.members}
        group = self.d["groups"].get(self.d["settings"]["hotkey_group"], [])
        return [c for c in self.last_kicked if c not in inside] or [c for c in group if c not in inside]

    def action(self, name):
        """Hotkey actions. They act on fresh data even if the background updates are in slow mode."""
        with self.lock:
            if name != "refresh":
                if not self.boss:  # no fleet known yet, or lost after an error: look for it first
                    self.refresh()
                    if not self.boss:
                        self.say("no_boss_failed")
                        return
                self.running = self.resolve(self.list_clients())
                if self.now() - self.loaded_at > 5 and self.now() >= self.quiet_until:
                    self._fetch()
            if name == "kick_group":
                self.kick(self.d["groups"].get(self.d["settings"]["hotkey_group"], []))
            elif name == "invite_back":
                self.invite([c for c in self._back() if c not in self.pending])
            elif name == "apply_layout":
                self.apply_layout(self.d["settings"]["layout"])
            elif name == "invite_all":
                self.invite([s["id"] for s in self.suggested() if not s["pending"]])
            elif name == "refresh":
                self.refresh()

    def state(self):
        with self.lock:
            return {
                "status": self.status if self.client_id() else "no_client_id",
                "boss": self.boss and {"id": self.boss, "name": self.name(self.boss)},
                "members": [{
                    "id": m["character_id"], "name": self.name(m["character_id"]),
                    "ship": self.name(m["ship_type_id"]), "system": self.name(m["solar_system_id"]),
                    "role": m["role"], "boss": m["character_id"] == self.boss,
                } for m in self.members],
                "suggested": self.suggested(),
                "running": len(self.running),
                "back": len(self._back()),
                "log": self.log[:30],
                "history": [{"id": int(c), **h} for c, h in self.d["history"].items()],
                "groups": {g: [{"id": c, "name": self.name(c)} for c in ids]
                           for g, ids in self.d["groups"].items()},
                "folders": {f: [{"id": c, "name": self.name(c)} for c in ids]
                            for f, ids in self.d["folders"].items()},
                "layouts": {n: {"squads": v["squads"],
                                "pilots": [dict(p, name=self.name(p["id"])) for p in v["pilots"]]}
                            for n, v in self.d["layouts"].items()},
                "known": [{"id": i, "name": self.name(i)} for i in dict.fromkeys(self.d["ids"].values()) if i],
                "chars": [{"id": int(c), "name": v["name"], "expired": int(c) in self.expired}
                          for c, v in self.d["chars"].items()],
                "settings": self.d["settings"],
            }
