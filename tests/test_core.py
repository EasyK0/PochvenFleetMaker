import socket
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler

import pytest

from fleetmaker import server
from fleetmaker.core import Desk
from fleetmaker.demo import PILOTS, FakeEsi, demo_store
from fleetmaker.esi import Esi, EsiError, _window_seconds
from fleetmaker.hotkeys import parse
from fleetmaker.server import App, Server
from fleetmaker.store import Store


@pytest.fixture
def desk(tmp_path):
    store = demo_store(Store(tmp_path / "data.json"))
    d = Desk(FakeEsi(), store, lambda: PILOTS)
    d.refresh()
    return d


def test_finds_boss_and_members(desk):
    assert desk.status == "ok" and desk.boss == 1000
    assert len(desk.members) == 12
    assert [s["id"] for s in desk.suggested()] == list(range(1012, 1020))


def test_boss_is_whichever_login_holds_the_fleet(desk):
    desk.d["chars"]["1001"] = {"name": PILOTS[1], "refresh": desk.store.protect("1001")}
    desk.esi.boss = 1001
    desk.refresh()
    assert desk.boss == 1001


def test_login_in_fleet_but_not_boss(desk):
    desk.esi.boss = 1005
    desk.refresh()
    assert desk.status == "not_boss" and desk.boss is None


def test_invite_goes_to_boss_wing_and_waits_for_accept(desk):
    desk.invite([1012, 1013])
    assert desk.esi.moves == [{"role": "wing_commander", "wing_id": 10}]
    assert desk.esi.invites[0] == {"role": "squad_member", "wing_id": 10, "squad_id": 100, "character_id": 1012}
    assert [s["pending"] for s in desk.suggested()][:2] == [True, True]
    desk.esi.accept(1012)
    desk.poll()
    assert 1012 not in desk.pending and len(desk.members) == 13
    assert desk.d["history"]["1012"]["times"] == 1


def test_failed_invite_is_reported_not_pending(desk):
    desk.invite([1019])
    assert 1019 not in desk.pending
    assert desk.log[0]["key"] == "invite_failed"


def test_kick_never_kicks_the_boss(desk):
    desk.kick([1000, 1001])
    assert {m["character_id"] for m in desk.members} == set(range(1000, 1012)) - {1001}


def test_hotkey_out_and_back(desk):
    desk.action("kick_group")
    assert len(desk.members) == 4
    desk.action("invite_back")
    assert sorted(b["character_id"] for b in desk.esi.invites) == list(range(1004, 1012))


def test_invite_all_skips_pending(desk):
    desk.invite([1012])
    desk.action("invite_all")
    assert [b["character_id"] for b in desk.esi.invites].count(1012) == 1


def test_history_counts_rejoin(desk):
    desk.kick([1001])
    desk.kicked_at[1001] -= 1  # on Windows the kick and the new join can fall into the same clock tick
    desk.poll()
    desk.invite([1001])
    desk.esi.accept(1001)
    desk.next_poll = 0
    desk.poll()
    assert desk.d["history"]["1001"]["times"] == 2


def test_hotkey_parse():
    assert parse("Ctrl+Alt+K") == (3, ord("K"))
    assert parse("F9") == (0, 0x78)
    assert parse("F15") == (0, 0x7E)
    assert parse("Numpad7") == (0, 0x67)
    assert parse("Ctrl+Mouse5") == (2, 6)
    assert parse("Mouse4") == (0, 5)
    with pytest.raises(ValueError):
        parse("Ctrl+Nope")


def test_rate_limit_header():
    assert _window_seconds("150/15m") == 6
    assert _window_seconds("junk") == 0


def test_layout_is_restored_in_a_new_fleet(desk):
    esi = desk.esi
    squad2 = esi.create_squad(77, "", 10)
    wing2 = esi.create_wing(77, "")
    esi.create_squad(77, "", wing2)
    esi.move(77, "", 1000, {"role": "fleet_commander"})
    esi.move(77, "", 1001, {"role": "squad_commander", "wing_id": 10, "squad_id": squad2})
    esi.move(77, "", 1002, {"role": "squad_member", "wing_id": wing2, "squad_id": wing2 * 10})
    desk.refresh()
    desk.save_layout("Main")

    fresh = FakeEsi(inside=3)  # new fleet: one wing, one squad, only three pilots in it
    desk.esi = fresh
    desk.fleet_id = None
    desk.refresh()
    desk.apply_layout("Main")
    seats = {r["character_id"]: (r["role"], r["wing_id"], r["squad_id"]) for r in fresh.rows}
    assert seats[1000] == ("fleet_commander", -1, -1)
    assert seats[1001] == ("squad_commander", 10, 101)
    assert seats[1002] == ("squad_member", 11, 110)
    assert sorted(b["character_id"] for b in fresh.invites) == list(range(1003, 1012))


def test_invite_uses_the_active_layout_seat(desk):
    desk.esi.move(77, "", 1005, {"role": "squad_member", "wing_id": 10, "squad_id": desk.esi.create_squad(77, "", 10)})
    desk.refresh()
    desk.save_layout("Main")
    desk.d["settings"]["layout"] = "Main"
    desk.kick([1005])
    desk.action("invite_back")
    assert desk.esi.invites == [{"role": "squad_member", "wing_id": 10, "squad_id": 101, "character_id": 1005}]


def test_updates_slow_down_when_nobody_is_watching(desk):
    clock = [1000.0]
    desk.now = lambda: clock[0]
    desk.watching = False
    desk.next_poll = 0
    desk.poll()
    assert desk.next_poll == 1030
    desk.watching = True
    desk.next_poll = 0
    desk.poll()
    assert desk.next_poll == 1005


def test_hotkey_reads_the_fleet_again_when_its_data_is_old(desk):
    clock = [1000.0]
    desk.now = lambda: clock[0]
    desk.loaded_at = 900
    desk.esi.rows = [r for r in desk.esi.rows if r["character_id"] != 1004]  # left in game since the last look
    desk.action("kick_group")
    assert desk.last_kicked == list(range(1005, 1012))


def test_designed_layout_is_applied(desk):
    desk.set_layout("Drawn", [1, 2], [
        {"id": 1000, "role": "fleet_commander"},
        {"id": 1001, "role": "wing_commander", "wing": 1},
        {"id": 1015, "role": "squad_member", "wing": 1, "squad": 1},
        {"id": 1016, "role": "squad_member", "wing": 7, "squad": 0},  # no such wing: dropped
    ])
    assert [p["id"] for p in desk.d["layouts"]["Drawn"]["pilots"]] == [1000, 1001, 1015]
    desk.apply_layout("Drawn")
    seats = {r["character_id"]: (r["role"], r["wing_id"], r["squad_id"]) for r in desk.esi.rows}
    assert seats[1001] == ("wing_commander", 11, -1)
    assert desk.esi.invites == [{"role": "squad_member", "wing_id": 11, "squad_id": 111, "character_id": 1015}]


def test_folder_keeps_any_known_pilot_and_can_be_renamed(desk):
    found = desk.resolve(["Tala Wynn"])  # every name the app has looked up is offered for folders
    assert {"id": next(iter(found)), "name": "Tala Wynn"} in desk.state()["known"]
    desk.set_folder("Friends", [*found, *found, 1003])
    assert desk.d["folders"] == {"Friends": [*found, 1003]}
    desk.set_folder("Empty", [])
    desk.set_folder("Friends pack", [1003], old="Friends")
    assert desk.state()["folders"] == {"Friends pack": [{"id": 1003, "name": "Dara Voss"}], "Empty": []}  # same place
    desk.move_to_folder(1003, "Friends pack", "Empty")
    desk.move_to_folder(1004, "", "Empty")
    assert desk.d["folders"] == {"Friends pack": [], "Empty": [1003, 1004]}
    desk.move_to_folder(1004, "Empty", "")
    desk.set_folder("Friends pack", None)
    assert desk.d["folders"] == {"Empty": [1003]} and "Out 8" in desk.d["groups"]  # groups are a separate list


def test_designed_layout_keeps_the_game_limits(desk):
    desk.set_layout("Huge", [99] * 40, [{"id": 5000 + i, "role": "squad_member", "wing": 24, "squad": 24} for i in range(300)])
    layout = desk.d["layouts"]["Huge"]
    assert layout["squads"] == [25] * 25 and len(layout["pilots"]) == 256


def test_names_match_in_any_letter_case(desk):
    desk.d["ids"]["tala wynn"] = 0  # cached as unknown by an older version
    assert desk.resolve(["tala wynn"]) == {}
    assert desk.resolve(["tala wynn"], fresh=True) == {1019: "tala wynn"}
    assert desk.name(1019) == "Tala Wynn"
    assert {"id": 1019, "name": "Tala Wynn"} in desk.state()["known"]


def test_same_fleet_found_again_is_not_a_new_join(desk):
    assert desk.d["history"]["1001"]["times"] == 1
    desk.fleet_id = None  # app restarted, or the fleet was lost after an error
    desk.refresh()
    assert desk.d["history"]["1001"]["times"] == 1


def test_active_layout_keeps_others_next_to_the_boss(desk):
    desk.set_layout("Small", [1], [{"id": 1015, "role": "squad_member"}])
    desk.d["settings"]["layout"] = "Small"
    desk.invite([1012])
    assert desk.esi.invites == [{"role": "squad_member", "wing_id": 10, "squad_id": 100, "character_id": 1012}]
    assert desk.esi.moves == [{"role": "wing_commander", "wing_id": 10}]  # the boss has no seat in the layout


def test_active_layout_seat_of_the_boss_is_kept(desk):
    desk.set_layout("Boss", [1], [{"id": 1000, "role": "squad_commander"}])
    desk.d["settings"]["layout"] = "Boss"
    desk.invite([1012])
    assert desk.esi.moves == [] and desk.esi.invites[0]["squad_id"] == 100


def test_hotkey_without_a_fleet_looks_for_it_first(desk):
    desk.boss = desk.fleet_id = None
    desk.members = []
    desk.action("kick_group")
    assert desk.boss == 1000 and desk.last_kicked == list(range(1004, 1012))
    desk.esi.rows = []  # fleet gone
    desk.boss = None
    desk.action("invite_back")
    assert desk.log[0]["key"] == "no_boss_failed" and desk.esi.invites == []


def test_invite_back_twice_sends_one_invite(desk):
    desk.action("kick_group")
    desk.action("invite_back")
    desk.action("invite_back")
    assert len(desk.esi.invites) == 8


def test_dropped_connection_is_an_esi_error():
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()

    def drop():
        conn, _ = server.accept()
        conn.recv(65536)
        conn.close()
    threading.Thread(target=drop, daemon=True).start()
    with pytest.raises(EsiError) as e:
        Esi()._call("GET", f"http://127.0.0.1:{server.getsockname()[1]}/x")
    assert e.value.status == 0
    server.close()


def test_second_copy_cannot_take_the_port():
    first = Server(("127.0.0.1", 0), BaseHTTPRequestHandler)
    with pytest.raises(OSError):
        Server(("127.0.0.1", first.server_address[1]), BaseHTTPRequestHandler)
    first.server_close()


class NoHotkeys:
    def __init__(self):
        self.failed = []

    def set(self, mapping):
        pass


def fail(status):
    def call(*args, **kwargs):
        raise EsiError(status, "test")
    return call


def test_login_saved_on_another_pc_is_expired_not_a_crash(desk):
    desk.d["chars"]["1000"]["refresh"] = "bm90IGEgdG9rZW4="  # DPAPI cannot open it
    desk.tokens.clear()
    desk.boss = desk.fleet_id = None
    desk.refresh()
    assert desk.status == "no_fleet" and 1000 in desk.expired


def test_broken_or_partial_data_file_starts_clean(tmp_path):
    path = tmp_path / "data.json"
    path.write_text('{"chars": {', "utf-8")
    assert Store(path).data["chars"] == {}
    assert list(tmp_path.glob("data.broken-*.json"))
    path.write_text('{"layouts": null, "settings": {"hotkeys": null, "lang": "ru"}}', "utf-8")
    store = Store(path)
    assert store.data["layouts"] == {} and store.data["settings"]["lang"] == "ru"
    assert store.data["settings"]["hotkeys"]["kick_group"] == "Ctrl+Alt+F8"


def test_kicked_pilot_still_in_the_cached_list_is_not_a_rejoin(desk):
    cached = [dict(r) for r in desk.esi.rows]
    desk.kick([1001])
    desk.esi.members = lambda fleet_id, token: [dict(r) for r in cached]  # ESI answers from its 5 s cache
    desk.next_poll = 0
    desk.poll()
    assert 1001 not in {m["character_id"] for m in desk.members}
    assert desk.d["history"]["1001"]["times"] == 1 and desk.log[0]["key"] == "kicked"


def test_esi_down_during_refresh_keeps_the_fleet(desk):
    desk.esi.fleet_of = fail(503)
    desk.refresh()
    assert desk.boss == 1000 and desk.status == "ok"
    desk.boss = None
    desk.refresh()
    assert desk.status == "offline"


def test_error_limit_slows_down_and_keeps_the_fleet(desk):
    clock = [1000.0]
    desk.now = lambda: clock[0]
    desk.esi.members = fail(420)
    desk.next_poll = 0
    desk.poll()
    assert desk.boss == 1000 and desk.next_poll == 1060


def test_layout_swaps_commanders(desk):
    """The game refuses a commander seat that somebody still holds."""
    move = desk.esi.move

    def strict_move(fleet_id, token, cid, body):
        seat = {"wing_id": -1, "squad_id": -1, **body}
        if body["role"] != "squad_member" and any(
                r["character_id"] != cid and all(r[k] == seat[k] for k in seat) for r in desk.esi.rows):
            raise EsiError(422, "seat taken")
        move(fleet_id, token, cid, body)

    desk.esi.move = strict_move
    first = [{"id": 1000, "role": "fleet_commander"}, {"id": 1001, "role": "wing_commander"},
             {"id": 1002, "role": "squad_commander"}, {"id": 1003, "role": "squad_member"}]
    turned = [{**p, "id": q["id"]} for p, q in zip(first, [first[2], first[0], first[1], first[3]], strict=True)]
    desk.set_layout("First", [1], first)
    desk.set_layout("Turned", [1], turned)
    for name, pilots in (("First", first), ("Turned", turned), ("First", first)):
        desk.apply_layout(name)
        roles = {r["character_id"]: r["role"] for r in desk.esi.rows}
        assert {p["id"]: roles[p["id"]] for p in pilots} == {p["id"]: p["role"] for p in pilots}
    assert not [e for e in desk.log if e["key"].endswith("failed")]


def test_taken_commander_seat_falls_back_to_a_plain_invite(desk):
    desk.set_layout("L", [1], [{"id": 1012, "role": "squad_commander"}])
    real = desk.esi.invite

    def invite(fleet_id, token, body):
        if body["role"] != "squad_member":
            raise EsiError(422, "seat taken")
        real(fleet_id, token, body)
    desk.esi.invite = invite
    desk.apply_layout("L")
    assert desk.esi.invites == [{"role": "squad_member", "wing_id": 10, "squad_id": 100, "character_id": 1012}]


def test_fleet_without_wings_saves_a_usable_layout(desk):
    desk.esi.wing_list = []
    desk.save_layout("Bare")
    assert desk.d["layouts"]["Bare"]["squads"] == [1]


def test_bad_requests_change_nothing(desk):
    app = App(desk, NoHotkeys())
    desk.set_layout("Keep", [1], [])
    for path, body in [("/api/invite", {"names": "Bob"}), ("/api/kick", {"ids": ["1"]}),
                       ("/api/layout", {"name": "  ", "do": "set", "old": "Keep", "squads": [1], "pilots": []}),
                       ("/api/layout", {"name": "Keep", "do": "oops"}),
                       ("/api/settings", {"lang": "zh", "hotkeys": {"kick_group": 5}})]:
        with pytest.raises((ValueError, TypeError)):  # both are answered with 400
            app.post(path, body)
    assert "Keep" in desk.d["layouts"] and desk.d["settings"]["lang"] == ""
    app.post("/api/layout", {"name": "Keep", "do": "delete"})
    assert "Keep" not in desk.d["layouts"]


def test_failed_request_is_printed(desk, monkeypatch, capsys):
    monkeypatch.setattr(server, "PORT", 0)
    srv = server.make_server(App(desk, NoHotkeys()))
    host = f"127.0.0.1:{srv.server_port}"
    monkeypatch.setattr(server, "HOSTS", {host})
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        req = urllib.request.Request(f"http://{host}/api/kick", b"{}", {"X-FleetMaker": "1"})
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(req, timeout=5)
        assert e.value.code == 400
    finally:
        srv.shutdown()
        srv.server_close()
    assert "KeyError: 'ids'" in capsys.readouterr().err


def test_unreadable_login_answer_gives_a_message(desk):
    app = App(desk, NoHotkeys())
    app.logins["s"] = "v"
    desk.esi.exchange = lambda *a: {"access_token": "no.jwt", "refresh_token": "x"}
    desk.esi.who = Esi.who
    assert app.callback({"state": ["s"], "code": ["c"]}).startswith("Login failed")


def test_old_default_hotkeys_move_to_the_new_ones(tmp_path):
    path = tmp_path / "data.json"
    path.write_text('{"settings": {"hotkeys": {"kick_group": "Ctrl+Alt+K", "invite_back": "Ctrl+Q"}}}', "utf-8")
    hotkeys = Store(path).data["settings"]["hotkeys"]
    assert hotkeys["kick_group"] == "Ctrl+Alt+F8" and hotkeys["invite_back"] == "Ctrl+Q"


def test_kick_and_quick_invite_back_with_a_cached_list(desk):
    cached = [dict(r) for r in desk.esi.rows]
    desk.action("kick_group")
    desk.action("invite_back")
    desk.esi.members = lambda fleet_id, token: [dict(r) for r in cached]  # ESI still lists the kicked pilots
    desk.next_poll = 0
    desk.poll()
    assert len(desk.pending) == 8 and desk.d["history"]["1004"]["times"] == 1
    desk.action("invite_back")
    assert len(desk.esi.invites) == 8


def test_removing_the_boss_login_while_esi_is_down(desk):
    desk.d["chars"]["1001"] = {"name": PILOTS[1], "refresh": desk.store.protect("1001")}
    desk.esi.fleet_of = fail(0)
    desk.remove_login(1000)
    assert desk.boss is None and desk.status == "offline"
    desk.poll()
    desk.invite([1012])  # no crash, nothing to do without a boss


def test_esi_without_answer_waits_and_says_so_once(desk):
    clock = [1000.0]
    desk.now = lambda: clock[0]
    calls = []

    def members(fleet_id, token):
        calls.append(1)
        raise EsiError(0, "timed out")
    desk.esi.members = members
    desk.next_poll = 0
    desk.poll()
    assert desk.next_poll == 1015 and desk.offline and desk.log[0]["key"] == "offline_failed"
    clock[0] = 1010
    desk.action("kick_group")  # a hotkey does not read ESI again while it waits
    desk.poll()
    assert len(calls) == 1 and [e["key"] for e in desk.log].count("offline_failed") == 1


def test_pilot_from_a_seat_leaves_its_other_folders(desk):
    desk.set_folder("A", [1003])
    desk.set_folder("B", [])
    desk.move_to_folder(1003, "\u0000seat", "B")
    assert desk.d["folders"] == {"A": [], "B": [1003]}


def test_arrange_twice_sends_one_invite(desk):
    desk.set_layout("L", [1], [{"id": 1015, "role": "squad_member"}])
    desk.apply_layout("L")
    desk.apply_layout("L")
    assert len(desk.esi.invites) == 1
